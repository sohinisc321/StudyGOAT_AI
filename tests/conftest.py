import os

import pytest


def pytest_addoption(parser):
    parser.addoption(
        "--run-live-gemini",
        action="store_true",
        help="Run tests that send requests to Gemini and may consume API quota.",
    )


def pytest_collection_modifyitems(config, items):
    if config.getoption("--run-live-gemini"):
        return

    skip_live = pytest.mark.skip(reason="requires --run-live-gemini and GOOGLE_API_KEY")
    for item in items:
        if item.get_closest_marker("live_gemini"):
            item.add_marker(skip_live)


@pytest.fixture
def live_gemini(request, monkeypatch):
    # Also guard at execution time in case a test uses this fixture without the marker.
    if not request.config.getoption("--run-live-gemini"):
        pytest.skip("requires --run-live-gemini")

    key = os.environ.get("GOOGLE_API_KEY", "").strip()
    if not key or key == "PASTE_YOUR_KEY_HERE":
        pytest.fail("Export GOOGLE_API_KEY to run the live Gemini tests.", pytrace=False)

    monkeypatch.setenv("GOOGLE_API_KEY", key)
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    monkeypatch.setenv("GOOGLE_GENAI_USE_ENTERPRISE", "false")
    monkeypatch.delenv("GOOGLE_GENAI_USE_VERTEXAI", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


@pytest.fixture
def api_client(monkeypatch, tmp_path):
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setenv("GOOGLE_GENAI_USE_ENTERPRISE", "false")
    monkeypatch.delenv("GOOGLE_GENAI_USE_VERTEXAI", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)
    monkeypatch.setenv("OTEL_SDK_DISABLED", "true")
    monkeypatch.setenv("ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS", "true")
    monkeypatch.setenv("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "SPAN_AND_EVENT")
    monkeypatch.setenv("SECRET_KEY", "offline-test-signing-key-" * 2)

    from fastapi.testclient import TestClient
    from google.adk.models.google_llm import Gemini
    from sqlalchemy import URL
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    def block_gemini(*args, **kwargs):
        pytest.fail("Offline API tests must stub Gemini before invoking generation.")

    monkeypatch.setattr(Gemini, "generate_content_async", block_gemini)

    from backend import main
    from backend.core import database

    url = URL.create("sqlite+aiosqlite", database=str(tmp_path / "studygoat.db"))
    engine = create_async_engine(url)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(
        database, "AsyncSessionLocal", async_sessionmaker(engine, expire_on_commit=False)
    )

    with TestClient(main.app) as client:
        try:
            yield client
        finally:
            client.portal.call(engine.dispose)
