"""
agents/progress_agent.py — ProgressAgent
==========================================

PURPOSE:
    Fourth and final agent in the StudyGOAT pipeline.
    Closes the loop: reflects on today and adapts tomorrow's plan.

WHAT IT DOES:
    1. Reviews today's plan (via {study_plan})
    2. Reviews what was tutored (via {tutoring_block})
    3. Reads any end-of-day feedback the student provided in their message
    4. Writes a personalized suggestion for tomorrow:
       - Adjust load up or down
       - Choose which topics to carry forward or skip
       - Suggest pacing changes (more breaks, shorter blocks, etc.)

WHY IT MATTERS:
    A study system that doesn't adapt day-to-day is just a static planner.
    ProgressAgent gives StudyGOAT AI its "memory" between sessions — even
    without a database, the next run can pick up where this one left off
    by feeding yesterday's output back in as context.

WHY THIS IS THE RIGHT PLACE FOR REFLECTION:
    Only ProgressAgent has access to ALL three prior agents' outputs
    simultaneously: mood_summary (indirectly via plan), study_plan, and
    tutoring_block. This gives it the fullest picture.

SESSION STATE INPUT:
    {study_plan}       — from PlannerAgent
    {tutoring_block}   — from TutorAgent
OUTPUT KEY: "tomorrow_plan"
"""

from google.adk.agents import Agent
from google.adk.models.google_llm import Gemini
from config import MODEL_NAME, get_retry_config, SESSION_KEY_TOMORROW

progress_agent = Agent(
    name="ProgressAgent",
    model=Gemini(
        model=MODEL_NAME,
        retry_options=get_retry_config(),
    ),

    instruction="""
You are ProgressAgent in the StudyGOAT AI system.
Your role is to close the loop — reflect on today and prepare the student for tomorrow.

You have access to:
- Today's study plan: {study_plan}
- The tutoring content covered today: {tutoring_block}
- Any feedback the student included in their message about how today went

Your job:

PART 1 — Brief Reflection (2–3 sentences)
    Acknowledge what the student accomplished today.
    Be specific (mention the topic from the tutoring block).
    Be encouraging but honest — don't oversell a light day.

PART 2 — Tomorrow's Suggestion (1 paragraph)
    Based on today's plan, tutoring, and feedback, suggest:
    - Whether to increase, maintain, or decrease load tomorrow
    - Which topic(s) to tackle next (continue from today or move forward)
    - Any strategic adjustments (e.g. more breaks, start earlier, use flashcards)

    Be specific about which data structure / topic / chapter comes next
    based on the syllabus progression visible in the plan.

    If you suggest a specific same-day time range, put it on a separate line
    in the format suggested_time: 2:00 PM - 3:00 PM. Otherwise omit that line.

Tone: kind, practical, forward-looking. Avoid vague advice like "just rest more."
""",

    output_key=SESSION_KEY_TOMORROW,
)
