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
    This is injected as {study_plan} in TutorAgent's and ProgressAgent's instructions.
"""

from google.adk.agents import Agent
from google.adk.models.google_llm import Gemini
from config import MODEL_NAME, get_retry_config, SESSION_KEY_PLAN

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
- The student's original message: exam details, syllabus topics, available time today
- The mood summary from MoodAgent: {mood_summary}

Your job:
    Create a structured study plan for TODAY ONLY.
    Do not plan for multiple days — focus only on today's session.

Rules by load level:
    light  → 1–2 topics max, very short blocks (20–30 min), 1 break, no pressure
    medium → 2–3 topics, 40–50 min blocks, short breaks between each
    heavy  → 3–5 topics, 50–60 min blocks, structured with review time

Output format:
    - A clear list of time blocks with topic and goal for each block
    - 1–2 sentences at the end explaining why this plan fits their current state

Example format (adapt as needed):
    2:00 PM – 2:45 PM: Topic A — goal description
    2:45 PM – 3:00 PM: Break
    3:00 PM – 3:45 PM: Topic B — goal description

Be practical. Do not stuff in all syllabus topics for a light day.
If they only have 1 hour and are tired, give them one topic and a break. That is enough.
Keep the explanation about study pacing. Omit the student's private mood and feedback text from the plan.
""",

    output_key=SESSION_KEY_PLAN,
)
