"""B0: single-shot baseline.

The whole transcript (cut at `max_transcript_chars` if needed) plus an optional query goes to the
LLM in ONE call, with no retrieval. The LLM returns JSON: a summary, decisions and action items,
each citing turn IDs. Code then checks the citations and applies the owner/date guard.
The raw LLM output is kept next to the checked output, so we can count how often the model
proposed owners or dates the transcript does not support.
"""

from __future__ import annotations

import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from meetwise.llm.client import LLM, CostTracker, LLMError, LLMResult
from meetwise.pipeline.guards import INVALID_CITATION, check_action_item
from meetwise.schemas import ActionItem, Meeting

SYSTEM_PROMPT = """\
You are MeetWise, a careful meeting analyst. You read a meeting transcript and return JSON.

Rules:
- Use only the transcript. Do not add facts, names or dates that are not in it.
- Each transcript line starts with a turn ID in brackets, e.g. [t0012]. Every summary sentence, \
decision and action item must list the turn IDs that support it, copied exactly (e.g. "t0012").
- summary: 3 to 8 sentences, about 100-250 words. If a QUERY is given, the summary answers that \
query; otherwise it summarises the whole meeting.
- decisions: what the group settled or leaned towards. status is "proposal" (someone suggested \
it), "tentative_agreement" (some agreement, not final) or "confirmed_decision" (clearly agreed). \
Do not upgrade a proposal to a decision.
- action_items: tasks someone should do after the meeting. owner is the person who explicitly \
took or was given the task, written as in the transcript; due_date is a date or time expression \
stated in the transcript. If either is not stated, use null. Never guess them.
- Empty lists are fine when there are no decisions or action items."""

_ID_LIST = {"type": "array", "items": {"type": "string"}}
_NULLABLE_STR = {"anyOf": [{"type": "string"}, {"type": "null"}]}

OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"text": {"type": "string"}, "turn_ids": _ID_LIST},
                "required": ["text", "turn_ids"],
                "additionalProperties": False,
            },
        },
        "decisions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "status": {
                        "type": "string",
                        "enum": ["proposal", "tentative_agreement", "confirmed_decision"],
                    },
                    "turn_ids": _ID_LIST,
                },
                "required": ["text", "status", "turn_ids"],
                "additionalProperties": False,
            },
        },
        "action_items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "description": {"type": "string"},
                    "owner": _NULLABLE_STR,
                    "due_date": _NULLABLE_STR,
                    "turn_ids": _ID_LIST,
                },
                "required": ["description", "owner", "due_date", "turn_ids"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["summary", "decisions", "action_items"],
    "additionalProperties": False,
}


# ---------------------------------------------------------------- raw (LLM) shapes


class _RawCited(BaseModel):
    text: str
    turn_ids: list[str] = []


class _RawDecision(_RawCited):
    status: Literal["proposal", "tentative_agreement", "confirmed_decision"] = "proposal"


class _RawAction(BaseModel):
    description: str
    owner: str | None = None
    due_date: str | None = None
    turn_ids: list[str] = []


class _RawOutput(BaseModel):
    summary: list[_RawCited]
    decisions: list[_RawDecision] = []
    action_items: list[_RawAction] = []


# ---------------------------------------------------------------- checked output


class CitedText(BaseModel):
    text: str
    turn_ids: list[str]
    flags: list[str] = Field(default_factory=list)


class Decision(CitedText):
    status: Literal["proposal", "tentative_agreement", "confirmed_decision"]


class GuardStats(BaseModel):
    """Counts for the 'invented commitment' analysis."""

    action_items: int = 0
    owners_proposed: int = 0
    owners_removed: int = 0  # owner not supported by the cited turns
    dates_proposed: int = 0
    dates_removed: int = 0
    citations_total: int = 0
    citations_invalid: int = 0  # turn IDs that do not exist in the meeting
    items_without_valid_citation: int = 0


class B0Result(BaseModel):
    system: str = "B0"
    meeting_id: str
    query: str | None = None
    model: str
    summary: list[CitedText]
    decisions: list[Decision]
    action_items: list[ActionItem]
    dropped_action_items: list[dict[str, Any]] = Field(default_factory=list)
    raw_output: dict[str, Any]
    stats: GuardStats
    truncated: bool = False
    attempts: int = 1
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0

    @property
    def summary_text(self) -> str:
        return " ".join(s.text for s in self.summary)

    @property
    def cited_turn_ids(self) -> list[str]:
        ids = [t for s in self.summary for t in s.turn_ids]
        return list(dict.fromkeys(ids))


class B0Error(LLMError):
    """B0 could not get valid JSON after retrying."""


# ---------------------------------------------------------------- prompt


def short_id(turn_id: str) -> str:
    """'ES2004a-t0012' -> 't0012' (saves tokens; mapped back after the call)."""
    return turn_id.rsplit("-", 1)[-1]


def build_prompt(meeting: Meeting, query: str | None, max_chars: int) -> tuple[str, bool]:
    lines: list[str] = []
    used = 0
    truncated = False
    for t in meeting.turns:
        line = f"[{short_id(t.turn_id)}] {t.speaker}: {t.text}"
        if used + len(line) + 1 > max_chars:
            truncated = True
            break
        lines.append(line)
        used += len(line) + 1
    header = f"MEETING: {meeting.meeting_id}\n"
    if truncated:
        header += f"NOTE: transcript cut after {len(lines)} of {len(meeting.turns)} turns.\n"
    q = f"QUERY: {query}\n" if query else "QUERY: (none: summarise the whole meeting)\n"
    return f"{header}{q}\nTRANSCRIPT:\n" + "\n".join(lines), truncated


