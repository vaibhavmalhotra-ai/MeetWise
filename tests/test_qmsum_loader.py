import json

import pytest

from meetwise.ingest.parser import TranscriptError
from meetwise.ingest.qmsum import domain_of, iter_split, load_meeting, split_ids


def test_splits_are_kept_and_disjoint(qmsum_root):
    ids = split_ids(qmsum_root)
    assert ids == {"train": ["ES0001a"], "val": ["Bmr001"], "test": ["ES2004a", "covid_1"]}
    assert not set(ids["train"]) & set(ids["test"])
    test = list(iter_split("test", qmsum_root))
    assert [m.meeting_id for m in test] == ["ES2004a", "covid_1"]
    assert all(m.split == "test" for m in test)


def test_turn_ids_follow_source_index_and_offsets_hold(qmsum_root):
    m = next(iter_split("test", qmsum_root, ["ES2004a"]))
    ids = [t.turn_id for t in m.meeting.turns]
    # Source turn 1 is empty: skipped, and later turns keep their QMSum index.
    assert ids == ["ES2004a-t0000", "ES2004a-t0002", "ES2004a-t0003", "ES2004a-t0004"]
    full = m.meeting.full_text
    for t in m.meeting.turns:
        assert full[t.char_start : t.char_end] == t.text


def test_gold_spans_map_to_turn_ids(qmsum_root):
    m = next(iter_split("test", qmsum_root, ["ES2004a"]))
    general, specific = m.queries
    assert general.kind == "general" and general.gold_turn_ids == []
    # Span ["1","2"]: turn 1 is empty, so only t0002 exists.
    assert specific.gold_turn_ids == ["ES2004a-t0002"]
    assert m.topics[0].turn_ids == ["ES2004a-t0000", "ES2004a-t0002", "ES2004a-t0003"]


def test_domains():
    assert domain_of("ES2004a") == "Product"
    assert domain_of("Bmr006") == "Academic"
    assert domain_of("Buw001") == "Academic"
    assert domain_of("education_4") == "Committee"


def test_missing_download_has_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="download_qmsum.py"):
        list(iter_split("test", tmp_path))


def test_unknown_meeting_id(qmsum_root):
    with pytest.raises(FileNotFoundError, match="nope"):
        list(iter_split("test", qmsum_root, ["nope"]))


def test_bad_split(qmsum_root):
    with pytest.raises(ValueError):
        list(iter_split("dev", qmsum_root))  # type: ignore[arg-type]


def test_malformed_file(tmp_path):
    p = tmp_path / "x.json"
    p.write_text("{oops")
    with pytest.raises(TranscriptError, match="invalid JSON"):
        load_meeting(p, "test")
    p.write_text(json.dumps({"meeting_transcripts": [{"speaker": "", "content": "hi"}]}))
    with pytest.raises(TranscriptError, match="missing a speaker"):
        load_meeting(p, "test")
