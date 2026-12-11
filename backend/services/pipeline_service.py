"""Extract validated study outputs from a complete ADK invocation."""

import logging
import re
from contextlib import aclosing
from datetime import datetime
from time import monotonic

from backend.schemas.session import AgentOutput
from runner.run import PipelineExecutionError, STAGE_KEYS, get_stage_output, stream_studygoat

logger = logging.getLogger(__name__)
LOAD_LABEL = re.compile(r"^(?:(?:[-+*]|\d+[.)])[ \t]+)?[*_` \t]*load[*_` \t]*:", re.IGNORECASE)
LOAD_LINE = re.compile(r"load[ \t]*:[ \t]*(light|medium|heavy)\.?", re.IGNORECASE)
LOAD_MARKDOWN = re.compile(
    r"(?P<wrap>\*\*|__|`)(?P<text>load(?:[ \t]*:(?:[ \t]*(?:light|medium|heavy)\.?)?)?"
    r"|(?:light|medium|heavy)\.?)(?P=wrap)",
    re.IGNORECASE,
)
CLOCK = r"(?:0?[1-9]|1[0-2]):[0-5][0-9]\s*(?:AM|PM)"
SUGGESTED_RANGE = re.compile(rf"({CLOCK})\s*(?:-|–|to)\s*({CLOCK})", re.IGNORECASE)


class PipelineResult:
    def __init__(
        self,
        agents: list[AgentOutput],
        load_decision: str,
        suggested_time: str | None,
        total_tokens: int,
        duration_seconds: float,
    ):
        self.agents = agents
        self.load_decision = load_decision
        self.suggested_time = suggested_time
        self.total_tokens = total_tokens
        self.duration_seconds = duration_seconds

    def get_output(self, agent_name: str) -> str | None:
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
    user_message = f"""
Exam: {exam_topic}
Syllabus topics: {syllabus}
I can study around {hours_available} hours today.

Mood: {mood_input}
Yesterday: {yesterday_input}
Please help me plan realistically and not over-commit.
"""

    start_time = monotonic()
    outputs: dict[str, str] = {}
    tokens_by_stage = dict.fromkeys(STAGE_KEYS, 0)
    seen_events: set[str] = set()
    load_decision = None

    async with aclosing(stream_studygoat(user_message, syllabus=syllabus)) as events:
        remaining_stages = iter(STAGE_KEYS)
        expected = next(remaining_stages)
        async for event in events:
            if event.id and not event.partial:
                if event.id in seen_events:
                    continue
                seen_events.add(event.id)
            output = get_stage_output(event)
            if event.author not in STAGE_KEYS or event.partial:
                continue

            # Usage belongs to model turns, including turns that request a tool.
            if event.usage_metadata and not event.get_function_responses():
                tokens_by_stage[event.author] += event.usage_metadata.total_token_count or 0

            if output is None:
                continue
            if event.author != expected:
                raise PipelineExecutionError("ADK stages did not complete in the expected order.")
            outputs[event.author] = output
            if event.author == "MoodAgent":
                load_decision = _parse_load(output)
            expected = next(remaining_stages, None)

    if expected is not None or load_decision is None:
        raise PipelineExecutionError("ADK did not complete all study stages.")

    duration = round(monotonic() - start_time, 2)
    total_tokens = sum(tokens_by_stage.values())
    logger.info("Study generation completed in %.2fs (%d tokens).", duration, total_tokens)
    return PipelineResult(
        agents=[
            AgentOutput(agent_name=stage, output=outputs[stage], tokens_used=tokens_by_stage[stage])
            for stage in STAGE_KEYS
        ],
        load_decision=load_decision,
        suggested_time=_parse_suggested_time(outputs["ProgressAgent"]),
        total_tokens=total_tokens,
        duration_seconds=duration,
    )


def _parse_load(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if LOAD_LABEL.match(line)]
    match = LOAD_LINE.fullmatch(LOAD_MARKDOWN.sub(r"\g<text>", lines[0])) if len(lines) == 1 else None
    if not match:
        raise PipelineExecutionError("MoodAgent did not report one valid load decision.")
    return match[1].lower()


def _parse_suggested_time(text: str) -> str | None:
    lines = re.findall(r"^[ \t]*suggested_time[ \t]*:[ \t]*(.*)$", text, re.IGNORECASE | re.MULTILINE)
    match = SUGGESTED_RANGE.fullmatch(lines[0].strip()) if len(lines) == 1 else None
    if not match:
        return None

    # The format above permits either "2:00PM" or "2:00 PM".
    start, end = (f"{value[:-2].strip()} {value[-2:].upper()}" for value in match.groups())
    if datetime.strptime(start, "%I:%M %p") >= datetime.strptime(end, "%I:%M %p"):
        return None
    return f"{start} - {end}"
