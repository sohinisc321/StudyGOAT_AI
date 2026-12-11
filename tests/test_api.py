import pytest

PASSWORD = "offline-test-password"


def register(client, email):
    response = client.post("/auth/register", json={"email": email, "password": PASSWORD})
    assert response.status_code == 201
    return response.json()


def bearer(token_response):
    return {"Authorization": f"Bearer {token_response['access_token']}"}


def test_backend_starts_and_serves_health_and_openapi(api_client):
    health = api_client.get("/")
    openapi = api_client.get("/openapi.json")

    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert openapi.status_code == 200
    assert openapi.json()["info"]["version"] == "1.6.0"
    assert "/sessions/run" in openapi.json()["paths"]


def test_register_login_and_get_profile(api_client):
    email = "student@example.com"
    registered = register(api_client, email)
    login = api_client.post("/auth/login", json={"email": email, "password": PASSWORD})

    assert login.status_code == 200
    assert login.json()["user_id"] == registered["user_id"]
    assert login.json()["token_type"] == "bearer"

    profile = api_client.get("/auth/me", headers=bearer(login.json()))
    assert profile.status_code == 200
    assert profile.json()["email"] == email
    assert "password_hash" not in profile.json()


def test_duplicate_registration_and_wrong_password_are_rejected(api_client):
    email = "student@example.com"
    register(api_client, email)

    duplicate = api_client.post("/auth/register", json={"email": email, "password": PASSWORD})
    invalid_login = api_client.post("/auth/login", json={"email": email, "password": "wrong-password"})

    assert duplicate.status_code == 409
    assert invalid_login.status_code == 401


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", "/auth/me"), ("GET", "/sessions/history"), ("GET", "/sessions/1"), ("DELETE", "/sessions/1")],
)
def test_anonymous_requests_to_protected_routes_are_rejected(api_client, method, path):
    response = api_client.request(method, path)

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.fixture
def generated_session(api_client, monkeypatch):
    from google.adk.models.google_llm import Gemini
    from google.adk.models.llm_response import LlmResponse
    from google.genai import types

    stages = {
        "MoodAgent": "load: light\nmessage: Start with one topic.",
        "PlannerAgent": "25 min — Arrays — Review indexed access.",
        "TutorAgent": "Arrays store indexed values.\n1. What is an index?",
        "ProgressAgent": "Review arrays again tomorrow.",
    }
    handoffs = {
        "PlannerAgent": ["MoodAgent"],
        "ProgressAgent": ["PlannerAgent", "TutorAgent"],
    }
    calls = []

    async def generate(self, llm_request, stream=False):
        instruction = llm_request.config.system_instruction
        agent = next(name for name in stages if f"You are {name}" in instruction)
        calls.append(agent)
        for previous in handoffs.get(agent, []):
            assert stages[previous] in instruction
        if agent == "TutorAgent":
            assert [part.text for content in llm_request.contents for part in content.parts] == ['["Arrays"]']
        text = "Study: 1 | 25 | Review indexed access." if agent == "PlannerAgent" else stages[agent]
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=text)]))

    monkeypatch.setenv("GOOGLE_API_KEY", "offline-test-placeholder")
    monkeypatch.setattr(Gemini, "generate_content_async", generate)
    owner = bearer(register(api_client, "owner@example.com"))
    response = api_client.post(
        "/sessions/run",
        headers=owner,
        json={
            "exam_topic": "  Algorithms  ",
            "syllabus": " Arrays ",
            "hours_available": " 1.50 ",
            "mood_input": " Tired ",
            "yesterday_input": "  ",
        },
    )
    assert response.status_code == 201
    assert calls == list(stages)
    session = response.json()
    assert session["load_decision"] == "light"
    assert [(agent["agent_name"], agent["output"]) for agent in session["agents"]] == list(stages.items())
    return owner, f"/sessions/{session['session_id']}", session["session_id"], stages


def test_owner_can_reload_and_delete_generated_session(api_client, generated_session):
    owner, path, session_id, stages = generated_session

    history = api_client.get("/sessions/history", headers=owner)
    assert history.status_code == 200
    assert history.json()["total"] == 1
    assert [row["id"] for row in history.json()["sessions"]] == [session_id]

    detail = api_client.get(path, headers=owner)
    assert detail.status_code == 200
    assert detail.json()["exam_topic"] == "Algorithms"
    assert detail.json()["syllabus"] == "Arrays"
    assert detail.json()["hours_available"] == "1.5"
    assert detail.json()["mood_input"] == "Tired"
    assert detail.json()["yesterday_input"] is None
    assert detail.json()["tutor_output"] == stages["TutorAgent"]

    assert api_client.delete(path, headers=owner).status_code == 204
    assert api_client.get(path, headers=owner).status_code == 404
    assert api_client.get("/sessions/history", headers=owner).json()["sessions"] == []


