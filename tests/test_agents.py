"""
tests/test_agents.py — Unit and Integration Tests
===================================================

PURPOSE:
    Tests to verify that the StudyGOAT pipeline:
    1. Runs without crashing on standard inputs
    2. Produces output from all 4 agents
    3. Stores the expected keys in session state
    4. MoodAgent output contains the required load field

HOW TO RUN:
    pip install pytest pytest-asyncio
    pytest tests/test_agents.py -v

NOTE ON ASYNC:
    All runner calls are async, so tests are marked with @pytest.mark.asyncio.
    The pytest-asyncio package handles the event loop automatically.

NOTE ON COSTS:
    These tests make real API calls to Gemini.
    Running all tests will consume some API quota.
    Mark slow tests with @pytest.mark.slow and exclude with:
        pytest tests/test_agents.py -v -m "not slow"
"""

import pytest
import asyncio
from runner.run import run_studygoat, extract_all_outputs
from tests.sample_inputs import TIRED_ANXIOUS, BURNED_OUT, MOTIVATED_RESTED
from config import SESSION_KEY_MOOD, SESSION_KEY_PLAN, SESSION_KEY_TUTOR, SESSION_KEY_TOMORROW


# ─────────────────────────────────────────────────────────────────
# Helper
# ─────────────────────────────────────────────────────────────────

async def _run(message: str) -> tuple[list, dict]:
    """Run pipeline and return (events, state_outputs)."""
    events = await run_studygoat(message, debug=False)
    outputs = extract_all_outputs(events)
    return events, outputs


# ─────────────────────────────────────────────────────────────────
# Test 1: Pipeline produces 4 events (one per agent)
# ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.slow
async def test_pipeline_produces_four_events():
    events, _ = await _run(TIRED_ANXIOUS)
    assert len(events) == 4, (
        f"Expected 4 events (one per agent), got {len(events)}. "
        "Check that all 4 agents are in the SequentialAgent."
    )


# ─────────────────────────────────────────────────────────────────
# Test 2: All 4 session state keys are populated
# ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.slow
async def test_all_session_keys_present():
    _, outputs = await _run(TIRED_ANXIOUS)
    for key in [SESSION_KEY_MOOD, SESSION_KEY_PLAN, SESSION_KEY_TUTOR, SESSION_KEY_TOMORROW]:
        assert key in outputs, f"Missing session key: '{key}'"
        assert len(outputs[key]) > 0, f"Session key '{key}' is empty"


# ─────────────────────────────────────────────────────────────────
# Test 3: MoodAgent output contains a load decision
# ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.slow
async def test_mood_agent_contains_load():
    _, outputs = await _run(TIRED_ANXIOUS)
    mood_output = outputs.get(SESSION_KEY_MOOD, "")
    # The mood output should contain one of the three load values
    assert any(load in mood_output.lower() for load in ["light", "medium", "heavy"]), (
        f"MoodAgent output did not contain a load decision.\nOutput: {mood_output}"
    )


# ─────────────────────────────────────────────────────────────────
# Test 4: Burned out student gets a "light" load
# ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.slow
async def test_burned_out_gets_light_load():
    _, outputs = await _run(BURNED_OUT)
    mood_output = outputs.get(SESSION_KEY_MOOD, "").lower()
    assert "light" in mood_output, (
        f"Expected 'light' load for burned-out student, but got:\n{mood_output}"
    )


# ─────────────────────────────────────────────────────────────────
# Test 5: TutorAgent output contains quiz questions
# ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.slow
async def test_tutor_agent_contains_quiz():
    _, outputs = await _run(TIRED_ANXIOUS)
    tutor_output = outputs.get(SESSION_KEY_TUTOR, "")
    # Quiz questions are numbered — look for "1." or "1)"
    has_numbered_questions = any(f"{i}." in tutor_output for i in range(1, 6))
    assert has_numbered_questions, (
        f"TutorAgent output doesn't appear to contain numbered quiz questions.\n"
        f"Output: {tutor_output[:500]}"
    )


# ─────────────────────────────────────────────────────────────────
# Test 6: Events are authored by the correct agent names
# ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.slow
async def test_event_authors_are_correct():
    events, _ = await _run(TIRED_ANXIOUS)
    expected_authors = ["MoodAgent", "PlannerAgent", "TutorAgent", "ProgressAgent"]
    actual_authors = [getattr(e, "author", None) for e in events]
    assert actual_authors == expected_authors, (
        f"Expected agent order {expected_authors}, got {actual_authors}"
    )
