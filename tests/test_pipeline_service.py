import logging
from threading import Event as ThreadEvent

import pytest
from google.adk.events import Event, EventActions
from google.adk.models.google_llm import Gemini
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from google.genai.errors import ClientError, ServerError

from tests.test_api import bearer, register

STUDY_INPUT = {
    "exam_topic": "Algorithms",
    "syllabus": "Arrays",
    "hours_available": "1.5",
    "mood_input": "Tired",
}
OUTPUTS = {
    "MoodAgent": ("mood_summary", "load: light\nmessage: Start with one topic."),
    "PlannerAgent": ("study_plan", "Review arrays for 25 minutes."),
    "TutorAgent": ("tutoring_block", "Arrays store indexed values.\n1. What is an index?"),
    "ProgressAgent": ("tomorrow_plan", "Review arrays again.\nsuggested_time: 2:00 PM - 3:00 PM"),
}


def stage_event(agent, **overrides):
    key, output = OUTPUTS[agent]
    fields = {
        "author": agent,
        "content": types.Content(role="model", parts=[types.Part(text="Noncanonical event text.")]),
        "actions": EventActions(state_delta={key: output}),
        "usage_metadata": types.GenerateContentResponseUsageMetadata(total_token_count=2),
    }
    return Event(**(fields | overrides))


def stub_stream(monkeypatch, events):
    from backend.services import pipeline_service

    closed = ThreadEvent()

    async def stream(*args, **kwargs):
        try:
            for event in events:
                yield event
        finally:
            closed.set()

    monkeypatch.setattr(pipeline_service, "stream_studygoat", stream)
    return closed


def test_completion_uses_stage_state_and_counts_model_turns(api_client, monkeypatch):
    tool_call = stage_event(
        "TutorAgent",
        content=types.Content(role="model", parts=[types.Part.from_function_call(name="search", args={})]),
        actions=EventActions(skip_summarization=True, state_delta={"tutoring_block": "Tool call text."}),
        usage_metadata=types.GenerateContentResponseUsageMetadata(total_token_count=7),
    )
    tool_result = stage_event(
        "TutorAgent",
        content=types.Content(
            role="user", parts=[types.Part.from_function_response(name="search", response={"result": "Tool result."})]
        ),
        usage_metadata=types.GenerateContentResponseUsageMetadata(total_token_count=99),
    )
    tutor = stage_event("TutorAgent", id="tutor-final")
    partial = stage_event("TutorAgent", partial=True, actions=EventActions(state_delta={"tutoring_block": "Partial."}))
    bookkeeping = stage_event("ProgressAgent", content=None, usage_metadata=None)
    closed = stub_stream(monkeypatch, [
        stage_event("MoodAgent"), stage_event("PlannerAgent"), tool_call, tool_result, tutor, tutor, partial,
        bookkeeping, stage_event("ProgressAgent"),
    ])
    headers = bearer(register(api_client, "canonical@example.com"))

    response = api_client.post("/sessions/run", headers=headers, json=STUDY_INPUT)

    assert response.status_code == 201
    assert closed.is_set()
    result = response.json()
    assert result["load_decision"] == "light"
    assert result["suggested_time"] == "2:00 PM - 3:00 PM"
    assert [(a["agent_name"], a["output"]) for a in result["agents"]] == [
        (name, output) for name, (_, output) in OUTPUTS.items()
    ]
    assert [stage["tokens_used"] for stage in result["agents"]] == [2, 2, 9, 2]
    assert result["total_tokens"] == 15


@pytest.mark.parametrize("case", ["missing", "blank", "wrong-type", "bad-load", "event-error", "truncated", "out-of-order"])
def test_incomplete_runs_return_safe_error_and_do_not_save(api_client, monkeypatch, case):
    events = [stage_event(name) for name in OUTPUTS]
    if case == "missing":
        events.pop()
    elif case == "blank":
        events[1].actions.state_delta["study_plan"] = "  "
    elif case == "wrong-type":
        events[1].actions.state_delta["study_plan"] = {"output": "not text"}
    elif case == "bad-load":
        events[0].actions.state_delta["mood_summary"] = "Try a light plan."
    elif case == "event-error":
        events[1].error_code = "MODEL_ERROR"
        events[1].error_message = "private error details"
    elif case == "truncated":
        events[1].finish_reason = types.FinishReason.MAX_TOKENS
    else:
        events[0], events[1] = events[1], events[0]

    closed = stub_stream(monkeypatch, events)
    headers = bearer(register(api_client, "incomplete@example.com"))
    response = api_client.post("/sessions/run", headers=headers, json=STUDY_INPUT)

    assert response.status_code == 502
    assert response.json() == {"detail": "Study generation did not return a complete plan. Try again."}
    assert closed.is_set()
    assert api_client.get("/sessions/history", headers=headers).json() == {"sessions": [], "total": 0}


def test_optional_schedule_metadata_requires_an_explicit_valid_range(api_client):
    from backend.services.pipeline_service import _parse_suggested_time

    assert _parse_suggested_time("suggested_time: 2:00PM to 3:00PM") == "2:00 PM - 3:00 PM"
    for text in (
        "Reviewed from 2:00 PM to 3:00 PM",
        "suggested_time: 13:00 PM - 3:00 PM",
        "suggested_time: 9:30 PM - 8:00 PM",
        "suggested_time: 2:00 PM - 2:99 PM",
    ):
        assert _parse_suggested_time(text) is None


