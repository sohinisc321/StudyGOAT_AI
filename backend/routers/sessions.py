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

from asyncio import timeout
from hashlib import sha256
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, Request, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.database import get_db
from backend.core.dependencies import get_current_user
from backend.core.request_limits import GenerationLease
from backend.core.validation import RedactedValidationRoute
from backend.models.user import User
from backend.models.session import StudySession
from backend.schemas.session import (
    RunSessionRequest,
    RunSessionResponse,
    SessionSummary,
    SessionDetail,
    HistoryResponse,
)
from backend.services.pipeline_service import run_pipeline
from runner.run import PipelineExecutionError, ProviderUnavailable

router = APIRouter(prefix="/sessions", tags=["Study Sessions"], route_class=RedactedValidationRoute)
SessionId = Annotated[int, Path(ge=1, le=2**63 - 1)]  # SQLite's signed INTEGER limit.
IdempotencyKey = Annotated[str | None, Header(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9._-]+$")]


@router.post(
    "/run",
    response_model=RunSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Run the StudyGOAT pipeline and save results",
)
async def run_session(
    body: RunSessionRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    idempotency_key: IdempotencyKey = None,
) -> RunSessionResponse:
    """Generate and save a study session, or replay a recent keyed success."""
    user_id = current_user.id
    gate = request.app.state.generation_gate
    fingerprint = sha256(body.model_dump_json().encode("utf-8")).hexdigest()
    lease = GenerationLease(user_id, fingerprint, idempotency_key)
    reserved = gate.reserve(lease)
    if isinstance(reserved, RunSessionResponse):
        exists = await db.scalar(
            select(StudySession.id).where(
                StudySession.id == reserved.session_id,
                StudySession.user_id == user_id,
            )
        )
        if exists is None:
            raise HTTPException(status_code=409, detail="The previous session was deleted. Use a new idempotency key.")
        return reserved

    try:
        # Release the authentication read transaction before waiting for the provider.
        await db.rollback()
        response = await _generate_session(body, user_id, db, gate.timeout_seconds)
        gate.complete(lease, response)
        return response
    finally:
        gate.release(lease)


async def _generate_session(
    body: RunSessionRequest, user_id: int, db: AsyncSession, timeout_seconds: float,
) -> RunSessionResponse:
    try:
        async with timeout(timeout_seconds):
            result = await run_pipeline(
                exam_topic=body.exam_topic,
                syllabus=body.syllabus,
                hours_available=body.hours_available,
                mood_input=body.mood_input,
                yesterday_input=body.yesterday_input or "No previous study feedback was provided.",
            )
    except TimeoutError:
        raise HTTPException(status_code=504, detail="Study generation timed out. Try again.") from None
    except ProviderUnavailable:
        raise HTTPException(status_code=503, detail="Study generation is currently unavailable.") from None
    except PipelineExecutionError:
        raise HTTPException(status_code=502, detail="Study generation did not return a complete plan. Try again.") from None

    session = StudySession(
        user_id=user_id,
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
    await db.flush()
    await db.refresh(session)

    # ── Build and return the response ─────────────────────────────
    response = RunSessionResponse(
        session_id=session.id,
        created_at=session.created_at,
        load_decision=result.load_decision,
        suggested_time=result.suggested_time,
        total_tokens=result.total_tokens,
        duration_seconds=result.duration_seconds,
        agents=result.agents,
    )
    await db.commit()
    return response


@router.get(
    "/history",
    response_model=HistoryResponse,
    summary="Get all past study sessions for the current user",
)
async def get_history(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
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
        select(
            StudySession.id,
            StudySession.created_at,
            StudySession.exam_topic,
            StudySession.load_decision,
            StudySession.total_tokens,
        )
        .where(StudySession.user_id == current_user.id)
        .order_by(StudySession.created_at.desc(), StudySession.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return HistoryResponse(
        sessions=[SessionSummary.model_validate(row) for row in result.mappings()],
        total=total,
    )


@router.get(
    "/{session_id}",
    response_model=SessionDetail,
    summary="Get full details of a single study session",
)
async def get_session(
    session_id: SessionId,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SessionDetail:
    """
    Returns the complete details of one session including all agent outputs.
    Used when the user clicks a session in their history to review it.

    Returns 404 if this ID does not identify a session owned by the current user.
    """
    session = await db.scalar(
        select(StudySession).where(
            StudySession.id == session_id,
            StudySession.user_id == current_user.id,
        )
    )

    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found.",
        )

    return SessionDetail.model_validate(session)


@router.delete(
    "/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a study session",
)
async def delete_session(
    session_id: SessionId,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Permanently deletes a session.
    Returns 204 No Content on success (standard for DELETE).
    """
    deleted_id = await db.scalar(
        delete(StudySession)
        .where(StudySession.id == session_id, StudySession.user_id == current_user.id)
        .returning(StudySession.id)
    )
    if deleted_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
    await db.commit()
