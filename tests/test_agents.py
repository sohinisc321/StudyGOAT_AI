"""Opt-in Gemini smoke tests. Running these tests may consume API quota."""

import re

import pytest

from tests.sample_inputs import BURNED_OUT, TIRED_ANXIOUS

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.live_gemini,
    pytest.mark.usefixtures("live_gemini"),
]


async def test_live_pipeline_completes_each_stage_in_order():
    from config import SESSION_KEY_MOOD, SESSION_KEY_PLAN, SESSION_KEY_TOMORROW, SESSION_KEY_TUTOR
    from runner.run import extract_all_outputs, run_studygoat

    stages = {
        "MoodAgent": SESSION_KEY_MOOD,
        "PlannerAgent": SESSION_KEY_PLAN,
        "TutorAgent": SESSION_KEY_TUTOR,
        "ProgressAgent": SESSION_KEY_TOMORROW,
    }
    events = await run_studygoat(
        TIRED_ANXIOUS, syllabus="Arrays, Stacks, Queues, Trees, Graphs", hours_available="3", debug=False
    )
    outputs = extract_all_outputs(events)
    completed = {}
    for event in events:
        state_key = stages.get(event.author)
        if state_key and event.actions and event.actions.state_delta.get(state_key):
            completed.setdefault(event.author, None)

    assert list(completed) == list(stages)
    assert all(outputs.get(key, "").strip() for key in stages.values())
    assert re.search(r"\b(light|medium|heavy)\b", outputs[SESSION_KEY_MOOD], re.IGNORECASE)
    assert re.search(r"(?m)^\s*1[.)]\s", outputs[SESSION_KEY_TUTOR])


async def test_live_burnout_gets_light_load():
    from config import SESSION_KEY_MOOD
    from runner.run import extract_all_outputs, run_studygoat

    outputs = extract_all_outputs(await run_studygoat(
        BURNED_OUT, syllabus="Functional groups, Reaction mechanisms", hours_available="1", debug=False
    ))

    assert re.search(r"\bload:\s*light\b", outputs.get(SESSION_KEY_MOOD, ""), re.IGNORECASE)