def test_other_account_cannot_access_or_delete_session(api_client, generated_session):
    owner, path, session_id, _ = generated_session
    other = bearer(register(api_client, "other@example.com"))

    history = api_client.get("/sessions/history", headers=other)
    assert history.status_code == 200
    assert history.json() == {"sessions": [], "total": 0}
    for method in ("GET", "DELETE"):
        foreign = api_client.request(method, path, headers=other)
        missing = api_client.request(method, f"/sessions/{session_id + 1}", headers=other)
        assert foreign.status_code == missing.status_code == 404
        assert foreign.json() == missing.json() == {"detail": "Session not found."}
    assert api_client.get(path, headers=owner).status_code == 200


def test_invalid_study_inputs_are_rejected_before_generation(api_client, monkeypatch):
    from unittest.mock import AsyncMock

    from backend.routers import sessions

    run_pipeline = AsyncMock(side_effect=AssertionError("Invalid input reached generation."))
    monkeypatch.setattr(sessions, "run_pipeline", run_pipeline)
    owner = bearer(register(api_client, "validator@example.com"))
    valid = {"exam_topic": "Algorithms", "syllabus": "Arrays", "hours_available": "2", "mood_input": "Tired"}
    invalid = [
        ("exam_topic", "  "),
        ("exam_topic", "a" * 201),
        ("syllabus", "\n\t"),
        ("syllabus", "a" * 2001),
        ("mood_input", "\t"),
        ("mood_input", "private-mood-marker-" * 60),
        ("yesterday_input", "a" * 1001),
        *[("hours_available", value) for value in (" ", "0", "-1", "24.01", "NaN", "Infinity", "1e2", "2 hours", 2, None, "1" * 17)],
    ]

    for field, value in invalid:
        response = api_client.post("/sessions/run", headers=owner, json={**valid, field: value})
        assert response.status_code == 422, field
        assert response.json()["detail"][0]["loc"] == ["body", field]
        assert set(response.json()["detail"][0]) == {"loc", "msg", "type"}
        assert "private-mood-marker" not in response.text

    run_pipeline.assert_not_awaited()


def test_history_pages_are_bounded_stable_and_owner_scoped(api_client):
    from datetime import datetime, timezone

    from backend.core import database
    from backend.models.session import StudySession

    owner = register(api_client, "history@example.com")
    other = register(api_client, "other-history@example.com")
    headers = bearer(owner)

    async def seed_history():
        async with database.AsyncSessionLocal() as session:
            session.add_all([
                StudySession(
                    id=index,
                    user_id=owner["user_id"] if index <= 21 else other["user_id"],
                    created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                    exam_topic=f"Exam {index}",
                    syllabus="Arrays",
                    hours_available="about two hours",
                    mood_input="Private mood note",
                    tutor_output="Private tutor output",
                )
                for index in range(1, 23)
            ])
            await session.commit()

    api_client.portal.call(seed_history)

    first = api_client.get("/sessions/history", headers=headers)
    second = api_client.get("/sessions/history", headers=headers, params={"limit": 20, "offset": 20})
    assert first.status_code == second.status_code == 200
    assert first.json()["total"] == second.json()["total"] == 21
    assert [row["id"] for row in first.json()["sessions"]] == list(range(21, 1, -1))
    assert [row["id"] for row in second.json()["sessions"]] == [1]
    assert set(first.json()["sessions"][0]) == {"id", "created_at", "exam_topic", "load_decision", "total_tokens"}

    last = api_client.get("/sessions/history", headers=headers, params={"limit": 100, "offset": 10_000})
    assert last.status_code == 200
    assert last.json() == {"sessions": [], "total": 21}

    for params in ({"limit": 0}, {"limit": -1}, {"limit": 101}, {"offset": -1}, {"offset": 10_001}):
        assert api_client.get("/sessions/history", headers=headers, params=params).status_code == 422

    for method in ("GET", "DELETE"):
        assert api_client.request(method, "/sessions/9223372036854775808", headers=headers).status_code == 422

    # New input validation does not apply to stored sessions created before this change.
    stored = api_client.get("/sessions/1", headers=headers)
    assert stored.status_code == 200
    assert stored.json()["hours_available"] == "about two hours"
