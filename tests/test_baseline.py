import json

import pytest

from meetwise.ingest.parser import parse_text
from meetwise.llm.client import CostTracker, MockLLM, ScriptedLLM
from meetwise.pipeline.baseline import B0Error, build_prompt, run_b0
from meetwise.pipeline.guards import INVALID_CITATION, UNSUPPORTED_DATE, UNSUPPORTED_OWNER

MEETING = parse_text(
    "m1",
    "Priya: I think we should move the launch to March.\n"
    "Tom: That could work, but marketing needs to confirm.\n"
    "Priya: Okay, let's agree: launch moves to March.\n"
    "Tom: Agreed.\n"
    "Priya: Someone should update the budget.\n"
    "Tom: I will send the revised timeline by Friday.",
)


def _out(**kw):
    base = {
        "summary": [{"text": "The launch moves to March.", "turn_ids": ["t0002", "t0003"]}],
        "decisions": [{"text": "Launch in March", "status": "confirmed_decision",
                       "turn_ids": ["t0002"]}],
        "action_items": [],
    }
    return json.dumps({**base, **kw})


def test_prompt_uses_short_ids_and_query():
    prompt, truncated = build_prompt(MEETING, "When is the launch?", 10_000)
    assert "[t0000] Priya: I think we should move the launch to March." in prompt
    assert "QUERY: When is the launch?" in prompt and not truncated


def test_truncation_is_reported():
    prompt, truncated = build_prompt(MEETING, None, 120)
    assert truncated and "transcript cut after" in prompt
    res = run_b0(MEETING, ScriptedLLM([_out()]), max_transcript_chars=120)
    assert res.truncated


def test_citations_are_mapped_to_full_turn_ids():
    res = run_b0(MEETING, ScriptedLLM([_out()]))
    assert res.summary[0].turn_ids == ["m1-t0002", "m1-t0003"]
    assert res.decisions[0].status == "confirmed_decision"
    assert res.cited_turn_ids == ["m1-t0002", "m1-t0003"]


def test_guard_removes_invented_owner_and_date():
    actions = [
        # Supported: Tom commits in the first person and says Friday.
        {"description": "Send revised timeline", "owner": "Tom", "due_date": "Friday",
         "turn_ids": ["t0005"]},
        # Invented: nobody took the budget task and no date was said.
        {"description": "Update budget", "owner": "Priya", "due_date": "2026-03-01",
         "turn_ids": ["t0004"]},
    ]
    res = run_b0(MEETING, ScriptedLLM([_out(action_items=actions)]))
    ok, bad = res.action_items
    assert (ok.owner, ok.due_date, ok.flags) == ("Tom", "Friday", [])
    assert bad.owner is None and bad.due_date is None
    assert {UNSUPPORTED_OWNER, UNSUPPORTED_DATE} <= set(bad.flags)
    assert all(a.status == "draft" for a in res.action_items)
    s = res.stats
    assert (s.owners_proposed, s.owners_removed, s.dates_proposed, s.dates_removed) == (2, 1, 2, 1)
    # The raw LLM output is kept for analysis.
    assert res.raw_output["action_items"][1]["owner"] == "Priya"


def test_invalid_citations_are_flagged_and_uncited_actions_dropped():
    out = _out(
        summary=[{"text": "Something", "turn_ids": ["t0002", "t9999", "banana"]}],
        action_items=[{"description": "Ghost task", "owner": "Tom", "due_date": None,
                       "turn_ids": ["t9999"]}],
    )
    res = run_b0(MEETING, ScriptedLLM([out]))
    assert res.summary[0].turn_ids == ["m1-t0002"]
    assert INVALID_CITATION in res.summary[0].flags
    assert res.action_items == []
    assert res.dropped_action_items[0]["reason"] == "no_valid_citation"
    assert res.stats.citations_invalid == 3 and res.stats.owners_removed == 1


def test_invalid_json_is_retried_and_logged(tmp_path):
    tracker = CostTracker(log_path=tmp_path / "calls.jsonl")
    res = run_b0(MEETING, ScriptedLLM(["not json", _out()]), tracker=tracker)
    assert res.attempts == 2
    rows = [json.loads(x) for x in (tmp_path / "calls.jsonl").read_text().splitlines()]
    assert [r["ok"] for r in rows] == [False, True]
    assert rows[0]["system"] == "B0" and rows[0]["meeting_id"] == "m1"


def test_gives_up_after_two_bad_answers():
    with pytest.raises(B0Error, match="no valid JSON"):
        run_b0(MEETING, ScriptedLLM(["{}", '{"summary": "wrong type"}']))


def test_mock_llm_runs_end_to_end():
    res = run_b0(MEETING, MockLLM(), "What did Tom agree to do?")
    assert res.model == "mock" and res.summary
    assert all(t.startswith("m1-t") for s in res.summary for t in s.turn_ids)
    tom = [a for a in res.action_items if a.owner == "Tom"]
    assert tom and tom[0].due_date == "Friday"
