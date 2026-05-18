"""
backend/models/session.py — StudySession Database Model
=========================================================

PURPOSE:
    Stores one complete pipeline run — everything the user entered
    and everything all four agents produced.

    This is the core table. Every time a user runs the pipeline,
    one row is inserted here.

COLUMNS:
    id                  Primary key
    user_id             Foreign key → users.id (who ran this session)
    created_at          When the session ran
    exam_topic          What exam they're studying for
    syllabus            Topics they entered
    hours_available     How many hours they said they had
    mood_input          Raw mood description the user typed
    yesterday_input     What they said about yesterday

    ── Agent Outputs (stored as text) ──────────────────────────────
    load_decision       "light" / "medium" / "heavy" parsed from mood output
    mood_output         Full MoodAgent response
    plan_output         Full PlannerAgent response
    tutor_output        Full TutorAgent response
    progress_output     Full ProgressAgent response
    suggested_time      Parsed suggested time for tomorrow (for calendar)

    ── Observability ────────────────────────────────────────────────
    total_tokens        Sum of all tokens used across all 4 agents
    duration_seconds    How long the pipeline took to run

WHY STORE FULL AGENT OUTPUTS?
    Storing the full text lets the frontend display the complete session
    history without re-running the pipeline. It also lets you later
    analyze what agents are saying across many users.
"""

from datetime import datetime, timezone
from sqlalchemy import String, Integer, Float, DateTime, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from backend.core.database import Base


class StudySession(Base):
    __tablename__ = "study_sessions"

    # ── Primary Key ───────────────────────────────────────────────
    id: Mapped[int] = mapped_column(primary_key=True, index=True)

    # ── Foreign Key → User ────────────────────────────────────────
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,         # Fast lookup of "all sessions for user X"
    )

    # ── Timestamp ─────────────────────────────────────────────────
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )

    # ── User Inputs ───────────────────────────────────────────────
    exam_topic: Mapped[str] = mapped_column(Text, nullable=False)
    syllabus: Mapped[str] = mapped_column(Text, nullable=False)
    hours_available: Mapped[str] = mapped_column(String(50), nullable=False)
    mood_input: Mapped[str] = mapped_column(Text, nullable=False)
    yesterday_input: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Agent Outputs ─────────────────────────────────────────────
    # Text columns — no length limit, stores full agent responses
    load_decision: Mapped[str | None] = mapped_column(String(10), nullable=True)
    mood_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    plan_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    tutor_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    progress_output: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Parsed from ProgressAgent output — used for Google Calendar (Phase 3)
    suggested_time: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # ── Observability ─────────────────────────────────────────────
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)

    # ── Relationships ─────────────────────────────────────────────
    user: Mapped["User"] = relationship("User", back_populates="sessions")  # noqa: F821

    def __repr__(self) -> str:
        return (
            f"<StudySession id={self.id} "
            f"user_id={self.user_id} "
            f"exam='{self.exam_topic[:30]}' "
            f"load={self.load_decision}>"
        )
