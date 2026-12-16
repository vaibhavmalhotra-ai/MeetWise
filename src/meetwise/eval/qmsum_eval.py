"""Held-out QMSum evaluation: query summaries (ROUGE) and evidence recall, with cost logging.

Systems:
- `lexical`: BM25 top-k turns as the answer (sanity floor; no LLM).
- `B0`: single-shot LLM baseline (meetwise.pipeline.baseline).

Outputs (git-ignored, under data/runs/<name>/): predictions.jsonl, calls.jsonl, metrics.json.
A short markdown report with aggregate numbers only (no transcript or reference text) can be
written to docs/reports/ and committed.
"""

from __future__ import annotations

import json
import pathlib
import subprocess
import time
from dataclasses import dataclass, field
from typing import Any

from meetwise.eval.metrics import (
    ROUGE_TYPES,
    evidence_precision,
    evidence_recall,
    mean_or_none,
    rouge_f1,
)
from meetwise.ingest.qmsum import DEFAULT_ROOT, iter_split
from meetwise.llm.client import LLM, BudgetExceeded, CostTracker, LLMError
from meetwise.llm.pricing import cost_usd
from meetwise.pipeline.baseline import GuardStats, run_b0
from meetwise.retrieval.bm25 import lexical_baseline


@dataclass
class EvalConfig:
    name: str
    split: str = "test"
    meeting_ids: list[str] | None = None  # None = every meeting in the split
    systems: list[str] = field(default_factory=lambda: ["lexical", "B0"])
    max_queries_per_meeting: int | None = None
    lexical_k: int = 10
    lexical_words: int = 120

    @classmethod
    def from_file(cls, path: pathlib.Path) -> EvalConfig:
        return cls(**json.loads(path.read_text()))


