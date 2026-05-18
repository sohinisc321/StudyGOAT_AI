"""
tests/sample_inputs.py — Reusable Test Inputs
===============================================

PURPOSE:
    Provides a set of realistic student scenarios for use in:
    - Automated tests (tests/test_agents.py)
    - Manual testing during development
    - The interactive demo in main.py (DEMO_MODE)

DESIGN NOTE:
    Each scenario is a plain string matching the format that main.py
    collects from real users. Tests use these to avoid writing
    repetitive fixture strings inline.
"""

# ── Scenario 1: Tired, Anxious Student (the original notebook demo) ──────────
TIRED_ANXIOUS = """
Exam: Data Structures exam in 5 days.
Syllabus topics: Arrays, Stacks, Queues, Trees, Graphs.
I can study around 3 hours today.

Mood: I am very tired and a bit anxious, but I still want to make some progress.
Yesterday I tried to study but couldn't concentrate properly and felt guilty about it.
Please help me plan realistically and not over-commit.
"""

# ── Scenario 2: Motivated, Rested Student ────────────────────────────────────
MOTIVATED_RESTED = """
Exam: Machine Learning midterm in 7 days.
Syllabus topics: Linear Regression, Logistic Regression, Decision Trees, SVMs, Neural Networks.
I have 5 hours available today.

Mood: I slept well and I'm feeling motivated. I want to make serious progress today.
Yesterday was very productive — I finished Linear Regression notes and feel solid on it.
"""

# ── Scenario 3: Burnout, Very Low Capacity ───────────────────────────────────
BURNED_OUT = """
Exam: Organic Chemistry final in 3 days.
Syllabus topics: Functional groups, Reaction mechanisms, Stereochemistry, Spectroscopy.
I have maybe 1 hour today, possibly less.

Mood: I'm completely burned out. I've been studying for 10 days straight.
I can barely focus. I just don't want to fall behind even more.
Please don't give me too much — I need to survive today.
"""

# ── Scenario 4: Moderate State, Mixed Topics ─────────────────────────────────
MODERATE_MIXED = """
Exam: Operating Systems exam in 4 days.
Syllabus topics: Processes, Threads, Scheduling, Memory Management, File Systems.
I can study for about 2.5 hours today.

Mood: I'm okay — not tired, not energized either. A bit distracted by other things.
Yesterday I reviewed Processes but I'm not sure I understood Scheduling well.
"""

# Collection for iteration in tests
ALL_SCENARIOS = {
    "tired_anxious":   TIRED_ANXIOUS,
    "motivated":       MOTIVATED_RESTED,
    "burned_out":      BURNED_OUT,
    "moderate_mixed":  MODERATE_MIXED,
}
