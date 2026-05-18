"""
backend/services/pipeline_service.py — Pipeline Service
=========================================================

PURPOSE:
    The bridge between FastAPI and your existing ADK pipeline.
    Translates an API request into a pipeline run, extracts all outputs,
    and returns structured data ready to be saved to the database.

WHY A SERVICE LAYER?
    Routers should only handle HTTP concerns (request parsing, responses).
    Business logic — like running the pipeline and parsing its output —
    lives here. This makes the router thin and this service testable
    independently.

HOW IT CONNECTS TO YOUR EXISTING CODE:
    Your agents/, pipeline/, and runner/ directories are UNCHANGED.
    This service just imports run_studygoat() from runner/run.py and
    calls it exactly like main.py does — but instead of printing to
    the terminal, it returns structured data.

OUTPUT PARSING:
    The pipeline returns ADK Event objects. This service:
    1. Extracts text from each event by author name
    2. Parses the load decision ("light"/"medium"/"heavy") from MoodAgent
    3. Parses the suggested time from ProgressAgent output
    4. Counts total tokens across all agents
    5. Times the full pipeline run
"""

import time
import re
from typing import Optional
from runner.run import run_studygoat
from backend.schemas.session import AgentOutput


# Agent names in pipeline order — must match the agent name= values
AGENT_ORDER = ["MoodAgent", "PlannerAgent", "TutorAgent", "ProgressAgent"]


class PipelineResult:
    """
    Structured result from one pipeline run.
    Returned by run_pipeline() and used by the sessions router
    to build the API response and save to the database.
    """
    def __init__(
        self,
        agents: list[AgentOutput],
        load_decision: str,
        suggested_time: Optional[str],
        total_tokens: int,
        duration_seconds: float,
    ):
        self.agents = agents
        self.load_decision = load_decision
        self.suggested_time = suggested_time
        self.total_tokens = total_tokens
        self.duration_seconds = duration_seconds

    def get_output(self, agent_name: str) -> Optional[str]:
        """Get the text output for a specific agent by name."""
        for agent in self.agents:
            if agent.agent_name == agent_name:
                return agent.output
        return None


async def run_pipeline(
    exam_topic: str,
    syllabus: str,
    hours_available: str,
    mood_input: str,
    yesterday_input: str,
) -> PipelineResult:
    """
    Run the full StudyGOAT pipeline and return structured results.

    This is the only function the router needs to call.
    It handles everything: formatting the prompt, running the pipeline,
    extracting outputs, parsing load/time, counting tokens.

    Args:
        exam_topic:       What exam the student is studying for
        syllabus:         Comma-separated list of topics
        hours_available:  How many hours they have today
        mood_input:       How they're feeling right now
        yesterday_input:  How yesterday's study went

    Returns:
        PipelineResult with all agent outputs and metadata
    """
    # ── Format the user message (same format as main.py) ──────────
    user_message = f"""
Exam: {exam_topic}
Syllabus topics: {syllabus}
I can study around {hours_available} hours today.

Mood: {mood_input}
Yesterday: {yesterday_input}
Please help me plan realistically and not over-commit.
"""

    # ── Run the pipeline and time it ──────────────────────────────
    start_time = time.time()
    events = await run_studygoat(user_message, debug=False)
    duration = round(time.time() - start_time, 2)

    # ── Extract outputs from ADK events ───────────────────────────
    # Build a dict: {agent_name: (text_output, tokens_used)}
    event_map: dict[str, tuple[str, int]] = {}

    for event in events:
        agent_name = getattr(event, "author", None)
        if not agent_name:
            continue

        # Extract text from event parts
        text = ""
        if event.content and event.content.parts:
            text_parts = [
                getattr(part, "text", "") or ""
                for part in event.content.parts
            ]
            text = "\n".join(p for p in text_parts if p).strip()

        # Extract token count
        tokens = 0
        usage = getattr(event, "usage_metadata", None)
        if usage:
            tokens = getattr(usage, "total_token_count", 0) or 0

        event_map[agent_name] = (text, tokens)

    # ── Build ordered AgentOutput list ────────────────────────────
    agent_outputs: list[AgentOutput] = []
    total_tokens = 0

    for name in AGENT_ORDER:
        if name in event_map:
            text, tokens = event_map[name]
            agent_outputs.append(AgentOutput(
                agent_name=name,
                output=text,
                tokens_used=tokens,
            ))
            total_tokens += tokens

    # ── Parse load decision from MoodAgent output ─────────────────
    mood_text = event_map.get("MoodAgent", ("", 0))[0].lower()
    load_decision = _parse_load(mood_text)

    # ── Parse suggested time from ProgressAgent output ────────────
    progress_text = event_map.get("ProgressAgent", ("", 0))[0]
    suggested_time = _parse_suggested_time(progress_text)

    return PipelineResult(
        agents=agent_outputs,
        load_decision=load_decision,
        suggested_time=suggested_time,
        total_tokens=total_tokens,
        duration_seconds=duration,
    )


def _parse_load(mood_text: str) -> str:
    """
    Extract load decision from MoodAgent's output text.

    MoodAgent outputs a line like: "load: light"
    We search for the keyword after "load:" and return it.
    Defaults to "medium" if parsing fails.
    """
    match = re.search(r"load:\s*(light|medium|heavy)", mood_text, re.IGNORECASE)
    if match:
        return match.group(1).lower()
    # Fallback: scan for any of the three words
    for load in ["light", "medium", "heavy"]:
        if load in mood_text:
            return load
    return "medium"


def _parse_suggested_time(progress_text: str) -> Optional[str]:
    """
    Try to extract a time suggestion from ProgressAgent's output.

    Looks for patterns like:
    - "suggested_time: 2:00 PM - 3:00 PM"
    - "2:00 PM - 3:00 PM"
    - "1:00 PM to 2:00 PM"

    Returns None if no time pattern is found.
    This will be used in Phase 3 for Google Calendar integration.
    """
    # Look for explicit suggested_time label first (Phase 3 improvement)
    labeled = re.search(
        r"suggested_time:\s*(.+?)(?:\n|$)",
        progress_text,
        re.IGNORECASE,
    )
    if labeled:
        return labeled.group(1).strip()

    # Fall back to any time range pattern like "2:00 PM - 3:00 PM"
    time_range = re.search(
        r"\d{1,2}:\d{2}\s*(?:AM|PM)\s*[-–to]+\s*\d{1,2}:\d{2}\s*(?:AM|PM)",
        progress_text,
        re.IGNORECASE,
    )
    if time_range:
        return time_range.group(0).strip()

    return None
