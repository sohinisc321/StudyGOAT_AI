"""
config.py — Centralized configuration for StudyGOAT AI
=======================================================

All magic strings, model settings, and retry parameters live here.
Changing the model or retry strategy only requires edits in this one file.

Usage:
    from config import MODEL_NAME, get_retry_config
"""

import logging
import os
from dotenv import load_dotenv
from google.genai import types

# ─────────────────────────────────────────────────────────────────
# Load environment variables from .env file
# ─────────────────────────────────────────────────────────────────
# load_dotenv() reads the .env file in the project root and injects
# its key=value pairs into os.environ, making GOOGLE_API_KEY available.
load_dotenv()

# ─────────────────────────────────────────────────────────────────
# Provider credentials and logging privacy
# ─────────────────────────────────────────────────────────────────
def has_gemini_credentials() -> bool:
    key = os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY", "")
    return bool(key.strip() and key.strip() != "PASTE_YOUR_KEY_HERE")


def configure_api_adk_privacy() -> None:
    # SDK diagnostic messages can include request bodies and provider error payloads.
    for namespace in ("google_adk", "google_genai"):
        logging.getLogger(namespace).setLevel(logging.CRITICAL + 1)
    os.environ["ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS"] = "false"
    os.environ["OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT"] = ""

# ─────────────────────────────────────────────────────────────────
# Model Configuration
# ─────────────────────────────────────────────────────────────────
# Gemini 2.5 Flash Lite: fast, cost-efficient, good for multi-step pipelines.
# Change this string to swap all agents to a different model at once.
MODEL_NAME = "gemini-2.5-flash-lite"

# ─────────────────────────────────────────────────────────────────
# Retry Configuration
# ─────────────────────────────────────────────────────────────────
# The Gemini API can occasionally return 429 (rate limit) or 5xx errors,
# especially during multi-agent runs that fire many requests quickly.
# HttpRetryOptions handles automatic retries with exponential backoff.
#
# Parameters:
#   attempts    — max number of retry attempts before giving up
#   exp_base    — base for exponential backoff (delay = initial_delay * exp_base^n)
#   initial_delay — seconds to wait before first retry
#   http_status_codes — which HTTP error codes trigger a retry
def get_retry_config() -> types.HttpRetryOptions:
    """Returns retry settings for all Gemini model calls."""
    return types.HttpRetryOptions(
        attempts=5,
        exp_base=7,
        initial_delay=1,
        http_status_codes=[429, 500, 503, 504],
    )

# ─────────────────────────────────────────────────────────────────
# Session / State Keys
# ─────────────────────────────────────────────────────────────────
# These constants match the output_key values on each agent.
# Using constants prevents typos when referencing state in multiple files.
SESSION_KEY_MOOD     = "mood_summary"
SESSION_KEY_PLAN     = "study_plan"
SESSION_KEY_TUTOR    = "tutoring_block"
SESSION_KEY_TOMORROW = "tomorrow_plan"
SESSION_KEY_TOPIC_CATALOG = "topic_catalog"
SESSION_KEY_AVAILABLE_HOURS = "available_hours"
SESSION_KEY_TUTOR_TOPICS = "tutor_topics"
MAX_STAGE_OUTPUT_CHARS = 20_000
