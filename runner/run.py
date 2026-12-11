"""Run the ADK sequence in an isolated, short-lived session."""

import logging
from collections.abc import AsyncIterator, Iterable
from contextlib import aclosing
from uuid import uuid4

from google.adk.agents.run_config import RunConfig
from google.adk.events import Event
from google.adk.runners import InMemoryRunner
from google.adk.telemetry.context import ContentCapturingMode, TelemetryConfig
from google.genai import types
from google.genai.errors import APIError

from config import (
    MAX_STAGE_OUTPUT_CHARS,
    SESSION_KEY_MOOD,
    SESSION_KEY_PLAN,
    SESSION_KEY_TOMORROW,
    SESSION_KEY_TUTOR,
    has_gemini_credentials,
)
from pipeline.studygoat_pipeline import studygoat_pipeline
from utils.display import display_run_results
from utils.study_plan import plan_state

logger = logging.getLogger(__name__)
STAGE_KEYS = {
    "MoodAgent": SESSION_KEY_MOOD,
    "PlannerAgent": SESSION_KEY_PLAN,
    "TutorAgent": SESSION_KEY_TUTOR,
    "ProgressAgent": SESSION_KEY_TOMORROW,
}


class PipelineExecutionError(RuntimeError):
    """Generation failed or returned incomplete data."""


class ProviderUnavailable(PipelineExecutionError):
    """The generation provider is unconfigured or cannot serve requests."""


async def stream_studygoat(user_message: str, *, syllabus: str, hours_available: str) -> AsyncIterator[Event]:
    if not has_gemini_credentials():
        raise ProviderUnavailable("Gemini credentials are not configured.")

    # Use an opaque identifier rather than an account identity in SDK metadata.
    run_id = uuid4().hex
    run_config = RunConfig(telemetry=TelemetryConfig(capture_message_content=ContentCapturingMode.NO_CONTENT))
    try:
        async with InMemoryRunner(agent=studygoat_pipeline, app_name="studygoat") as runner:
            session = await runner.session_service.create_session(
                app_name=runner.app_name,
                user_id=run_id,
                state=plan_state(syllabus, hours_available),
            )
            events = runner.run_async(
                user_id=run_id,
                session_id=session.id,
                new_message=types.UserContent(parts=[types.Part(text=user_message)]),
                run_config=run_config,
            )
            async with aclosing(events):
                async for event in events:
                    yield event
    except APIError as exc:
        logger.warning("Gemini rejected a generation request (status %s).", exc.code)
        if exc.code in {401, 403, 404, 429} or exc.code >= 500:
            raise ProviderUnavailable("Gemini is currently unavailable.") from None
        raise PipelineExecutionError("Gemini rejected the request.") from None
    except TimeoutError:
        raise
    except Exception as exc:
        logger.warning("ADK execution failed (%s).", type(exc).__name__)
        raise PipelineExecutionError("ADK execution failed.") from None


def get_stage_output(event: Event) -> str | None:
    """Read only the expected state delta from a completed text event."""
    if event.error_code or event.error_message or event.interrupted:
        raise PipelineExecutionError("ADK reported an unsuccessful stage.")
    if event.finish_reason not in (None, types.FinishReason.STOP, types.FinishReason.FINISH_REASON_UNSPECIFIED):
        raise PipelineExecutionError("ADK reported an incomplete model response.")

    key = STAGE_KEYS.get(event.author)
    if (
        not key or event.partial or not event.is_final_response()
        or event.get_function_calls() or event.get_function_responses()
        or event.long_running_tool_ids or not event.content
        or not any(part.text and not part.thought for part in event.content.parts or ())
    ):
        return None

    if key not in event.actions.state_delta:
        return None
    output = event.actions.state_delta[key]
    if not isinstance(output, str) or not output.strip() or len(output) > MAX_STAGE_OUTPUT_CHARS:
        raise PipelineExecutionError(f"{event.author} returned invalid stage text.")
    return output.strip()


async def run_studygoat(
    user_message: str, *, syllabus: str, hours_available: str, debug: bool = True
) -> list[Event]:
    """Collect events for local callers. The API uses the streaming runner directly."""
    events = [
        event async for event in stream_studygoat(user_message, syllabus=syllabus, hours_available=hours_available)
    ]
    if debug:
        display_run_results([event for event in events if get_stage_output(event) is not None])
    return events


def extract_all_outputs(events: Iterable[Event]) -> dict[str, str]:
    outputs = {}
    for event in events:
        output = get_stage_output(event)
        if output is not None:
            outputs[STAGE_KEYS[event.author]] = output
    return outputs


def extract_final_output(events: Iterable[Event]) -> str:
    return extract_all_outputs(events).get(SESSION_KEY_TOMORROW, "")