def _git_commit() -> str | None:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def run_eval(
    cfg: EvalConfig,
    llm: LLM,
    out_dir: pathlib.Path,
    data_root: pathlib.Path = DEFAULT_ROOT,
    max_cost_usd: float = 5.0,
    max_transcript_chars: int = 360_000,
    max_output_tokens: int = 16000,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in ("predictions.jsonl", "calls.jsonl"):
        (out_dir / name).unlink(missing_ok=True)
    tracker = CostTracker(max_cost_usd=max_cost_usd, log_path=out_dir / "calls.jsonl")
    rows: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    guard = GuardStats()
    meetings = list(iter_split(cfg.split, data_root, cfg.meeting_ids))  # type: ignore[arg-type]
    stopped_early = None
    t0 = time.time()

    for qm in meetings:
        queries = qm.queries[: cfg.max_queries_per_meeting]
        for q in queries:
            base = {
                "meeting_id": qm.meeting_id,
                "domain": qm.domain,
                "query_id": q.query_id,
                "kind": q.kind,
                "n_gold": len(q.gold_turn_ids),
            }
            if "lexical" in cfg.systems:
                text, ids = lexical_baseline(qm.meeting, q.query, cfg.lexical_k, cfg.lexical_words)
                rows.append({**base, "system": "lexical", **_score(text, ids, q)})
            if "B0" in cfg.systems and stopped_early is None:
                try:
                    res = run_b0(
                        qm.meeting,
                        llm,
                        q.query,
                        tracker,
                        max_transcript_chars=max_transcript_chars,
                        max_output_tokens=max_output_tokens,
                        log_context={"query_id": q.query_id},
                    )
                except BudgetExceeded as e:
                    stopped_early = str(e)
                    failures.append({"query_id": q.query_id, "error": str(e)})
                    continue
                except LLMError as e:
                    failures.append({"query_id": q.query_id, "error": str(e)})
                    rows.append({**base, "system": "B0", "failed": True})
                    continue
                for k, v in res.stats.model_dump().items():
                    setattr(guard, k, getattr(guard, k) + v)
                rows.append(
                    {
                        **base,
                        "system": "B0",
                        **_score(res.summary_text, res.cited_turn_ids, q),
                        "attempts": res.attempts,
                        "truncated": res.truncated,
                        "n_decisions": len(res.decisions),
                        "n_actions": len(res.action_items),
                        "cost_usd": res.cost_usd,
                        "output": res.model_dump(
                            include={
                                "summary",
                                "decisions",
                                "action_items",
                                "dropped_action_items",
                                "stats",
                            }
                        ),
                    }
                )

    with (out_dir / "predictions.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")

    metrics = {
        "name": cfg.name,
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "git_commit": _git_commit(),
        "model": llm.model,
        "mock": llm.model == "mock",
        "config": cfg.__dict__,
        "n_meetings": len(meetings),
        "meetings": [{"id": m.meeting_id, "domain": m.domain} for m in meetings],
        "n_queries": len({r["query_id"] for r in rows}),
        "systems": {s: _aggregate([r for r in rows if r["system"] == s]) for s in cfg.systems},
        "b0_guard": guard.model_dump() if "B0" in cfg.systems else None,
        "cost": {
            **tracker.summary(),
            # What these exact token counts would cost on Haiku 5.5 (useful for mock runs).
            "haiku_5_5_equivalent_usd": round(
                sum(
                    cost_usd("claude-haiku-5-5", c["input_tokens"], c["output_tokens"])
                    for c in tracker.calls
                ),
                6,
            ),
        },
        "wall_time_s": round(time.time() - t0, 1),
        "failures": failures,
        "stopped_early": stopped_early,
    }
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    return metrics


def _score(text: str, ids: list[str], q: Any) -> dict[str, Any]:
    return {
        **rouge_f1(text, q.answer),
        "evidence_recall": evidence_recall(ids, q.gold_turn_ids),
        "evidence_precision": evidence_precision(ids, q.gold_turn_ids),
        "n_cited": len(ids),
        "pred_words": len(text.split()),
        "ref_words": len(q.answer.split()),
    }


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    ok = [r for r in rows if not r.get("failed")]
    out: dict[str, Any] = {"n": len(rows), "failed": len(rows) - len(ok)}
    for kind in ("all", "general", "specific"):
        sub = ok if kind == "all" else [r for r in ok if r["kind"] == kind]
        out[kind] = {
            "n": len(sub),
            **{k: mean_or_none(r[k] for r in sub) for k in ROUGE_TYPES},
            "evidence_recall": mean_or_none(r["evidence_recall"] for r in sub),
            "evidence_precision": mean_or_none(r["evidence_precision"] for r in sub),
            "pred_words": mean_or_none(r["pred_words"] for r in sub),
        }
    return out


# ------------------------------------------------------------------------------ report


def _f(v: float | None, pct: bool = False) -> str:
    if v is None:
        return "n/a"
    return f"{100 * v:.1f}" if pct else f"{v:.3f}"


def render_report(m: dict[str, Any]) -> str:
    cfg = m["config"]
    lines = [
        f"# Evaluation report: {m['name']}",
        "",
        f"- Date (UTC): {m['created_utc']}; commit `{m['git_commit']}`",
        (
            f"- Split: QMSum **{cfg['split']}** (held out); {m['n_meetings']} meetings, "
            f"{m['n_queries']} queries"
        ),
        "- Meetings: " + ", ".join(f"{x['id']} ({x['domain']})" for x in m["meetings"]),
        f"- LLM: `{m['model']}`",
        "",
    ]
    if m["mock"]:
        lines += [
            (
                "> **Mock run.** No API key was available, so B0 used the offline `MockLLM` "
                "(keyword rules). B0 numbers below only show that the pipeline, logging and metrics "
                "run end-to-end; they are **not** model results. The lexical row is real."
            ),
            "",
        ]
    lines += [
        "## Query-summary quality and evidence",
        "",
        (
            "ROUGE F1 (×100) against QMSum reference answers. Evidence recall/precision compare "
            "the turns a system cites (B0) or retrieves (lexical, top-k) with QMSum "
            "`relevant_text_span` turns (specific queries only)."
        ),
        "",
        (
            "| System | Queries | ROUGE-1 | ROUGE-2 | ROUGE-L | Evidence recall | Evidence precision "
            "| Avg words | Failed |"
        ),
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for s, agg in m["systems"].items():
        a = agg["all"]
        sp = agg["specific"]
        lines.append(
            f"| {s} | {a['n']} | {_f(a['rouge1'], True)} | {_f(a['rouge2'], True)} | "
            f"{_f(a['rougeL'], True)} | {_f(sp['evidence_recall'])} | "
            f"{_f(sp['evidence_precision'])} | {round(a['pred_words'] or 0)} | {agg['failed']} |"
        )
    lines += [
        "",
        "By query type (ROUGE-L ×100):",
        "",
        "| System | General | Specific |",
        "|---|---|---|",
    ]
    for s, agg in m["systems"].items():
        lines.append(
            f"| {s} | {_f(agg['general']['rougeL'], True)} (n={agg['general']['n']}) | "
            f"{_f(agg['specific']['rougeL'], True)} (n={agg['specific']['n']}) |"
        )
    g = m.get("b0_guard")
    if g:
        lines += [
            "",
            "## B0 owner/date guard",
            "",
            (
                "How often B0 proposed an owner or due date that the cited turns do not support "
                "(the guard set it to null and flagged it). QMSum has no gold action items, so this "
                "is a count of unsupported values, not precision."
            ),
            "",
            (
                "| Action items | Owners proposed | Owners removed | Dates proposed | Dates removed "
                "| Citations | Invalid citations |"
            ),
            "|---|---|---|---|---|---|---|",
            (
                f"| {g['action_items']} | {g['owners_proposed']} | {g['owners_removed']} | "
                f"{g['dates_proposed']} | {g['dates_removed']} | {g['citations_total']} | "
                f"{g['citations_invalid']} |"
            ),
        ]
    c = m["cost"]
    lines += [
        "",
        "## Cost and latency",
        "",
        f"- LLM calls: {c['calls']} ({c['cached_calls']} served from cache)",
        f"- Tokens: {c['input_tokens']:,} input, {c['output_tokens']:,} output",
        f"- Spend this run: ${c['cost_usd']:.4f} (without cache: ${c['uncached_cost_usd']:.4f})",
        f"- Mean latency per live call: {c['mean_latency_s']} s; wall time {m['wall_time_s']} s",
    ]
    if m["mock"]:
        lines.append(
            "- Estimated cost of the same calls on Claude Haiku 5.5 (~4 chars/token, "
            f"excluding thinking tokens): ${c['haiku_5_5_equivalent_usd']:.4f}"
        )
    lines += ["", "## Failures", ""]
    if m["failures"] or m["stopped_early"]:
        lines += [f"- `{x['query_id']}`: {x['error']}" for x in m["failures"]]
        if m["stopped_early"]:
            lines.append(f"- Run stopped early: {m['stopped_early']}")
    else:
        lines.append("- None.")
    lines += [
        "",
        "## Notes and limitations",
        "",
        "- Small sample (v0.1 feasibility check); differences of a few ROUGE points are noise.",
        (
            "- ROUGE rewards wording overlap, not faithfulness. Faithfulness and evidence support "
            "need the human-reviewed set planned for v0.2/v1.0."
        ),
        (
            "- Re-run: `python eval/run_qmsum_eval.py --config "
            f"eval/configs/{m['name']}.json` (raw outputs go to `data/runs/{m['name']}/`)."
        ),
    ]
    return "\n".join(lines) + "\n"
