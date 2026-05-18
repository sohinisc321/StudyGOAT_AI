"""
agents/__init__.py
==================
Exports all four StudyGOAT agents so they can be imported cleanly:

    from agents import mood_agent, planner_agent, tutor_agent, progress_agent

This avoids deeply nested imports like:
    from agents.mood_agent import mood_agent
"""

from agents.mood_agent import mood_agent
from agents.planner_agent import planner_agent
from agents.tutor_agent import tutor_agent
from agents.progress_agent import progress_agent

__all__ = ["mood_agent", "planner_agent", "tutor_agent", "progress_agent"]
