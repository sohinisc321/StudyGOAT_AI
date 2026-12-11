"""
agents/planner_agent.py — PlannerAgent
========================================

PURPOSE:
    Second agent in the StudyGOAT pipeline.
    Turns the mood decision + student context into a concrete daily study plan.

WHAT IT DOES:
    1. Reads the mood summary from MoodAgent (via {mood_summary} placeholder)
    2. Reads the original student message (exam, syllabus, time)
    3. Creates a structured time-blocked plan for TODAY ONLY
    4. Scales intensity based on load: light / medium / heavy

WHY IT MATTERS:
    Most study planners ignore emotional state and dump a full syllabus on you.
    PlannerAgent respects the load decision so students don't over-commit,
    which is the #1 cause of study session abandonment.

SESSION STATE INPUT:  {mood_summary}  — from MoodAgent
OUTPUT KEY: "study_plan"
    ProgressAgent reads the rendered schedule. TutorAgent receives the selected topic labels.
"""

from google.adk.agents import Agent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models.google_llm import Gemini
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from config import (
    MAX_STAGE_OUTPUT_CHARS, MODEL_NAME, SESSION_KEY_AVAILABLE_HOURS, SESSION_KEY_MOOD, SESSION_KEY_PLAN,
    SESSION_KEY_TOPIC_CATALOG, SESSION_KEY_TUTOR_TOPICS, get_retry_config,
)
from utils.study_plan import parse_load, validate_schedule


def _publish_schedule(callback_context: CallbackContext, llm_response: LlmResponse) -> LlmResponse | None:
    if (
        llm_response.partial or llm_response.interrupted or llm_response.error_code or llm_response.error_message
        or llm_response.finish_reason not in (None, types.FinishReason.STOP, types.FinishReason.FINISH_REASON_UNSPECIFIED)
        or not llm_response.content
    ):
        return None
    parts = llm_response.content.parts or ()
    if any(part.function_call is not None or part.function_response is not None for part in parts):
        raise ValueError("PlannerAgent returned unexpected tool content.")
    text = "\n".join(part.text for part in parts if part.text and not part.thought)
    if len(text) > MAX_STAGE_OUTPUT_CHARS:
        raise ValueError("PlannerAgent returned oversized schedule text.")
    state = callback_context.state
    schedule, topics = validate_schedule(
        text,
        state[SESSION_KEY_TOPIC_CATALOG],
        state[SESSION_KEY_AVAILABLE_HOURS],
        parse_load(state[SESSION_KEY_MOOD]),
    )
    state[SESSION_KEY_TUTOR_TOPICS] = topics
    return llm_response.model_copy(update={"content": types.ModelContent(parts=[types.Part(text=schedule)])})

planner_agent = Agent(
    name="PlannerAgent",
    model=Gemini(
        model=MODEL_NAME,
        retry_options=get_retry_config(),
    ),

    instruction="""
You are PlannerAgent in the StudyGOAT AI system.
Your role is to turn the student's constraints into a realistic, achievable daily plan.

You receive:
- The student's original message provides exam details.
- The mood summary from MoodAgent: {mood_summary}
- Available time in hours: {available_hours}
- Numbered syllabus catalogue (ID to academic label): {topic_catalog}

Your job:
    Create a structured study plan for TODAY ONLY.
    Do not plan for multiple days — focus only on today's session.

Rules by load level:
    light  → at most 2 topics, short blocks, no pressure
    medium → at most 3 topics, moderate blocks
    heavy  → at most 5 topics, longer blocks with review time

Output format:
    Return one block per line, with no headings, bullets, or code fences.
    Study: <catalogue ID> | <minutes> | <short academic goal>
    Break: <minutes>

Include at least one study block. Use each selected ID once. Select only IDs in the catalogue.
Include at most one break per study block, if time allows. All durations must be positive and
the total, including breaks, must fit the available hours. Use decimal minutes if necessary.
Goals must be on one line, at most 240 characters, and contain no vertical bars.

Be practical. Do not stuff in all syllabus topics for a light day.
If they only have 1 hour and are tired, give them one topic and a break. That is enough.
Omit the student's private mood and feedback text from the plan.
""",

    after_model_callback=_publish_schedule,
    output_key=SESSION_KEY_PLAN,
)
