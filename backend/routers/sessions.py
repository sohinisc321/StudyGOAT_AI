"""
backend/routers/sessions.py — Study Session Endpoints
======================================================

ENDPOINTS:
    POST /sessions/run           Run the pipeline, save session to DB
    GET  /sessions/history       Get all past sessions (summary list)
    GET  /sessions/{session_id}  Get one full session with all outputs
    DELETE /sessions/{session_id} Delete a session

All endpoints are protected — require a valid JWT.
Users can only access their own sessions.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from datetime import datetime, timezone

from backend.core.database import get_db
from backend.core.dependencies import get_current_user
from backend.models.user import User
from backend.models.session import StudySession
from backend.schemas.session import (
    RunSessionRequest,
    RunSessionResponse,
    SessionSummary,
    SessionDetail,
    HistoryResponse,
    AgentOutput,
)
from backend.services.pipeline_service import run_pipeline

router = APIRouter(prefix="/sessions", tags=["Study Sessions"])


@router.post(
    "/run",
    response_model=RunSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Run the StudyGOAT pipeline and save results",
)
async def run_session(
    body: RunSessionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RunSessionResponse:
    """
    The main endpoint — runs the full 4-agent pipeline.

    Flow:
    1. Validate request (Pydantic handles this automatically)
    2. Run the ADK pipeline via pipeline_service
    3. Save all results to the database
    4. Return structured response for the frontend

    This is an async endpoint that awaits the pipeline, so the
    server can handle other requests while the pipeline runs.
    """
    # ── Run the pipeline ──────────────────────────────────────────
    result = await run_pipeline(
        exam_topic=body.exam_topic,
        syllabus=body.syllabus,
        hours_available=body.hours_available,
        mood_input=body.mood_input,
        yesterday_input=body.yesterday_input or "This is my first planning session.",
    )

    # ── Save to database ──────────────────────────────────────────
    session = StudySession(
        user_id=current_user.id,
        exam_topic=body.exam_topic,
        syllabus=body.syllabus,
        hours_available=body.hours_available,
        mood_input=body.mood_input,
        yesterday_input=body.yesterday_input,
        load_decision=result.load_decision,
        mood_output=result.get_output("MoodAgent"),
        plan_output=result.get_output("PlannerAgent"),
        tutor_output=result.get_output("TutorAgent"),
        progress_output=result.get_output("ProgressAgent"),
        suggested_time=result.suggested_time,
        total_tokens=result.total_tokens,
        duration_seconds=result.duration_seconds,
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)

    # ── Build and return the response ─────────────────────────────
    return RunSessionResponse(
        session_id=session.id,
        created_at=session.created_at,
        load_decision=result.load_decision,
        suggested_time=result.suggested_time,
        total_tokens=result.total_tokens,
        duration_seconds=result.duration_seconds,
        agents=result.agents,
    )


@router.get(
    "/history",
    response_model=HistoryResponse,
    summary="Get all past study sessions for the current user",
)
async def get_history(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    limit: int = 20,
    offset: int = 0,
) -> HistoryResponse:
    """
    Returns a paginated list of the user's past sessions.
    Only returns summary fields — not full agent outputs.
    Used for the history page.

    Query params:
        limit:  How many sessions per page (default 20)
        offset: How many to skip (for pagination)
    """
    # Count total sessions for this user
    count_result = await db.execute(
        select(func.count(StudySession.id)).where(
            StudySession.user_id == current_user.id
        )
    )
    total = count_result.scalar_one()

    # Fetch paginated sessions, newest first
    result = await db.execute(
        select(StudySession)
        .where(StudySession.user_id == current_user.id)
        .order_by(StudySession.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    sessions = result.scalars().all()

    return HistoryResponse(
        sessions=[SessionSummary.model_validate(s) for s in sessions],
        total=total,
    )


@router.get(
    "/{session_id}",
    response_model=SessionDetail,
    summary="Get full details of a single study session",
)
async def get_session(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SessionDetail:
    """
    Returns the complete details of one session including all agent outputs.
    Used when the user clicks a session in their history to review it.

    Returns 404 if session doesn't exist.
    Returns 403 if the session belongs to a different user.
    """
    result = await db.execute(
        select(StudySession).where(StudySession.id == session_id)
    )
    session = result.scalar_one_or_none()

    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found.",
        )

    # Prevent users from accessing other users' sessions
    if session.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You don't have permission to view this session.",
        )

    return SessionDetail.model_validate(session)


@router.delete(
    "/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a study session",
)
async def delete_session(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Permanently deletes a session.
    Returns 204 No Content on success (standard for DELETE).
    """
    result = await db.execute(
        select(StudySession).where(StudySession.id == session_id)
    )
    session = result.scalar_one_or_none()

    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")

    if session.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Permission denied.")

    await db.delete(session)
    await db.commit()
