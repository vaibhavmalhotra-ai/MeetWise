import pathlib

from meetwise.ingest.parser import parse_text
from meetwise.pipeline.guards import (
    INVALID_CITATION,
    MISSING_DATE,
    MISSING_OWNER,
    UNSUPPORTED_DATE,
    UNSUPPORTED_OWNER,
    check_action_item,
)
from meetwise.schemas import ActionItem, ReviewStatus

MEETING = parse_text(
    "m1", (pathlib.Path(__file__).parent / "fixtures" / "launch_meeting.txt").read_text()
)


def test_stated_owner_and_date_are_kept():
    item = ActionItem(
        description="Send revised timeline", owner="Tom", due_date="Friday", turn_ids=["m1-t0005"]
    )
    out = check_action_item(item, MEETING)
    assert out.owner == "Tom" and out.due_date == "Friday"
    assert out.flags == []


def test_invented_owner_and_date_are_removed():
    # "Someone should update the budget" names no owner and no date.
    item = ActionItem(
        description="Update budget", owner="Priya", due_date="2026-03-01", turn_ids=["m1-t0004"]
    )
    out = check_action_item(item, MEETING)
    assert out.owner is None and out.due_date is None
    assert {UNSUPPORTED_OWNER, MISSING_OWNER, UNSUPPORTED_DATE, MISSING_DATE} <= set(out.flags)


def test_missing_values_are_flagged():
    item = ActionItem(description="Update budget", turn_ids=["m1-t0004"])
    out = check_action_item(item, MEETING)
    assert MISSING_OWNER in out.flags and MISSING_DATE in out.flags


def test_guard_never_confirms():
    item = ActionItem(
        description="x", owner="Tom", turn_ids=["m1-t0005"], status=ReviewStatus.APPROVED
    )
    assert check_action_item(item, MEETING).status == ReviewStatus.DRAFT


def test_unknown_turn_id_flagged():
    item = ActionItem(description="x", turn_ids=["m1-t9999"])
    assert INVALID_CITATION in check_action_item(item, MEETING).flags


def test_speaker_is_owner_only_with_first_person_commitment():
    m = parse_text("m3", "Ana: I'll draft the agenda.\nBo: Someone should book a room.")
    ok = check_action_item(ActionItem(description="Agenda", owner="Ana", turn_ids=["m3-t0000"]), m)
    bad = check_action_item(ActionItem(description="Room", owner="Bo", turn_ids=["m3-t0001"]), m)
    assert ok.owner == "Ana"
    assert bad.owner is None and UNSUPPORTED_OWNER in bad.flags
