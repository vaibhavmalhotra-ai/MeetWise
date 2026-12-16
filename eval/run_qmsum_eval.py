"""Run a QMSum evaluation from a config file and write a markdown report.

Usage:
    python eval/run_qmsum_eval.py --config eval/configs/v0.1-small.json
    python eval/run_qmsum_eval.py --config eval/configs/v0.1-small.json --mock

Without Anthropic credentials (ANTHROPIC_API_KEY in .env, or `ant auth login`) B0 falls back
to the offline MockLLM and the report says so.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

from meetwise.config import ROOT, Settings
from meetwise.eval.qmsum_eval import EvalConfig, render_report, run_eval
from meetwise.llm.client import make_llm


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="QMSum evaluation (lexical floor + B0)")
    ap.add_argument("--config", type=pathlib.Path, required=True)
    ap.add_argument("--mock", action="store_true", help="use the offline MockLLM")
    ap.add_argument("--report", type=pathlib.Path, default=None,
                    help="markdown report path (default docs/reports/<name>[-mock].md)")
    args = ap.parse_args(argv)

    cfg = EvalConfig.from_file(args.config)
    settings = Settings.from_env()
    llm = make_llm(settings, force_mock=args.mock)
    out_dir = ROOT / "data" / "runs" / cfg.name
    print(f"Running {cfg.name} on QMSum {cfg.split} with model {llm.model} ...")
    metrics = run_eval(
        cfg, llm, out_dir,
        max_cost_usd=settings.max_run_cost_usd,
        max_transcript_chars=settings.max_transcript_chars,
        max_output_tokens=settings.llm_max_tokens,
    )
    suffix = "-mock" if metrics["mock"] else ""
    report = args.report or ROOT / "docs" / "reports" / f"{cfg.name}{suffix}.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(render_report(metrics))
    print(json.dumps({s: v["all"] for s, v in metrics["systems"].items()}, indent=2))
    print(f"Cost: {metrics['cost']}")
    print(f"Raw outputs: {out_dir}\nReport: {report}")
    return 1 if metrics["failures"] else 0


if __name__ == "__main__":
    sys.exit(main())
