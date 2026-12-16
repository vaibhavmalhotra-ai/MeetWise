"""Parse transcripts into turns with stable IDs and character offsets."""

from __future__ import annotations

import json
import re
from typing import Any

from meetwise.schemas import Meeting, Turn


class TranscriptError(ValueError):
    """Raised for malformed or empty transcripts, with a user-facing message."""


_LINE = re.compile(r"^\s*([^:\n]{1,80}):\s*(.+?)\s*$")


def _build_turns(
    meeting_id: str, pairs: list[tuple[str, str]], source_indices: list[int] | None = None
) -> list[Turn]:
    """Build turns with offsets into `Meeting.full_text`.

    If `source_indices` is given, turn IDs use the source position (so IDs stay aligned with
    dataset annotations even when empty turns are skipped); otherwise they use the turn index.
    """
    turns: list[Turn] = []
    offset = 0
    for i, (speaker, text) in enumerate(pairs):
        src = source_indices[i] if source_indices is not None else None
        turns.append(
            Turn(
                turn_id=f"{meeting_id}-t{(i if src is None else src):04d}",
                index=i,
                speaker=speaker,
                text=text,
                char_start=offset,
                char_end=offset + len(text),
                source_index=src,
            )
        )
        offset += len(text) + 1  # "\n" separator, matches Meeting.full_text
    return turns


def parse_text(meeting_id: str, raw: str) -> Meeting:
    """Parse `Speaker: utterance` lines. Lines without a speaker continue the previous turn."""
    pairs: list[tuple[str, str]] = []
    for lineno, line in enumerate(raw.splitlines(), start=1):
        if not line.strip():
            continue
        m = _LINE.match(line)
        if m:
            pairs.append((m.group(1).strip(), m.group(2)))
        elif pairs:
            speaker, text = pairs[-1]
            pairs[-1] = (speaker, f"{text} {line.strip()}")
        else:
            raise TranscriptError(f"Line {lineno} has no speaker label: {line[:60]!r}")
    if not pairs:
        raise TranscriptError("Transcript is empty.")
    return Meeting(meeting_id=meeting_id, source="text", turns=_build_turns(meeting_id, pairs))


def parse_qmsum(meeting_id: str, data: dict[str, Any] | str) -> Meeting:
    """Parse a QMSum meeting JSON object (uses `meeting_transcripts`)."""
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError as e:
            raise TranscriptError(f"Invalid JSON at line {e.lineno}: {e.msg}") from e
    items = data.get("meeting_transcripts") if isinstance(data, dict) else None
    if not items:
        raise TranscriptError("No 'meeting_transcripts' list found.")
    pairs: list[tuple[str, str]] = []
    sources: list[int] = []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            raise TranscriptError(f"Turn {i} is not an object.")
        speaker = (item.get("speaker") or "").strip()
        content = (item.get("content") or "").strip()
        if not speaker:
            raise TranscriptError(f"Turn {i} is missing a speaker.")
        if content:
            pairs.append((speaker, content))
            sources.append(i)
    if not pairs:
        raise TranscriptError("All turns are empty.")
    turns = _build_turns(meeting_id, pairs, source_indices=sources)
    return Meeting(meeting_id=meeting_id, source="qmsum", turns=turns)
