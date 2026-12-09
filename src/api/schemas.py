from datetime import date, datetime, time
from typing import Any, Optional, List, Dict, Literal
from pydantic import BaseModel, field_validator, ConfigDict


# Task schemas
class TaskCreate(BaseModel):
    title: str
    course: Optional[str] = None
    estimated_minutes: int
    priority: int
    due_date: date
    notes: Optional[str] = None

    @field_validator("estimated_minutes")
    @classmethod
    def check_estimated_minutes(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("estimated_minutes must be greater than 0")
        return v

    @field_validator("priority")
    @classmethod
    def check_priority(cls, v: int) -> int:
        if v < 1 or v > 5:
            raise ValueError("priority must be between 1 and 5")
        return v

    @field_validator("due_date")
    @classmethod
    def check_due_date(cls, v: date) -> date:
        if v < date.today():
            raise ValueError("due_date cannot be in the past")
        return v


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    course: Optional[str] = None
    estimated_minutes: Optional[int] = None
    priority: Optional[int] = None
    due_date: Optional[date] = None
    notes: Optional[str] = None


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    course: Optional[str]
    estimated_minutes: int
    priority: int
    due_date: date
    notes: Optional[str]


# Event schemas
class EventCreate(BaseModel):
    name: str
    date: date
    start_time: time
    end_time: time
    category: Optional[str] = None

    @field_validator("end_time", mode="after")
    @classmethod
    def check_time_order(cls, end_time: time, info) -> time:
        start_time = info.data.get("start_time")
        if start_time is not None and end_time <= start_time:
            raise ValueError("end_time must be after start_time")
        return end_time


class EventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    date: date
    start_time: time
    end_time: time
    category: Optional[str]


# Plan schemas
class PlanRequest(BaseModel):
    """All fields are optional — defaults match the CLI defaults."""
    sleep: float = 7.0
    workouts: int = 3
    meals: int = 3
    self_care: int = 2
    earliest: str = "08:00"
    latest: str = "22:00"
    block_minutes: int = 60
    break_minutes: int = 15

    @field_validator("sleep")
    @classmethod
    def check_sleep(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("sleep must be greater than 0")
        return v

    @field_validator("workouts", "meals", "self_care")
    @classmethod
    def check_non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError("value must be non-negative")
        return v

    @field_validator("block_minutes")
    @classmethod
    def check_block(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("block_minutes must be greater than 0")
        return v

    @field_validator("break_minutes")
    @classmethod
    def check_break(cls, v: int) -> int:
        if v < 0:
            raise ValueError("break_minutes cannot be negative")
        return v


class PlanBlockResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    day: date
    start_time: time
    end_time: time
    category: str


class PlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: date
    week_start: date
    weekly_balance_score: Optional[float]
    blocks: List[PlanBlockResponse]


class PlanSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: date
    week_start: date
    weekly_balance_score: Optional[float]
    
# Mentor schemas
class ConversationMessage(BaseModel):
    role: str
    content: str


class MentorRequest(BaseModel):
    plan_id: Optional[int] = None  # if None, uses the latest plan
    question: str
    conversation_history: Optional[List[ConversationMessage]] = None


class MentorResponse(BaseModel):
    answer: str
    conversation_history: List[ConversationMessage]
    plan_id: int


# Study assistant schemas
StudyKind = Literal["notes", "flashcards", "questions", "bundle", "video_script"]


class StudyRequest(BaseModel):
    """Request one generated study artifact for a topic."""

    kind: StudyKind = "notes"
    topic: str
    context: Optional[str] = None      # syllabus excerpt, chapter text, pasted notes
    level: str = "university undergraduate"
    count: int = 12                    # cards or questions to generate
    minutes: int = 5                   # target video length
    days: int = 7                      # planning horizon for bundle/questions
    start_date: Optional[date] = None  # anchors every review date; defaults to today

    @field_validator("topic")
    @classmethod
    def check_topic(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("topic must not be empty")
        return v.strip()

    @field_validator("count")
    @classmethod
    def check_count(cls, v: int) -> int:
        if v < 1 or v > 40:
            raise ValueError("count must be between 1 and 40")
        return v

    @field_validator("minutes")
    @classmethod
    def check_minutes(cls, v: int) -> int:
        if v < 1 or v > 30:
            raise ValueError("minutes must be between 1 and 30")
        return v

    @field_validator("days")
    @classmethod
    def check_days(cls, v: int) -> int:
        if v < 1 or v > 60:
            raise ValueError("days must be between 1 and 60")
        return v


class TechniqueInfo(BaseModel):
    """One entry in the study-technique knowledge base."""

    id: str
    name: str
    evidence: str
    citation: str
    summary: str
    best_for: List[str]


# Study review loop schemas
Grade = Literal["again", "hard", "good", "easy"]


class ReviewRequest(BaseModel):
    """Grade one stored card and reschedule it.

    `session_minutes` is self-reported: only the student knows how long the
    session actually ran, and it is one of the features a personalised plan
    would use, so it is part of the outcome rather than guessed at.
    """

    card_id: int
    grade: Grade
    session_minutes: int = 10

    @field_validator("session_minutes")
    @classmethod
    def check_session_minutes(cls, v: int) -> int:
        if v < 0 or v > 600:
            raise ValueError("session_minutes must be between 0 and 600")
        return v


class ReviewResponse(BaseModel):
    """What the grade did to the card."""

    card_id: int
    deck_id: int
    grade: str
    technique: str
    session_minutes: int
    interval_days: int
    ease: float
    due_on: date
    reviewed_at: datetime


class CardResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    front: str
    back: str
    technique: str
    difficulty: Optional[str]
    due_on: date
    interval_step: int
    ease: float


class DeckDueResponse(BaseModel):
    """The cards of one deck due on or before a day."""

    deck_id: int
    topic: str
    on: date
    cards: List[CardResponse]


class DeckSummaryResponse(BaseModel):
    """One deck in a student's own list."""

    id: int
    topic: str
    level: Optional[str]
    created_at: date
    card_count: int
    due_count: int  # due today


class DueCardResponse(CardResponse):
    """A due card plus the deck it came from, for the all-decks view."""

    deck_id: int
    topic: str

    @classmethod
    def from_card(cls, card: Any) -> "DueCardResponse":
        """Build from a persisted card. The card fields come from CardResponse,
        so a field added there appears here without a second edit."""
        return cls(
            **CardResponse.model_validate(card).model_dump(),
            deck_id=card.deck_id,
            topic=card.deck.topic,
        )


class StudyDueResponse(BaseModel):
    """Everything due on or before a day, across every deck a student owns."""

    on: date
    cards: List[DueCardResponse]