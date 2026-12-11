import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event, get_ident
from unittest.mock import AsyncMock

import pytest

from tests.test_api import bearer, register


def test_full_auth_table_uses_bounded_overflow_and_preserves_existing_peers(monkeypatch):
    from fastapi import HTTPException
    monkeypatch.setenv("SECRET_KEY", "test-only-signing-key-" * 2)
    from backend.core import request_limits

    now = 1.0
    monkeypatch.setattr(request_limits, "monotonic", lambda: now)
    limiter = request_limits.AuthRateLimiter(
        request_limits.RequestLimits(auth_login_limit=2, auth_register_limit=1)
    )
    limiter.overflow_slots = 1
    for peer in range(limiter.max_buckets):
        limiter.check("login", f"test-peer-{peer}")

    limiter.check("login", "203.0.113.20")
    limiter.check("login", "203.0.113.21")
    with pytest.raises(HTTPException) as error:
        limiter.check("login", "203.0.113.22")
    assert error.value.status_code == 429 and error.value.headers["Retry-After"] == "60"
    assert len(limiter._buckets) == limiter.max_buckets
    assert len(limiter._overflow) == 1

    limiter.check("login", "test-peer-0")
    with pytest.raises(HTTPException):
        limiter.check("login", "test-peer-0")
    limiter.check("register", "203.0.113.22")
    now += 60
    limiter.check("login", "203.0.113.22")
    assert len(limiter._buckets) == 1


@pytest.mark.parametrize(("first", "second"), [
    ("2001:db8:a:b::1", "2001:db8:a:b:1234::2"),
    ("203.0.113.20", "::ffff:203.0.113.20"),
])
def test_equivalent_ip_sources_share_an_auth_limit(first, second, monkeypatch):
    from fastapi import HTTPException
    monkeypatch.setenv("SECRET_KEY", "test-only-signing-key-" * 2)
    from backend.core.request_limits import AuthRateLimiter, RequestLimits

    limiter = AuthRateLimiter(RequestLimits(auth_login_limit=1))
    limiter.check("login", first)
    with pytest.raises(HTTPException) as error:
        limiter.check("login", second)
    assert error.value.status_code == 429

STUDY_INPUT = {
    "exam_topic": "Algorithms",
    "syllabus": "Arrays",
    "hours_available": "1.5",
    "mood_input": "Tired",
}


def post_study(client, headers, *, key=None, **overrides):
    request_headers = {**headers, "Idempotency-Key": key} if key is not None else headers
    return client.post("/sessions/run", headers=request_headers, json={**STUDY_INPUT, **overrides})


def generated_result():
    from backend.schemas.session import AgentOutput
    from backend.services.pipeline_service import PipelineResult

    return PipelineResult(
        agents=[AgentOutput(agent_name="PlannerAgent", output="Review arrays.", tokens_used=3)],
        load_decision="light",
        suggested_time=None,
        total_tokens=3,
        duration_seconds=0.01,
    )


def test_auth_limits_expire_and_protect_password_work(request, monkeypatch):
    monkeypatch.setenv("AUTH_LOGIN_LIMIT", "2")
    monkeypatch.setenv("AUTH_REGISTER_LIMIT", "1")
    client = request.getfixturevalue("api_client")

    from backend.core import request_limits
    from backend.routers import auth

    now = 100.0
    monkeypatch.setattr(request_limits, "monotonic", lambda: now)
    thread_ids = []
    verify_password = auth.verify_password

    def track_verification(plain, hashed):
        thread_ids.append(get_ident())
        return verify_password(plain, hashed)

    monkeypatch.setattr(auth, "verify_password", track_verification)
    account = {"email": "rate@example.com", "password": "offline-test-password"}
    assert client.post("/auth/register", json=account).status_code == 201
    rejected = client.post("/auth/register", json={**account, "email": "second@example.com"})
    assert rejected.status_code == 429
    assert rejected.headers["Retry-After"] == "60"

    bad_login = {**account, "password": "wrong-password"}
    assert client.post("/auth/login", json=bad_login).status_code == 401
    assert client.post("/auth/login", json=bad_login).status_code == 401
    now += 15
    blocked = client.post("/auth/login", json=account, headers={"X-Forwarded-For": "192.0.2.2"})
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == "45"
    assert len(thread_ids) == 2
    assert client.portal.call(get_ident) not in thread_ids
    assert client.get("/").status_code == 200

    now += 45
    assert client.post("/auth/login", json=account).status_code == 200
    assert client.post("/auth/register", json={**account, "email": "second@example.com"}).status_code == 201


