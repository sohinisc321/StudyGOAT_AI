"""
pipeline/studygoat_pipeline.py — StudyGOAT Sequential Pipeline
================================================================

PURPOSE:
    Wires all four agents into a SequentialAgent, which is the root agent
    handed to the runner. This is the central orchestration file.

HOW SEQUENTIAL AGENT WORKS:
    SequentialAgent runs its sub_agents list in order, one after the other.
    Each agent runs to completion before the next one starts.
    Session state (mood_summary, study_plan, etc.) is shared across all agents
    through the same InMemorySession — that's how {placeholders} get resolved.

    Flow:
        MoodAgent → state["mood_summary"] is set
        PlannerAgent reads {mood_summary} → state["study_plan"] is set
        TutorAgent receives only the validated scheduled topics from session state
            → state["tutoring_block"] is set
        ProgressAgent reads {study_plan} + {tutoring_block} → state["tomorrow_plan"] is set

WHY SEPARATE THIS FROM agents/:
    The pipeline is not an agent — it's the orchestration layer.
    Keeping it separate makes it easy to:
    - Swap agents in/out without touching individual agent files
    - Add a new agent (e.g. QuizGraderAgent) in one place
    - Test the pipeline independently from individual agents

USAGE:
    from pipeline.studygoat_pipeline import studygoat_pipeline
    runner = InMemoryRunner(agent=studygoat_pipeline)
"""

from google.adk.agents import SequentialAgent
from agents import mood_agent, planner_agent, tutor_agent, progress_agent

# ─────────────────────────────────────────────────────────────────
# Build the sequential pipeline
# ─────────────────────────────────────────────────────────────────
# SequentialAgent is a built-in ADK orchestrator that runs sub_agents
# in the exact order they are listed. There is no routing or branching —
# every agent always runs. This is intentional: all four steps are always
# valuable regardless of the student's input.
studygoat_pipeline = SequentialAgent(
    name="StudyGOATAgent",
    description=(
        "A mood-aware, adaptive study assistant. "
        "Runs MoodAgent → PlannerAgent → TutorAgent → ProgressAgent in sequence."
    ),
    sub_agents=[
        mood_agent,       # Step 1: understand emotional state
        planner_agent,    # Step 2: build today's plan
        tutor_agent,      # Step 3: deep-dive one topic with quiz
        progress_agent,   # Step 4: adapt for tomorrow
    ],
)
