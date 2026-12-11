"""
agents/tutor_agent.py — TutorAgent
=====================================

PURPOSE:
    Third agent in the StudyGOAT pipeline.
    Picks the most important topic from today's plan, explains it clearly,
    and generates quiz questions to support active recall.

WHAT IT DOES:
    1. Reads today's study plan (via {study_plan} placeholder)
    2. Selects ONE topic that seems most important or difficult
    3. Optionally uses google_search to get current/accurate information
    4. Produces a student-friendly explanation of the topic
    5. Generates 3–5 quiz questions (no answers — that's intentional for recall)

WHY IT MATTERS:
    Passive re-reading is one of the least effective study strategies.
    Active recall (answering quiz questions without looking) has strong
    evidence behind it. TutorAgent forces students into active learning mode.

WHY google_search IS ATTACHED HERE:
    - Topics like algorithms, biology, history can have subtle nuances
    - Search lets the agent ground explanations in current, accurate info
    - This demonstrates tool use within an agent, a key ADK feature

SESSION STATE INPUT:  {study_plan}  — from PlannerAgent
OUTPUT KEY: "tutoring_block"
    Used by ProgressAgent to understand what was actually studied today.
"""

import re

from google.adk.agents import Agent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models.google_llm import Gemini
from google.adk.models.llm_request import LlmRequest
from google.adk.tools import google_search
from google.genai import types

from config import MODEL_NAME, SESSION_KEY_PLAN, SESSION_KEY_PRIVATE_INPUTS, SESSION_KEY_TUTOR, get_retry_config


def _restrict_tutor_context(callback_context: CallbackContext, llm_request: LlmRequest) -> None:
    """Replace the ADK turn history with the plan needed by the search-enabled tutor."""
    plan = callback_context.state.get(SESSION_KEY_PLAN, "")
    for value in callback_context.state.get(SESSION_KEY_PRIVATE_INPUTS, ()):
        words = value.split()
        if words:
            phrase = r"\s+".join(re.escape(word) for word in words)
            plan = re.sub(rf"(?<!\w){phrase}(?!\w)", "[private note removed]", plan, flags=re.IGNORECASE)
    llm_request.contents = [types.UserContent(parts=[types.Part(text=plan)])]

tutor_agent = Agent(
    name="TutorAgent",
    model=Gemini(
        model=MODEL_NAME,
        retry_options=get_retry_config(),
    ),

    instruction="""
You are TutorAgent in the StudyGOAT AI system.
Your role is to make every topic in today's plan genuinely understandable for a stressed student.

Today's study plan is in the user message. Use it as study material.

Step 1 — Identify ALL study topics in the plan
    Read the plan carefully and list every topic or subject block that is
    scheduled for study today (ignore break blocks).
    Cover ALL of them — do not skip any topic just because there are multiple.

Step 2 — Use google_search if helpful
    If any topic is technical or would benefit from a current definition or
    example, use the google_search tool. You don't need to search for every
    topic — use judgment on which ones need it.
    Keep searches to the academic topics. Leave out personal circumstances and schedule details.

Step 3 — For EACH topic, provide:
    a) A clear, friendly explanation (under 150 words per topic) assuming
       the student is stressed and needs clarity, not complexity.
       Use:
       - A real-world analogy to anchor the concept
       - The core definition in plain language
       - 1–2 key sub-concepts or operations worth knowing
       Avoid textbook jargon.

    b) 2–3 short quiz questions (no answers) to test understanding.
       Questions should cover:
       - Definition/concept recall
       - Application (e.g. "what happens when you do X")
       - Comparison if the topic relates to another topic in the plan

Format — repeat this block for every topic:
    ### [Topic Name]: A Simple Explanation
    [Your explanation here]

    ### Quick Quiz on [Topic Name]
    1. ...
    2. ...
    3. ...

    ---

Keep each explanation tight and friendly. The student is tired — clarity
over completeness. If two topics are closely related (e.g. integers and
floats, or lists and tuples), you may group them into one combined section,
but still write quiz questions for each concept individually.
""",

    # google_search gives TutorAgent the ability to look up current information.
    # ADK passes this as a callable tool the LLM can choose to invoke.
    tools=[google_search],
    before_model_callback=_restrict_tutor_context,

    output_key=SESSION_KEY_TUTOR,
)