def test_keyless_api_keeps_health_and_history_available(api_client):
    headers = bearer(register(api_client, "keyless@example.com"))

    assert api_client.get("/").status_code == 200
    assert api_client.get("/auth/me", headers=headers).status_code == 200
    assert api_client.get("/sessions/history", headers=headers).status_code == 200
    response = api_client.post("/sessions/run", headers=headers, json=STUDY_INPUT)
    assert response.status_code == 503
    assert "API_KEY" not in response.text


@pytest.mark.parametrize(("failure", "status"), [
    (401, 503), (403, 503), (404, 503), (429, 503), (500, 503), (503, 503),
    (400, 502), ("timeout", 504), ("transport", 502),
])
def test_sdk_failures_do_not_save_or_expose_details(api_client, monkeypatch, caplog, failure, status):
    calls = []

    async def denied(self, llm_request, stream=False):
        instruction = llm_request.config.system_instruction
        stage = next(name for name in OUTPUTS if f"You are {name}" in instruction)
        calls.append(stage)
        if stage == "PlannerAgent":
            if failure == "timeout":
                raise TimeoutError("private-provider-error")
            if failure == "transport":
                raise ConnectionError("private-provider-error")
            error = ServerError if failure >= 500 else ClientError
            raise error(failure, {"message": "private-provider-error"})
        yield LlmResponse(content=types.ModelContent(parts=[types.Part(text=OUTPUTS[stage][1])]))

    caplog.set_level(logging.DEBUG)
    monkeypatch.setenv("GOOGLE_API_KEY", "offline-test-placeholder")
    monkeypatch.setattr(Gemini, "generate_content_async", denied)
    headers = bearer(register(api_client, "unavailable@example.com"))

    response = api_client.post("/sessions/run", headers=headers, json=STUDY_INPUT)

    assert response.status_code == status
    assert calls == ["MoodAgent", "PlannerAgent"]
    assert "private-provider-error" not in response.text
    assert "private-provider-error" not in caplog.text
    if isinstance(failure, int):
        assert f"Gemini rejected a generation request (status {failure})." in caplog.text
    assert api_client.get("/sessions/history", headers=headers).json()["total"] == 0


@pytest.mark.parametrize("mood", ["tired", "a", "private-mood-marker with details"])
def test_tutor_receives_only_a_scheduled_topic_and_api_logs_are_private(api_client, monkeypatch, caplog, capsys, mood):
    feedback = "private-reflection-marker"
    topic = "Review a tired-brain mnemonic for arrays."
    syllabus = f"Graphs, {topic}"
    paraphrase = "family stress"
    tutor_calls = []
    sdk_logger = logging.getLogger("google_adk.google.adk.models.google_llm")

    async def generate(self, llm_request, stream=False):
        instruction = llm_request.config.system_instruction
        agent = next(name for name in OUTPUTS if f"You are {name}" in instruction)
        contents = "\n".join(part.text for content in llm_request.contents for part in content.parts if part.text)
        sdk_logger.debug("SDK request payload %s", contents)
        if agent == "MoodAgent":
            assert mood in contents and feedback in contents
        if agent == "TutorAgent":
            tutor_calls.append(contents)
            assert len(llm_request.contents) == 1
            assert contents == f'["{topic}"]'
            assert not llm_request.config.tools
            provider_request = llm_request.model_dump_json().lower()
            assert "private-mood-marker" not in provider_request
            assert feedback not in provider_request
            assert paraphrase not in provider_request
            assert "synthetic-private-exam-label" not in provider_request
        text = OUTPUTS[agent][1]
        if agent == "PlannerAgent":
            text = f"Study: 2 | 25 | Synthetic planner goal: {mood.upper()} {feedback} {paraphrase}"
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=text)]))

    caplog.set_level(logging.DEBUG)
    monkeypatch.setenv("GOOGLE_API_KEY", "offline-test-placeholder")
    monkeypatch.setattr(Gemini, "generate_content_async", generate)
    headers = bearer(register(api_client, "private@example.com"))

    response = api_client.post(
        "/sessions/run", headers=headers, json=STUDY_INPUT | {
            "syllabus": syllabus, "exam_topic": "synthetic-private-exam-label",
            "mood_input": mood, "yesterday_input": feedback,
        },
    )

    assert response.status_code == 201
    assert len(tutor_calls) == 1
    assert "Study generation completed" in caplog.text
    output = capsys.readouterr()
    captured = caplog.text + output.out + output.err
    assert "private-mood-marker" not in captured.lower()
    assert feedback not in captured.lower()


@pytest.mark.parametrize(("line", "expected"), [
    ("load: light", "light"), ("**load:** light", "light"), ("load: **heavy**", "heavy"),
    ("load: light.", "light"), ("**load: medium**", "medium"),
    ("__load__: `HEAVY`.", "heavy"), ("load: urgent", None), ("load: light or heavy", None),
    ("load: **light", None), ("load: light\n**load:** medium", None),
    ("load: light\n**load:** urgent", None), ("load: light\n- load: medium", None),
    ("Yesterday the load was light.", None),
])
def test_load_format_requires_one_explicit_supported_value(line, expected, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "test-only-signing-key-" * 2)
    from backend.services.pipeline_service import _parse_load
    from runner.run import PipelineExecutionError

    if expected is None:
        with pytest.raises(PipelineExecutionError):
            _parse_load(line)
    else:
        assert _parse_load(line) == expected
