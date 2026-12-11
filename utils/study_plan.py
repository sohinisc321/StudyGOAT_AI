"""Validate the schedule shared by Planner, Tutor, and the API."""

import csv
import json
import re
from decimal import Decimal

from config import SESSION_KEY_AVAILABLE_HOURS, SESSION_KEY_TOPIC_CATALOG

_TOPIC_LIMITS = {"light": 2, "medium": 3, "heavy": 5}
_LOAD_LABEL = re.compile(r"^(?:(?:[-+*]|\d+[.)])[ \t]+)?[*_` \t]*load[*_` \t]*:", re.IGNORECASE)
_LOAD_LINE = re.compile(r"load[ \t]*:[ \t]*(light|medium|heavy)\.?", re.IGNORECASE)
_LOAD_MARKDOWN = re.compile(
    r"(?P<wrap>\*\*|__|`)(?P<text>load(?:[ \t]*:(?:[ \t]*(?:light|medium|heavy)\.?)?)?"
    r"|(?:light|medium|heavy)\.?)(?P=wrap)",
    re.IGNORECASE,
)
_MINUTES = r"[0-9]{1,4}(?:\.[0-9]{1,15})?"
_STUDY_BLOCK = re.compile(rf"Study: ([1-9][0-9]{{0,3}}) \| ({_MINUTES}) \| ([^|]{{1,240}})")
_BREAK_BLOCK = re.compile(rf"Break: ({_MINUTES})")


def parse_load(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if _LOAD_LABEL.match(line)]
    match = _LOAD_LINE.fullmatch(_LOAD_MARKDOWN.sub(r"\g<text>", lines[0])) if len(lines) == 1 else None
    if not match:
        raise ValueError("MoodAgent did not report one valid load decision.")
    return match[1].lower()


def plan_state(syllabus: str, hours_available: str) -> dict[str, str]:
    """Build the numbered catalogue used for both prompting and validation."""
    lines = syllabus.strip().splitlines()
    entries = lines if len(lines) != 1 else next(csv.reader(lines, skipinitialspace=True))
    topics = list(dict.fromkeys(entry.strip() for entry in entries if entry.strip()))
    if not topics:
        raise ValueError("The syllabus contains no academic topic entries.")
    return {
        SESSION_KEY_TOPIC_CATALOG: json.dumps(dict(enumerate(topics, 1)), ensure_ascii=False),
        SESSION_KEY_AVAILABLE_HOURS: hours_available,
    }


def validate_schedule(
    text: str, catalog_json: str, hours_available: str, load: str
) -> tuple[str, list[str]]:
    """Render only validated blocks and return their original topic labels in order."""
    catalog = json.loads(catalog_json)
    topic_limit = _TOPIC_LIMITS[load]
    lines = text.strip().splitlines()
    if len(lines) > 2 * topic_limit:
        raise ValueError("PlannerAgent returned too many schedule blocks.")

    rendered = []
    selected = {}
    total_minutes = Decimal(0)
    for line in lines:
        line = line.strip()
        if study := _STUDY_BLOCK.fullmatch(line):
            reference, duration, goal = study.groups()
            if reference not in catalog or reference in selected or len(selected) >= topic_limit:
                raise ValueError("PlannerAgent selected invalid, duplicate or excessive topic references.")
            topic = catalog[reference]
            selected[reference] = topic
            label = f"{topic} — {goal}"
        elif pause := _BREAK_BLOCK.fullmatch(line):
            duration = pause[1]
            label = "Break"
        else:
            raise ValueError("PlannerAgent returned a malformed schedule block.")
        minutes = Decimal(duration)
        if minutes <= 0:
            raise ValueError("PlannerAgent returned a nonpositive duration.")
        total_minutes += minutes
        rendered.append(f"{format(minutes.normalize(), 'f')} min — {label}")

    if not selected or total_minutes > Decimal(hours_available) * 60:
        raise ValueError("PlannerAgent returned no topics or exceeded the available study time.")
    if len(rendered) > 2 * len(selected):
        raise ValueError("PlannerAgent returned more breaks than study blocks.")
    return "\n".join(rendered), list(selected.values())