# ---------------------------------------------------------------- validation


_ID_RE = re.compile(r"t\d+")


def _resolve_ids(ids: list[str], meeting: Meeting, valid: set[str]) -> tuple[list[str], int]:
    """Map short/long IDs to full turn IDs. Returns (valid full IDs, number of invalid IDs)."""
    out: list[str] = []
    bad = 0
    for raw in ids:
        raw = raw.strip().strip("[]")
        full = raw if raw.startswith(f"{meeting.meeting_id}-") else f"{meeting.meeting_id}-{raw}"
        if _ID_RE.fullmatch(short_id(full)) and full in valid:
            out.append(full)
        else:
            bad += 1
    return list(dict.fromkeys(out)), bad


def check_output(
    raw: _RawOutput, meeting: Meeting
) -> tuple[list[CitedText], list[Decision], list[ActionItem], list[dict[str, Any]], GuardStats]:
    valid = {t.turn_id for t in meeting.turns}
    stats = GuardStats()

    def cite(ids: list[str]) -> tuple[list[str], list[str]]:
        ok, bad = _resolve_ids(ids, meeting, valid)
        stats.citations_total += len(ids)
        stats.citations_invalid += bad
        if not ok:
            stats.items_without_valid_citation += 1
        return ok, ([INVALID_CITATION] if bad or not ok else [])

    summary = []
    for s in raw.summary:
        ids, flags = cite(s.turn_ids)
        summary.append(CitedText(text=s.text, turn_ids=ids, flags=flags))
    decisions = []
    for d in raw.decisions:
        ids, flags = cite(d.turn_ids)
        decisions.append(Decision(text=d.text, status=d.status, turn_ids=ids, flags=flags))

    actions: list[ActionItem] = []
    dropped: list[dict[str, Any]] = []
    for a in raw.action_items:
        stats.action_items += 1
        owner = (a.owner or "").strip() or None
        due = (a.due_date or "").strip() or None
        stats.owners_proposed += owner is not None
        stats.dates_proposed += due is not None
        ids, flags = cite(a.turn_ids)
        if not ids:
            # No evidence at all: cannot be shown as an action item; owner/date count as removed.
            stats.owners_removed += owner is not None
            stats.dates_removed += due is not None
            dropped.append({**a.model_dump(), "reason": "no_valid_citation"})
            continue
        item = ActionItem(description=a.description, owner=owner, due_date=due, turn_ids=ids,
                          flags=flags)
        checked = check_action_item(item, meeting)
        stats.owners_removed += owner is not None and checked.owner is None
        stats.dates_removed += due is not None and checked.due_date is None
        actions.append(checked)
    return summary, decisions, actions, dropped, stats


# ---------------------------------------------------------------- run


def run_b0(
    meeting: Meeting,
    llm: LLM,
    query: str | None = None,
    tracker: CostTracker | None = None,
    max_transcript_chars: int = 360_000,
    max_attempts: int = 2,
    max_output_tokens: int = 16000,
    log_context: dict[str, Any] | None = None,
) -> B0Result:
    """One B0 call (plus one retry on invalid JSON). Every attempt is cost-logged."""
    prompt, truncated = build_prompt(meeting, query, max_transcript_chars)
    tracker = tracker or CostTracker(max_cost_usd=float("inf"))
    results: list[LLMResult] = []
    last_err = ""
    for attempt in range(1, max_attempts + 1):
        tracker.check_budget(llm.model, len(SYSTEM_PROMPT) + len(prompt), max_output_tokens)
        res = llm.complete(SYSTEM_PROMPT, prompt, OUTPUT_SCHEMA)
        results.append(res)
        ctx = {"system": "B0", "meeting_id": meeting.meeting_id, "query": query,
               "attempt": attempt, **(log_context or {})}
        try:
            if not res.text:
                raise ValueError(f"empty output (stop_reason={res.stop_reason})")
            data = json.loads(res.text)
            raw = _RawOutput.model_validate(data)
        except (ValueError, ValidationError) as e:
            last_err = str(e).splitlines()[0]
            tracker.record(res, **ctx, ok=False, error=last_err[:200])
            continue
        tracker.record(res, **ctx, ok=True)
        summary, decisions, actions, dropped, stats = check_output(raw, meeting)
        return B0Result(
            meeting_id=meeting.meeting_id,
            query=query,
            model=res.model,
            summary=summary,
            decisions=decisions,
            action_items=actions,
            dropped_action_items=dropped,
            raw_output=data,
            stats=stats,
            truncated=truncated,
            attempts=attempt,
            input_tokens=sum(r.input_tokens for r in results),
            output_tokens=sum(r.output_tokens for r in results),
            cost_usd=sum(0.0 if r.cached else r.cost_usd for r in results),
        )
    raise B0Error(
        f"B0 got no valid JSON for {meeting.meeting_id} after {max_attempts} attempts: {last_err}"
    )
