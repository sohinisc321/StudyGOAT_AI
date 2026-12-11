"""
backend/schemas/session.py — Session Request & Response Schemas
================================================================

PURPOSE:
    Defines the shape of data for the pipeline and session history endpoints.

SCHEMAS:
    RunSessionRequest   → POST /sessions/run      (what user submits)
    AgentOutput         → nested inside responses  (one agent's output)
    RunSessionResponse  → response from /run       (full pipeline result)
    SessionSummary      → one item in history list (lightweight)
    SessionDetail       → full single session      (all agent outputs)
    HistoryResponse     → list of SessionSummary   (history page)
"""

import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Optional

from pydantic import BaseModel, StringConstraints, field_validator


# ─────────────────────────────────────────────────────────────────
# Inbound
# ─────────────────────────────────────────────────────────────────

class RunSessionRequest(BaseModel):
    """Validated input for a new study session."""

    exam_topic: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    syllabus: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    hours_available: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=16)]
    mood_input: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    yesterday_input: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None

    @field_validator("hours_available")
    @classmethod
    def validate_hours(cls, value: str) -> str:
        message = "Enter a decimal number of hours greater than 0 and at most 24."
        if not re.fullmatch(r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", value):
            raise ValueError(message)
        hours = Decimal(value)
        if not 0 < hours <= 24:
            raise ValueError(message)
        return format(hours.normalize(), "f")

    @field_validator("yesterday_input")
    @classmethod
    def normalize_optional_feedback(cls, value: str | None) -> str | None:
        return value or None


# ─────────────────────────────────────────────────────────────────
# Outbound
# ─────────────────────────────────────────────────────────────────

class AgentOutput(BaseModel):
    """
    Represents one agent's output within a session response.
    Used by the frontend to display each agent panel separately.
    """
    agent_name: str       # "MoodAgent", "PlannerAgent", etc.
    output: str           # Full text response
    tokens_used: int      # Total tokens for this agent's call


class RunSessionResponse(BaseModel):
    """
    Full response from POST /sessions/run.
    Contains all agent outputs + metadata.
    The frontend uses this to render the four agent panels.
    """
    session_id: int
    created_at: datetime
    load_decision: str              # "light" / "medium" / "heavy"
    suggested_time: Optional[str]   # e.g. "2:00 PM - 3:00 PM" (for calendar)
    total_tokens: int
    duration_seconds: float
    agents: list[AgentOutput]       # Ordered: Mood, Planner, Tutor, Progress


class SessionSummary(BaseModel):
    """
    Lightweight representation for the history list page.
    Doesn't include full agent outputs — just enough to show a card.
    """
    id: int
    created_at: datetime
    exam_topic: str
    load_decision: Optional[str]
    total_tokens: Optional[int]

    model_config = {"from_attributes": True}


class SessionDetail(BaseModel):
    """
    Full session with all agent outputs.
    Used when a user clicks a session in their history to view it.
    """
    id: int
    created_at: datetime
    exam_topic: str
    syllabus: str
    hours_available: str
    mood_input: str
    yesterday_input: Optional[str]
    load_decision: Optional[str]
    mood_output: Optional[str]
    plan_output: Optional[str]
    tutor_output: Optional[str]
    progress_output: Optional[str]
    suggested_time: Optional[str]
    total_tokens: Optional[int]
    duration_seconds: Optional[float]

    model_config = {"from_attributes": True}


class HistoryResponse(BaseModel):
    """Response for GET /sessions/history"""
    sessions: list[SessionSummary]
    total: int                    # Total count for pagination later
