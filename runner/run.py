"""
runner/run.py — StudyGOAT Pipeline Runner
==========================================

PURPOSE:
    Contains the async function that runs the StudyGOAT pipeline end-to-end.
    Separating this from main.py keeps concerns clean:
    - main.py handles user input / interactive loop
    - run.py handles ADK session management and event processing

HOW InMemoryRunner WORKS:
    InMemoryRunner is ADK's built-in runner for local development.
    It manages:
    - Session creation (each run gets a unique session_id)
    - Session state (the shared dict where output_key values are stored)
    - Routing messages to the root agent (studygoat_pipeline)

    run_debug() vs run():
    - run()       → returns only the final agent's output
    - run_debug() → returns ALL events from ALL agents in sequence
    We use run_debug() here so we can display each agent's output separately.

ASYNC DESIGN:
    ADK's runner methods are async (they await network calls to Gemini).
    The run_studygoat() function is therefore async too.
    It is called from main.py with asyncio.run().

USAGE:
    import asyncio
    from runner.run import run_studygoat
    asyncio.run(run_studygoat(user_message))
"""

import asyncio
from google.adk.runners import InMemoryRunner
from pipeline.studygoat_pipeline import studygoat_pipeline
from utils.display import display_run_results


async def run_studygoat(user_message: str, debug: bool = True) -> list:
    """
    Run the full StudyGOAT pipeline for a given student message.

    Args:
        user_message: The student's input describing their exam, mood, topics, time.
        debug:        If True, display formatted output for each agent.
                      If False, return events silently (useful for testing).

    Returns:
        List of ADK Event objects from all agents in the pipeline.
    """
    # InMemoryRunner wraps the root agent and manages session state.
    # Each call to InMemoryRunner creates a fresh in-memory session store.
    runner = InMemoryRunner(agent=studygoat_pipeline)

    # run_debug() fires the pipeline and returns one Event per agent.
    # Each event contains:
    #   - event.author         → which agent produced it
    #   - event.content.parts  → the text or tool-use output
    #   - event.actions.state_delta → what this agent added to session state
    #   - event.usage_metadata → token counts
    events = await runner.run_debug(user_message)

    if debug:
        display_run_results(events)

    return events


def extract_final_output(events: list) -> str:
    """
    Extract just the last agent's text output (ProgressAgent's tomorrow plan).
    Useful if you want only the final recommendation without intermediate steps.

    Args:
        events: List of ADK Event objects from run_studygoat()

    Returns:
        String text of the last event, or empty string if unavailable.
    """
    if not events:
        return ""

    last_event = events[-1]
    if last_event.content and last_event.content.parts:
        for part in last_event.content.parts:
            text = getattr(part, "text", None)
            if text:
                return text
    return ""


def extract_all_outputs(events: list) -> dict:
    """
    Extract text outputs from all agents as a dictionary.
    Keys match the output_key values defined in each agent.

    Args:
        events: List of ADK Event objects from run_studygoat()

    Returns:
        Dict with keys: mood_summary, study_plan, tutoring_block, tomorrow_plan
    """
    outputs = {}
    for event in events:
        agent_name = getattr(event, "author", "")
        # Read the state_delta to get what this agent stored
        state_delta = getattr(event.actions, "state_delta", {}) if event.actions else {}
        outputs.update(state_delta)
    return outputs
