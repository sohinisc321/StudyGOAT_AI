"""
backend/models/user.py — User Database Model
=============================================

PURPOSE:
    Defines the `users` table. Each row is one registered student.

COLUMNS:
    id             Auto-incrementing primary key
    email          Unique login identifier
    password_hash  bcrypt hash — plain password is NEVER stored
    full_name      Optional display name shown in the UI
    created_at     When they registered (set automatically)
    is_active      Soft disable — False means account is suspended
                   without deleting their data

RELATIONSHIPS:
    One User → Many StudySessions (one_to_many)
    Accessing user.sessions gives all their past study sessions.
    cascade="all, delete-orphan" means deleting a user also deletes
    all their sessions and progress entries automatically.
"""

from datetime import datetime, timezone
from sqlalchemy import String, Boolean, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from backend.core.database import Base


class User(Base):
    __tablename__ = "users"

    # ── Primary Key ───────────────────────────────────────────────
    id: Mapped[int] = mapped_column(primary_key=True, index=True)

    # ── Auth Fields ───────────────────────────────────────────────
    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,        # No two users can share an email
        index=True,         # Fast lookup during login
        nullable=False,
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    # ── Profile ───────────────────────────────────────────────────
    full_name: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # ── Metadata ──────────────────────────────────────────────────
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # ── Relationships ─────────────────────────────────────────────
    # Gives access to user.sessions — list of all StudySession objects
    sessions: Mapped[list["StudySession"]] = relationship(  # noqa: F821
        "StudySession",
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="StudySession.created_at.desc()",
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email}>"
