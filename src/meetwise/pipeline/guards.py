"""Deterministic checks applied to LLM output. The LLM is never trusted to fill owners or dates."""

from __future__ import annotations

import re

from meetwise.schemas import ActionItem, Meeting, ReviewStatus

MISSING_OWNER = "missing_owner"
MISSING_DATE = "missing_date"
UNSUPPORTED_OWNER = "unsupported_owner"
UNSUPPORTED_DATE = "unsupported_date"
INVALID_CITATION = "invalid_citation"


# First-person commitment, e.g. "I will", "I'll", "I can", "I'm going to".
_SELF_COMMIT = re.compile(r"\bi(?: will|'ll| can| am going to|'m going to| shall)\b")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def _mentions(phrase: str, text: str) -> bool:
    """Whole-word, case-insensitive match (so "Bo" does not match "book")."""
    return re.search(rf"(?<!\w){re.escape(_norm(phrase))}(?!\w)", text) is not None


def check_action_item(item: ActionItem, meeting: Meeting) -> ActionItem:
    """Return a copy where any owner/date not stated in the cited turns is nulled and flagged.

    The result is always a DRAFT: only a human review event may approve an item.
    """
    turns = {t.turn_id: t for t in meeting.turns}
    flags = list(item.flags)
    cited = [turns[tid] for tid in item.turn_ids if tid in turns]
    if len(cited) != len(item.turn_ids):
        flags.append(INVALID_CITATION)
    evidence = _norm(" ".join(t.text for t in cited))
    # A speaker counts as a stated owner only if they commit in the first person.
    committed_speakers = {_norm(t.speaker) for t in cited if _SELF_COMMIT.search(_norm(t.text))}

    owner = item.owner
    if owner is None:
        flags.append(MISSING_OWNER)
    elif not _mentions(owner, evidence) and _norm(owner) not in committed_speakers:
        owner = None
        flags.extend([UNSUPPORTED_OWNER, MISSING_OWNER])

    due = item.due_date
    if due is None:
        flags.append(MISSING_DATE)
    elif not _mentions(due, evidence):
        due = None
        flags.extend([UNSUPPORTED_DATE, MISSING_DATE])

    return item.model_copy(
        update={
            "owner": owner,
            "due_date": due,
            "flags": sorted(set(flags)),
            "status": ReviewStatus.DRAFT,
        }
    )
