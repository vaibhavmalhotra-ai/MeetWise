"""FastAPI app. Run with: uvicorn meetwise.api.main:app --reload"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from meetwise import __version__
from meetwise.ingest.parser import TranscriptError, parse_text
from meetwise.schemas import Meeting

app = FastAPI(title="MeetWise", version=__version__)

# In-memory store for the skeleton; replaced by SQLite/Postgres in v0.1.
_MEETINGS: dict[str, Meeting] = {}


class TextUpload(BaseModel):
    meeting_id: str
    transcript: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.post("/meetings", status_code=201)
def import_meeting(body: TextUpload) -> dict[str, object]:
    try:
        meeting = parse_text(body.meeting_id, body.transcript)
    except TranscriptError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    _MEETINGS[meeting.meeting_id] = meeting
    return {"meeting_id": meeting.meeting_id, "turns": len(meeting.turns)}


@app.get("/meetings/{meeting_id}")
def get_meeting(meeting_id: str) -> Meeting:
    if meeting_id not in _MEETINGS:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return _MEETINGS[meeting_id]
