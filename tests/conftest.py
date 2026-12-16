import json
import pathlib

import pytest


def _meeting(transcripts, specific_span=("1", "2")):
    return {
        "topic_list": [{"topic": "Launch", "relevant_text_span": [["0", "3"]]}],
        "general_query_list": [{"query": "Summarize the whole meeting.",
                                "answer": "The team moved the launch to March."}],
        "specific_query_list": [{
            "query": "What was decided about the launch date?",
            "answer": "The launch moves to March and Tom sends the timeline.",
            "relevant_text_span": [list(specific_span)],
        }],
        "meeting_transcripts": transcripts,
    }


LAUNCH = [
    {"speaker": "Priya", "content": "I think we should move the launch to March."},
    {"speaker": "Tom", "content": ""},  # empty turn: skipped, but indices are kept
    {"speaker": "Tom", "content": "Agreed, the launch moves to March."},
    {"speaker": "Tom", "content": "I will send the revised timeline by Friday."},
    {"speaker": "Priya", "content": "Someone should update the budget."},
]


@pytest.fixture
def qmsum_root(tmp_path: pathlib.Path) -> pathlib.Path:
    """A tiny fake QMSum tree: data/raw/qmsum/ALL/{train,val,test}/<id>.json."""
    root = tmp_path / "qmsum"
    for split, ids in {"train": ["ES0001a"], "val": ["Bmr001"], "test": ["ES2004a", "covid_1"]}.items():
        d = root / "ALL" / split
        d.mkdir(parents=True)
        for mid in ids:
            (d / f"{mid}.json").write_text(json.dumps(_meeting(LAUNCH)))
    return root
