"""Load QMSum meetings (downloaded by scripts/download_qmsum.py) with their official splits.

Each meeting becomes a `Meeting` whose turn IDs are `<meeting_id>-t<NNNN>`, where NNNN is the
index in QMSum's `meeting_transcripts`. QMSum's `relevant_text_span` annotations use the same
indices, so gold evidence maps directly onto turn IDs (empty turns are skipped, never renumbered).
"""

from __future__ import annotations

import json
import pathlib
from collections.abc import Iterator
from typing import Literal

from pydantic import BaseModel

from meetwise.ingest.parser import TranscriptError, parse_qmsum
from meetwise.schemas import Meeting

SPLITS = ("train", "val", "test")
Split = Literal["train", "val", "test"]
DEFAULT_ROOT = pathlib.Path(__file__).resolve().parents[3] / "data" / "raw" / "qmsum"

# QMSum file-name prefixes -> domain (AMI product meetings, ICSI academic, parliamentary).
_DOMAIN_PREFIXES = {
    "Product": ("ES", "IS", "TS"),
    "Academic": ("Bed", "Bmr", "Bro", "Bns", "Bdb", "Bsr", "Btr", "Buw"),
}


def domain_of(meeting_id: str) -> str:
    for domain, prefixes in _DOMAIN_PREFIXES.items():
        if meeting_id.startswith(prefixes):
            return domain
    return "Committee"


class QMSumQuery(BaseModel):
    query_id: str
    kind: Literal["general", "specific"]
    query: str
    answer: str
    gold_turn_ids: list[str] = []  # turns in relevant_text_span (empty for general queries)


class QMSumTopic(BaseModel):
    topic: str
    turn_ids: list[str]


class QMSumMeeting(BaseModel):
    split: Split
    domain: str
    meeting: Meeting
    queries: list[QMSumQuery]
    topics: list[QMSumTopic]

    @property
    def meeting_id(self) -> str:
        return self.meeting.meeting_id


def _span_turn_ids(meeting: Meeting, spans: list[list[str]] | None) -> list[str]:
    """Expand [["12","130"], ...] (inclusive source indices) to existing turn IDs, in order."""
    by_src = {t.source_index: t.turn_id for t in meeting.turns}
    out: list[str] = []
    for span in spans or []:
        if len(span) != 2:
            continue
        start, end = int(span[0]), int(span[1])
        out.extend(by_src[i] for i in range(start, end + 1) if i in by_src)
    return list(dict.fromkeys(out))


def load_meeting(path: pathlib.Path, split: Split) -> QMSumMeeting:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise TranscriptError(f"{path.name}: invalid JSON at line {e.lineno}: {e.msg}") from e
    meeting_id = path.stem
    meeting = parse_qmsum(meeting_id, data)
    meeting.title = meeting_id
    queries: list[QMSumQuery] = []
    for i, q in enumerate(data.get("general_query_list") or []):
        queries.append(
            QMSumQuery(query_id=f"{meeting_id}-g{i}", kind="general", query=q["query"],
                       answer=q["answer"])
        )
    for i, q in enumerate(data.get("specific_query_list") or []):
        queries.append(
            QMSumQuery(
                query_id=f"{meeting_id}-s{i}",
                kind="specific",
                query=q["query"],
                answer=q["answer"],
                gold_turn_ids=_span_turn_ids(meeting, q.get("relevant_text_span")),
            )
        )
    topics = [
        QMSumTopic(topic=t["topic"], turn_ids=_span_turn_ids(meeting, t.get("relevant_text_span")))
        for t in data.get("topic_list") or []
    ]
    return QMSumMeeting(
        split=split, domain=domain_of(meeting_id), meeting=meeting, queries=queries, topics=topics
    )


def split_dir(root: pathlib.Path, split: Split) -> pathlib.Path:
    if split not in SPLITS:
        raise ValueError(f"Unknown split {split!r}; expected one of {SPLITS}")
    d = root / "ALL" / split
    if not d.is_dir():
        raise FileNotFoundError(
            f"{d} not found. Run `python scripts/download_qmsum.py` first."
        )
    return d


def iter_split(
    split: Split, root: pathlib.Path = DEFAULT_ROOT, meeting_ids: list[str] | None = None
) -> Iterator[QMSumMeeting]:
    """Yield meetings of one split in a stable (sorted) order, optionally only `meeting_ids`."""
    d = split_dir(root, split)
    paths = sorted(d.glob("*.json"))
    if meeting_ids is not None:
        wanted = set(meeting_ids)
        paths = [p for p in paths if p.stem in wanted]
        missing = wanted - {p.stem for p in paths}
        if missing:
            raise FileNotFoundError(f"Not in split {split!r}: {sorted(missing)}")
    for p in paths:
        yield load_meeting(p, split)


def split_ids(root: pathlib.Path = DEFAULT_ROOT) -> dict[str, list[str]]:
    """Meeting IDs per split, to check that splits do not overlap."""
    return {s: sorted(p.stem for p in split_dir(root, s).glob("*.json")) for s in SPLITS}
