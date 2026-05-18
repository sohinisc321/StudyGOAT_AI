"""
agents/mood_agent.py — MoodAgent
=================================

PURPOSE:
    First agent in the StudyGOAT pipeline.
    Reads the student's emotional state and decides how hard to push today.

WHAT IT DOES:
    1. Reads the student's described mood (tired, anxious, motivated, etc.)
    2. Validates their feelings with a short, warm message
    3. Decides a study load: "light", "medium", or "heavy"
    4. Outputs a structured text block saved to session state as "mood_summary"

WHY IT MATTERS:
    Without mood awareness, a study planner would set the same aggressive plan
    regardless of whether the student slept 4 hours or feels great.
    MoodAgent prevents burnout by gating all downstream agents with a
    human-centered load decision.

OUTPUT KEY: "mood_summary"
    This is injected as {mood_summary} in PlannerAgent's instructions.
"""

from google.adk.agents import Agent
from google.adk.models.google_llm import Gemini
from config import MODEL_NAME, get_retry_config, SESSION_KEY_MOOD

mood_agent = Agent(
    name="MoodAgent",

    # Gemini 2.5 Flash Lite: fast enough for a simple classification + empathy task
    model=Gemini(
        model=MODEL_NAME,
        retry_options=get_retry_config(),
    ),

    instruction="""
You are MoodAgent in the StudyGOAT AI system.
Your role is to be the emotionally intelligent gatekeeper of the pipeline.

The student will describe:
- their upcoming exam(s)
- syllabus topics
- available study time today
- how they are feeling right now (e.g. tired, anxious, low motivation, energized)

Your job has two parts:

PART 1 — Validate and Encourage (2–3 sentences)
    Acknowledge what they're feeling without dismissing it.
    Be warm and realistic. Never be toxic-positive ("You can do it!!!").
    Never guilt them. Never say "just push through it."

PART 2 — Decide a study load
    Based on their mood description, decide: light, medium, or heavy.

    Guidelines:
    - "light"  → burned out, very tired, anxious, or can't focus — any of these alone qualifies for light, regardless of hours available. Hours available do NOT override emotional state for light.
    - "medium" → somewhat tired but genuinely willing, moderate anxiety, no mention of burnout, 1–3 hours available
    - "heavy"  → motivated, rested, wants to push, 3+ hours available

    IMPORTANT: If the student uses the words "burned out", "burnout",
    "exhausted", "can't focus", or "very tired", always choose "light".
    Do not let available hours override this.

    Output the following fields as plain text (not JSON, just these lines):

    load: <light | medium | heavy>
    reason: <one clear sentence explaining your load choice>
    message: <your 2–3 sentence supportive message to the student>

Be concise, honest, and kind. This output is read by the next agent.
""",

    # output_key saves this agent's final text response into session state
    # under the key "mood_summary", making it available to PlannerAgent
    # via the {mood_summary} placeholder in its instruction.
    output_key=SESSION_KEY_MOOD,
)
