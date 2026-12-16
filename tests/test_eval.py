import json

from meetwise.eval.metrics import evidence_precision, evidence_recall, rouge_f1
from meetwise.eval.qmsum_eval import EvalConfig, render_report, run_eval
from meetwise.ingest.qmsum import iter_split
from meetwise.llm.client import MockLLM
from meetwise.retrieval.bm25 import lexical_baseline


def test_evidence_metrics():
    assert evidence_recall(["a", "b"], ["b", "c"]) == 0.5
    assert evidence_precision(["a", "b", "c", "d"], ["b"]) == 0.25
    assert evidence_recall(["a"], []) is None


def test_rouge_identical_is_one():
    assert rouge_f1("the launch moves to March", "the launch moves to March")["rougeL"] == 1.0


def test_lexical_baseline_finds_relevant_turn(qmsum_root):
    m = next(iter_split("test", qmsum_root, ["ES2004a"])).meeting
    text, ids = lexical_baseline(m, "revised timeline", k=1)
    assert ids == ["ES2004a-t0003"] and "timeline" in text


def test_eval_runs_end_to_end_with_mock(qmsum_root, tmp_path):
    cfg = EvalConfig(name="unit", split="test")
    out = tmp_path / "run"
    m = run_eval(cfg, MockLLM(), out, data_root=qmsum_root)
    assert m["mock"] and m["n_meetings"] == 2 and m["n_queries"] == 4
    assert m["systems"]["B0"]["failed"] == 0
    assert m["cost"]["calls"] == 4
    assert (out / "predictions.jsonl").exists() and (out / "calls.jsonl").exists()
    assert json.loads((out / "metrics.json").read_text())["name"] == "unit"
    report = render_report(m)
    assert "Mock run" in report and "| B0 |" in report and "| lexical |" in report
    # Reports hold aggregates only: no reference answers or transcript text.
    assert "revised timeline" not in report and "moves to March" not in report
