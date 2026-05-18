"""
utils/display.py — Terminal Display Utilities
==============================================

PURPOSE:
    Pretty-prints the output of each agent to the terminal using `rich`.
    Without this, the raw ADK Event objects are printed (hard to read).

HOW IT WORKS:
    ADK's InMemoryRunner returns a list of Event objects.
    Each Event has:
        - event.author  → the name of the agent that produced it (e.g. "MoodAgent")
        - event.content.parts[0].text → the actual text response
        - event.usage_metadata → token counts (useful for debugging cost)

    display_run_results() iterates over these events and prints each one
    in a clearly labeled, color-coded panel.

USAGE:
    from utils.display import display_run_results
    events = await runner.run_debug(user_message)
    display_run_results(events)
"""

from rich.console import Console
from rich.panel import Panel
from rich.text import Text
from rich.rule import Rule
from rich import print as rprint

console = Console()

# Map each agent name to a display color for visual distinction
AGENT_COLORS = {
    "MoodAgent":     "bold magenta",
    "PlannerAgent":  "bold cyan",
    "TutorAgent":    "bold green",
    "ProgressAgent": "bold yellow",
}


def _get_text_from_event(event) -> str:
    """
    Safely extract the text content from an ADK Event object.

    ADK events have a content.parts list. Each part can be:
    - A text part (part.text is a string)
    - A tool use part (part.text is None or absent)

    We join all non-empty text parts together.
    """
    if not event.content or not event.content.parts:
        return "[no text content]"

    text_parts = []
    for part in event.content.parts:
        # Part may have a .text attribute — check it exists and is non-empty
        part_text = getattr(part, "text", None)
        if part_text:
            text_parts.append(part_text)

    return "\n".join(text_parts) if text_parts else "[no text content]"


def display_run_results(events: list) -> None:
    """
    Print a formatted summary of all agent events from a run.

    Args:
        events: List of ADK Event objects returned by runner.run_debug()
    """
    console.print()
    console.print(Rule("[bold white]🐐 StudyGOAT AI — Session Output[/bold white]"))
    console.print()

    for event in events:
        agent_name = getattr(event, "author", "Unknown")
        color = AGENT_COLORS.get(agent_name, "white")
        text = _get_text_from_event(event)

        # Print token usage if available (useful for monitoring API costs)
        usage = getattr(event, "usage_metadata", None)
        token_info = ""
        if usage:
            token_info = (
                f"  [dim]({usage.prompt_token_count} prompt + "
                f"{usage.candidates_token_count} output = "
                f"{usage.total_token_count} total tokens)[/dim]"
            )

        console.print(
            Panel(
                text,
                title=f"[{color}]{agent_name}[/{color}]{token_info}",
                border_style=color.replace("bold ", ""),
                padding=(1, 2),
            )
        )
        console.print()

    console.print(Rule("[dim]End of session[/dim]"))


def display_session_state(session_state: dict) -> None:
    """
    Print the final session state dictionary (all output_key values).
    Useful for debugging what each agent stored.

    Args:
        session_state: dict from runner.session.state or similar
    """
    console.print()
    console.print(Rule("[bold white]📦 Session State (all stored keys)[/bold white]"))
    console.print()

    for key, value in session_state.items():
        console.print(f"[bold]{key}[/bold]")
        console.print(f"[dim]{value[:300]}{'...' if len(str(value)) > 300 else ''}[/dim]")
        console.print()
