import json

import pytest
from google.adk.models.google_llm import Gemini
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from config import SESSION_KEY_TOPIC_CATALOG
from tests.test_api import bearer, register
from tests.test_pipeline_service import OUTPUTS, STUDY_INPUT
from utils.study_plan import plan_state


@pytest.fixture
def stub_generation(monkeypatch):
    def install(plan, *, load="light", tutor_text=None):
        calls = {}
        responses = {
            **{stage: output for stage, (_, output) in OUTPUTS.items()},
            "MoodAgent": f"load: {load}",
            "PlannerAgent": plan,
        }
        if tutor_text is not None:
            responses["TutorAgent"] = tutor_text

        async def generate(self, llm_request, stream=False):
            instruction = llm_request.config.system_instruction
            stage = next(name for name in responses if f"You are {name}" in instruction)
            calls[stage] = llm_request
            output = responses[stage]
            parts = [types.Part(text=output)] if isinstance(output, str) else output
            yield LlmResponse(content=types.ModelContent(parts=parts))

        monkeypatch.setenv("GOOGLE_API_KEY", "offline-test-placeholder")
        monkeypatch.setattr(Gemini, "generate_content_async", generate)
        return calls

    return install


@pytest.mark.parametrize(("load", "selected"), [("light", [27]), ("medium", [28, 3, 12])])
def test_planner_schedule_limits_tutor_to_the_selected_topics(api_client, stub_generation, load, selected):
    syllabus = ", ".join(f"Academic topic {index:02}" for index in range(1, 31))
    labels = [f"Academic topic {index:02}" for index in selected]
    tutoring = "Review these scheduled topics: " + ", ".join(labels)
    plan = "\n".join([*(f"Study: {index} | 20 | Practice the key concept." for index in selected), "Break: 5"])
    calls = stub_generation(plan, load=load, tutor_text=tutoring)
    headers = bearer(register(api_client, "aligned@example.com"))

    response = api_client.post("/sessions/run", headers=headers, json=STUDY_INPUT | {"syllabus": syllabus})

    assert response.status_code == 201
    assert list(calls) == list(OUTPUTS)
    tutor = calls["TutorAgent"]
    assert len(tutor.contents) == 1 and len(tutor.contents[0].parts) == 1
    assert json.loads(tutor.contents[0].parts[0].text) == labels
    assert not tutor.config.tools
    rendered = "\n".join([*(f"20 min — {label} — Practice the key concept." for label in labels), "5 min — Break"])
    result = response.json()
    assert result["agents"][1]["output"] == rendered
    assert result["agents"][2]["output"] == tutoring
    assert rendered in calls["ProgressAgent"].config.system_instruction
    assert tutoring in calls["ProgressAgent"].config.system_instruction
    stored = api_client.get(f"/sessions/{result['session_id']}", headers=headers).json()
    assert stored["plan_output"] == rendered
    assert stored["tutor_output"] == tutoring


@pytest.mark.parametrize("plan", [
    "Break: 5",
    "Study: 9 | 20 | Unlisted.",
    "Study: 1 | 20 | First.\nStudy: 1 | 10 | Duplicate.",
    "Study: 1 | 20 | First.\nStudy: 2 | 20 | Second.\nStudy: 3 | 20 | Excess.",
    "Study: 1 | 70 | Study.\nBreak: 21",
    "Study: 1 | 0 | Zero duration.",
    "Study: 1 | 20 | Study.\nBreak: 5\nBreak: 5",
    "Arrays and stacks",
    "Study: 1 | 20 | Study." + " " * 20_001,
    [types.Part(text="Study: 1 | 20 | Study."), types.Part.from_function_call(name="unexpected", args={})],
], ids=[
    "missing", "unlisted", "duplicate", "excess", "over-budget", "zero-duration", "extra-break",
    "malformed", "oversized", "unexpected-tool",
])
def test_invalid_planner_selection_stops_before_tutor(api_client, stub_generation, plan):
    calls = stub_generation(plan)
    headers = bearer(register(api_client, "invalid-plan@example.com"))

    response = api_client.post(
        "/sessions/run", headers=headers, json=STUDY_INPUT | {"syllabus": "Arrays, Stacks, Graphs"}
    )

    assert response.status_code == 502
    assert list(calls) == ["MoodAgent", "PlannerAgent"]
    assert api_client.get("/sessions/history", headers=headers).json()["total"] == 0


def test_oversized_tutor_output_fails_without_saving(api_client, stub_generation):
    calls = stub_generation("Study: 1 | 20 | Practice indexed access.", tutor_text="x" * 20_001)
    headers = bearer(register(api_client, "over-cap@example.com"))

    response = api_client.post("/sessions/run", headers=headers, json=STUDY_INPUT)

    assert response.status_code == 502
    assert list(calls) == ["MoodAgent", "PlannerAgent", "TutorAgent"]
    assert api_client.get("/sessions/history", headers=headers).json()["total"] == 0


@pytest.mark.parametrize("syllabus", ['"Trees (BST, AVL)", Graphs', "Trees (BST, AVL)\nGraphs"])
def test_syllabus_catalogue_preserves_punctuation_in_topic_labels(syllabus):
    catalog = plan_state(syllabus, "1")[SESSION_KEY_TOPIC_CATALOG]
    assert json.loads(catalog) == {"1": "Trees (BST, AVL)", "2": "Graphs"}