def test_generation_rejects_duplicates_and_excess_concurrency(api_client, monkeypatch):
    from backend.routers import sessions

    one = bearer(register(api_client, "first@example.com"))
    two = bearer(register(api_client, "second@example.com"))
    three = bearer(register(api_client, "third@example.com"))
    started = {topic: Event() for topic in ("Algorithms", "Systems")}
    release = asyncio.Event()

    async def blocked_pipeline(**data):
        started[data["exam_topic"]].set()
        await release.wait()
        return generated_result()

    monkeypatch.setattr(sessions, "run_pipeline", blocked_pipeline)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(post_study, api_client, one, key="first")
        try:
            assert started["Algorithms"].wait(5)
            assert post_study(api_client, one, exam_topic=" Algorithms ").status_code == 409
            assert post_study(api_client, one, key="first", exam_topic="Other").status_code == 409
            assert post_study(api_client, one, exam_topic="Other").status_code == 429

            second = pool.submit(post_study, api_client, two, exam_topic="Systems")
            assert started["Systems"].wait(5)
            assert post_study(api_client, three).status_code == 429
            assert api_client.get("/").status_code == 200
            assert api_client.get("/auth/me", headers=three).status_code == 200
        finally:
            api_client.portal.call(release.set)

        assert first.result(timeout=5).status_code == 201
        assert second.result(timeout=5).status_code == 201

    assert post_study(api_client, three).status_code == 201


def test_idempotency_is_owner_scoped_and_replays_only_live_sessions(api_client, monkeypatch):
    from backend.core import request_limits
    from backend.routers import sessions

    first_owner = bearer(register(api_client, "first@example.com"))
    other_owner = bearer(register(api_client, "other@example.com"))
    now = 100.0
    monkeypatch.setattr(request_limits, "monotonic", lambda: now)
    pipeline = AsyncMock(return_value=generated_result())
    monkeypatch.setattr(sessions, "run_pipeline", pipeline)

    assert post_study(api_client, first_owner, key="a" * 129).status_code == 422
    first = post_study(api_client, first_owner, key="shared")
    replay = post_study(api_client, first_owner, key="shared", hours_available=" 1.50 ")
    assert first.status_code == replay.status_code == 201
    assert first.json() == replay.json()
    assert post_study(api_client, first_owner, key="shared", exam_topic="Other").status_code == 409
    assert pipeline.await_count == 1

    other = post_study(api_client, other_owner, key="shared")
    assert other.status_code == 201
    assert first.json()["session_id"] != other.json()["session_id"]
    assert api_client.delete(f"/sessions/{first.json()['session_id']}", headers=first_owner).status_code == 204
    assert post_study(api_client, first_owner, key="shared").status_code == 409
    assert pipeline.await_count == 2

    now += 301
    expired = post_study(api_client, other_owner, key="shared")
    assert expired.status_code == 201
    assert expired.json()["session_id"] != other.json()["session_id"]
    assert pipeline.await_count == 3


def test_generation_timeout_cancels_work_and_releases_the_key(request, monkeypatch):
    monkeypatch.setenv("GENERATION_TIMEOUT_SECONDS", "0.05")
    client = request.getfixturevalue("api_client")

    from backend.routers import sessions

    owner = bearer(register(client, "timeout@example.com"))
    cancelled = Event()

    async def stall(**data):
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    monkeypatch.setattr(sessions, "run_pipeline", stall)
    response = post_study(client, owner, key="retryable")
    assert response.status_code == 504
    assert cancelled.is_set()
    assert client.get("/sessions/history", headers=owner).json()["total"] == 0

    pipeline = AsyncMock(return_value=generated_result())
    monkeypatch.setattr(sessions, "run_pipeline", pipeline)
    assert post_study(client, owner, key="retryable").status_code == 201
    pipeline.assert_awaited_once()


def test_pipeline_failure_releases_capacity_without_caching_failure(api_client, monkeypatch):
    from backend.routers import sessions

    owner = bearer(register(api_client, "failure@example.com"))
    pipeline = AsyncMock(side_effect=[RuntimeError("simulated provider failure"), generated_result()])
    monkeypatch.setattr(sessions, "run_pipeline", pipeline)

    with pytest.raises(RuntimeError, match="simulated provider failure"):
        post_study(api_client, owner, key="retryable")
    assert post_study(api_client, owner, key="retryable").status_code == 201
    assert api_client.get("/sessions/history", headers=owner).json()["total"] == 1
