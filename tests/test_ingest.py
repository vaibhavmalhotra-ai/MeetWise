import pathlib

import pytest

from meetwise.ingest.parser import TranscriptError, parse_qmsum, parse_text

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "launch_meeting.txt"


def test_text_parse_ids_and_offsets():
    m = parse_text("m1", FIXTURE.read_text())
    assert len(m.turns) == 6
    assert m.turns[0].turn_id == "m1-t0000"
    assert len({t.turn_id for t in m.turns}) == len(m.turns)
    full = m.full_text
    for t in m.turns:
        assert full[t.char_start : t.char_end] == t.text


def test_continuation_line_joins_previous_turn():
    m = parse_text("m2", "A: hello\nthere\nB: hi")
    assert [t.text for t in m.turns] == ["hello there", "hi"]


@pytest.mark.parametrize("raw", ["", "   \n\n", "no speaker label here"])
def test_bad_text_raises(raw):
    with pytest.raises(TranscriptError):
        parse_text("bad", raw)


def test_qmsum_parse():
    data = {
        "meeting_transcripts": [
            {"speaker": "Chair", "content": "I call the meeting to order."},
            {"speaker": "Member", "content": ""},
            {"speaker": "Member", "content": "Thank you, Chair."},
        ]
    }
    m = parse_qmsum("q1", data)
    assert [t.speaker for t in m.turns] == ["Chair", "Member"]


def test_qmsum_invalid_json():
    with pytest.raises(TranscriptError, match="Invalid JSON"):
        parse_qmsum("q2", "{not json")
