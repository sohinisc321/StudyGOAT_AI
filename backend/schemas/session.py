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

from pydantic import BaseModel
from datetime import datetime
from typing import Optional


# ─────────────────────────────────────────────────────────────────
# Inbound
# ─────────────────────────────────────────────────────────────────

class RunSessionRequest(BaseModel):
    """
    Body for POST /sessions/run
    Matches the fields collected by main.py's interactive mode.
    """
    exam_topic: str
    syllabus: str
    hours_available: str
    mood_input: str
    yesterday_input: Optional[str] = "This is my first planning session."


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
