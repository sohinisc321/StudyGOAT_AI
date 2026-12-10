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
        "PlannerAgent": "Review arrays for 25 minutes.",
        "TutorAgent": "Arrays store indexed values.\n1. What is an index?",
        "ProgressAgent": "Review arrays again tomorrow.",
    }
    handoffs = {
        "PlannerAgent": ["MoodAgent"],
        "TutorAgent": ["PlannerAgent"],
        "ProgressAgent": ["PlannerAgent", "TutorAgent"],
    }
    calls = []

    async def generate(self, llm_request, stream=False):
        instruction = llm_request.config.system_instruction
        agent = next(name for name in stages if f"You are {name}" in instruction)
        calls.append(agent)
        for previous in handoffs.get(agent, []):
            assert stages[previous] in instruction
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=stages[agent])]))

    monkeypatch.setattr(Gemini, "generate_content_async", generate)
    owner = bearer(register(api_client, "owner@example.com"))
    response = api_client.post(
        "/sessions/run",
        headers=owner,
        json={"exam_topic": "Algorithms", "syllabus": "Arrays", "hours_available": "1", "mood_input": "Tired"},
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
    assert detail.json()["tutor_output"] == stages["TutorAgent"]

    assert api_client.delete(path, headers=owner).status_code == 204
    assert api_client.get(path, headers=owner).status_code == 404
    assert api_client.get("/sessions/history", headers=owner).json()["sessions"] == []


def test_other_account_cannot_access_or_delete_session(api_client, generated_session):
    owner, path, _, _ = generated_session
    other = bearer(register(api_client, "other@example.com"))

    history = api_client.get("/sessions/history", headers=other)
    assert history.status_code == 200
    assert history.json() == {"sessions": [], "total": 0}
    # Accept either denial status so a later change can hide whether an ID exists.
    assert api_client.get(path, headers=other).status_code in {403, 404}
    assert api_client.delete(path, headers=other).status_code in {403, 404}
    assert api_client.get(path, headers=owner).status_code == 200
