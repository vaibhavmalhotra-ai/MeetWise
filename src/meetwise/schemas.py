"""Core data schemas. Every generated claim and action item cites turn IDs."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class Turn(BaseModel):
    turn_id: str
    index: int
    speaker: str
    text: str
    char_start: int = Field(description="Offset of this turn in the meeting's concatenated text")
    char_end: int
    source_index: int | None = Field(
        default=None,
        description="Position in the source file (QMSum: index in meeting_transcripts, "
        "which relevant_text_span refers to). None for uploads.",
    )


class Meeting(BaseModel):
    meeting_id: str
    title: str | None = None
    source: str = "upload"
    turns: list[Turn]

    @property
    def full_text(self) -> str:
        return "\n".join(t.text for t in self.turns)


class UtteranceType(str, Enum):
    PROPOSAL = "proposal"
    QUESTION = "question"
    TENTATIVE_AGREEMENT = "tentative_agreement"
    CONFIRMED_DECISION = "confirmed_decision"
    ACTION_REQUEST = "action_request"


class Claim(BaseModel):
    text: str
    type: UtteranceType | None = None
    turn_ids: list[str] = Field(min_length=1)


class ReviewStatus(str, Enum):
    DRAFT = "draft"
    APPROVED = "approved"
    REJECTED = "rejected"


class ActionItem(BaseModel):
    description: str
    owner: str | None = None
    due_date: str | None = None
    turn_ids: list[str] = Field(min_length=1)
    flags: list[str] = Field(default_factory=list)
    status: ReviewStatus = ReviewStatus.DRAFT
