"""Compare the production sequence with a graph of the same stages offline."""

from contextlib import aclosing

import pytest
from google.adk.agents.run_config import RunConfig
from google.adk.models.google_llm import Gemini
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import InMemoryRunner
from google.adk.telemetry.context import ContentCapturingMode, TelemetryConfig
from google.adk.workflow import START, Workflow
from google.genai import types
from google.genai.errors import ClientError

from config import MODEL_NAME
from pipeline.studygoat_pipeline import studygoat_pipeline
from runner.run import PipelineExecutionError, STAGE_KEYS, get_stage_output
from utils.study_plan import plan_state

PRIVATE_NOTE = "synthetic private note"
SYLLABUS = "Graph traversal, Breadth-first search"
STUDENT_MESSAGE = f"Study graph traversal for 45 minutes. Feedback: {PRIVATE_NOTE}"
OUTPUTS = {
    "MoodAgent": "load: light\nSynthetic pacing advice",
    "PlannerAgent": "25 min — Breadth-first search — Trace the queue.",
    "TutorAgent": "Synthetic explanation of breadth-first search",
    "ProgressAgent": "Synthetic follow-up plan",
}


@pytest.fixture(params=["sequential", "workflow"])
def orchestration(request):
    return request.param


@pytest.fixture
def gemini_stub(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "offline-stub")
    monkeypatch.setenv("GOOGLE_GENAI_USE_ENTERPRISE", "false")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_GENAI_USE_VERTEXAI", raising=False)
    monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)
    monkeypatch.setenv("OTEL_SDK_DISABLED", "true")
    requests = []

    def install(*, fail_at=None):
        async def generate(self, llm_request, stream=False):
            instruction = llm_request.config.system_instruction
            stage = next(name for name in OUTPUTS if f"You are {name}" in instruction)
            requests.append((stage, llm_request))
            if stage == fail_at:
                raise ClientError(429, {"message": "synthetic quota error"})
            text = "Study: 2 | 25 | Trace the queue." if stage == "PlannerAgent" else OUTPUTS[stage]
            yield LlmResponse(
                content=types.ModelContent(parts=[types.Part(text=text)]),
                finish_reason=types.FinishReason.STOP,
                usage_metadata=types.GenerateContentResponseUsageMetadata(
                    prompt_token_count=8, candidates_token_count=4, total_token_count=12
                ),
            )

        monkeypatch.setattr(Gemini, "generate_content_async", generate)
        return requests

    return install


def make_runner(orchestration):
    if orchestration == "sequential":
        return InMemoryRunner(agent=studygoat_pipeline)
    stages = [stage.clone() for stage in studygoat_pipeline.sub_agents]
    workflow = Workflow(name=studygoat_pipeline.name, edges=[(START, *stages)])
    return InMemoryRunner(node=workflow)


async def collect(orchestration, events):
    async with make_runner(orchestration) as runner:
        session = await runner.session_service.create_session(
            app_name=runner.app_name,
            user_id="offline-probe",
            state=plan_state(SYLLABUS, "0.75"),
        )
        run_config = RunConfig(
            telemetry=TelemetryConfig(capture_message_content=ContentCapturingMode.NO_CONTENT)
        )
        async with aclosing(runner.run_async(
            user_id=session.user_id,
            session_id=session.id,
            new_message=types.UserContent(parts=[types.Part(text=STUDENT_MESSAGE)]),
            run_config=run_config,
        )) as stream:
            async for event in stream:
                events.append(event)
        session = await runner.session_service.get_session(
            app_name=runner.app_name, user_id=session.user_id, session_id=session.id
        )
        return session.state


def request_text(request):
    return [part.text for content in request.contents for part in content.parts or ()]


@pytest.mark.asyncio
async def test_studygoat_orchestration_contract(orchestration, gemini_stub):
    requests = gemini_stub()
    events = []
    state = await collect(orchestration, events)

    assert [stage for stage, _ in requests] == list(OUTPUTS)
    assert all(request.model == MODEL_NAME for _, request in requests)
    requests_by_stage = dict(requests)
    assert request_text(requests_by_stage["MoodAgent"]) == [STUDENT_MESSAGE]

    planner = requests_by_stage["PlannerAgent"]
    progress = requests_by_stage["ProgressAgent"]
    assert OUTPUTS["MoodAgent"] in planner.config.system_instruction
    assert OUTPUTS["PlannerAgent"] in progress.config.system_instruction
    assert OUTPUTS["TutorAgent"] in progress.config.system_instruction
    if orchestration == "workflow":
        assert request_text(planner) == [OUTPUTS["MoodAgent"]]
        assert request_text(progress) == [OUTPUTS["TutorAgent"]]
    else:
        assert STUDENT_MESSAGE in request_text(planner)
        assert STUDENT_MESSAGE in request_text(progress)

    tutor = requests_by_stage["TutorAgent"]
    assert request_text(tutor) == ['["Breadth-first search"]']
    assert PRIVATE_NOTE not in tutor.config.system_instruction
    assert all(not request.config.tools for _, request in requests)

    outputs = []
    for event in events:
        output = get_stage_output(event)
        if output is not None:
            outputs.append((event.author, output))
            assert event.usage_metadata.total_token_count == 12
    assert outputs == list(OUTPUTS.items())
    assert {key: state[key] for key in STAGE_KEYS.values()} == {
        STAGE_KEYS[stage]: output for stage, output in OUTPUTS.items()
    }


@pytest.mark.asyncio
async def test_studygoat_provider_failure(orchestration, gemini_stub):
    requests = gemini_stub(fail_at="PlannerAgent")
    events = []
    with pytest.raises(ClientError) as error:
        await collect(orchestration, events)

    assert error.value.code == 429
    assert [stage for stage, _ in requests] == ["MoodAgent", "PlannerAgent"]
    assert get_stage_output(events[0]) == OUTPUTS["MoodAgent"]
    failure_events = events[1:]
    if orchestration == "workflow":
        assert [(event.author, event.error_code) for event in failure_events] == [
            (studygoat_pipeline.name, "ClientError"),
        ]
        with pytest.raises(PipelineExecutionError, match="unsuccessful stage"):
            get_stage_output(failure_events[0])
    else:
        assert failure_events == []
