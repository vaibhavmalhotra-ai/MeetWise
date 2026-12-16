"""Run the B0 single-shot baseline and print its JSON output.

Usage:
    python scripts/run_baseline.py                       # first 3 QMSum test meetings
    python scripts/run_baseline.py --meeting-ids ES2004a --query "What was decided about price?"
    python scripts/run_baseline.py --file tests/fixtures/launch_meeting.txt
    python scripts/run_baseline.py --mock                # offline, no API key needed

Outputs go to data/runs/baseline/ (git-ignored), with one cost-log line per LLM call in
calls.jsonl.
"""

from __future__ import annotations

import argparse
import itertools
import json
import pathlib
import sys

from meetwise.config import ROOT, Settings
from meetwise.ingest.parser import parse_text
from meetwise.ingest.qmsum import iter_split
from meetwise.llm.client import CostTracker, LLMError, make_llm
from meetwise.pipeline.baseline import run_b0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="B0 single-shot baseline")
    ap.add_argument("--split", default="test", choices=["train", "val", "test"])
    ap.add_argument("--n", type=int, default=3, help="number of meetings (if no --meeting-ids)")
    ap.add_argument("--meeting-ids", nargs="*")
    ap.add_argument("--file", type=pathlib.Path, help="plain-text transcript (Speaker: text)")
    ap.add_argument("--query", default=None)
    ap.add_argument("--mock", action="store_true", help="use the offline MockLLM")
    args = ap.parse_args(argv)

    settings = Settings.from_env()
    llm = make_llm(settings, force_mock=args.mock)
    out_dir = ROOT / "data" / "runs" / "baseline"
    tracker = CostTracker(settings.max_run_cost_usd, out_dir / "calls.jsonl")

    if args.file:
        meetings = [parse_text(args.file.stem, args.file.read_text(encoding="utf-8"))]
    else:
        it = iter_split(args.split, meeting_ids=args.meeting_ids)
        qms = list(it if args.meeting_ids else itertools.islice(it, args.n))
        meetings = [m.meeting for m in qms]

    print(f"B0 with model {llm.model} on {len(meetings)} meeting(s)", file=sys.stderr)
    status = 0
    for meeting in meetings:
        try:
            res = run_b0(meeting, llm, args.query, tracker,
                         max_transcript_chars=settings.max_transcript_chars,
                         max_output_tokens=settings.llm_max_tokens)
        except LLMError as e:
            print(f"{meeting.meeting_id}: FAILED: {e}", file=sys.stderr)
            status = 1
            continue
        out = res.model_dump(exclude={"raw_output"})
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{meeting.meeting_id}.json").write_text(json.dumps(res.model_dump(), indent=2))
        print(json.dumps(out, indent=2))
    print(f"Cost summary: {tracker.summary()}", file=sys.stderr)
    return status


if __name__ == "__main__":
    sys.exit(main())
