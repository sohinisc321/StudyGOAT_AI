import asyncio
from datetime import datetime, timezone
import sqlite3

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import URL
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests.test_api import PASSWORD, bearer


@pytest.fixture
def legacy_db(api_client, monkeypatch, tmp_path):
    from backend import main
    from backend.core import database
    from backend.core.security import create_access_token, hash_password

    path = tmp_path / "legacy.db"
    engine = create_async_engine(
        URL.create("sqlite+aiosqlite", database=str(path)), poolclass=NullPool
    )

    def seed(*emails):
        async def create_schema():
            async with engine.begin() as connection:
                await connection.run_sync(database.Base.metadata.create_all)

        asyncio.run(create_schema())
        with sqlite3.connect(path) as connection:
            connection.executemany(
                "INSERT INTO users (id, email, password_hash, created_at, is_active) VALUES (?, ?, ?, ?, 1)",
                [(i, email, hash_password(PASSWORD), datetime.now(timezone.utc).isoformat())
                 for i, email in enumerate(emails, 1)],
            )
            connection.execute(
                "INSERT INTO study_sessions (id, user_id, created_at, exam_topic, syllabus, hours_available, mood_input) "
                "VALUES (7, 1, ?, 'Algorithms', 'Arrays', '1', 'Synthetic')",
                (datetime.now(timezone.utc).isoformat(),),
            )

    def snapshot():
        with sqlite3.connect(path) as connection:
            return (
                connection.execute("SELECT id, email, password_hash FROM users ORDER BY id").fetchall(),
                connection.execute("SELECT id, user_id, exam_topic FROM study_sessions").fetchall(),
            )

    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(database, "AsyncSessionLocal", async_sessionmaker(engine, expire_on_commit=False))
    return main.app, seed, snapshot, create_access_token


def test_legacy_email_upgrade_keeps_account_sessions_and_existing_token(legacy_db):
    app, seed, snapshot, create_token = legacy_db
    seed("Alice@Example.com", "second@example.com")
    before_accounts, before_sessions = snapshot()
    old_headers = bearer({"access_token": create_token(1)})

    for _ in range(2):
        with TestClient(app) as client:
            identity = client.get("/auth/me", headers=old_headers)
            assert identity.status_code == 200 and identity.json()["email"] == "alice@example.com"
            result = client.post("/auth/login", json={"email": "ALICE@example.com", "password": PASSWORD})
            assert result.status_code == 200 and result.json()["user_id"] == 1
            sessions = client.get("/sessions/history", headers=bearer(result.json()))
            assert [record["id"] for record in sessions.json()["sessions"]] == [7]

    after_accounts, after_sessions = snapshot()
    assert after_accounts == [(1, "alice@example.com", before_accounts[0][2]), before_accounts[1]]
    assert after_sessions == before_sessions


def test_legacy_collisions_block_startup_before_changing_any_account(legacy_db):
    app, seed, snapshot, _ = legacy_db
    seed("WouldChange@Example.com", "Straße@Example.com", "STRASSE@example.com")
    before = snapshot()
    with pytest.raises(RuntimeError, match="share an email after normalization") as error:
        with TestClient(app):
            pytest.fail("Startup should have rejected conflicting identities.")

    assert "example.com" not in str(error.value).lower()
    assert snapshot() == before
