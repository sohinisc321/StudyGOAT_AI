"""Offline regression tests for signing key configuration and access tokens."""

import runpy
from datetime import datetime, timezone
from pathlib import Path

import dotenv
import jwt
import pytest

SECURITY_PATH = Path(__file__).resolve().parents[1] / "backend" / "core" / "security.py"
TEST_KEY = "test-only-signing-key" * 4
OTHER_TEST_KEY = "other-test-only-signing-key" * 4
TOKEN_TIME = datetime(2030, 1, 1, tzinfo=timezone.utc)
VALID_EXPIRATION = int(TOKEN_TIME.timestamp()) + 60


@pytest.fixture
def load_security(monkeypatch):
    # Ignore any developer .env and load just the security module, without a database.
    monkeypatch.setattr(dotenv, "load_dotenv", lambda: False)

    def load(key):
        if key is None:
            monkeypatch.delenv("SECRET_KEY", raising=False)
        else:
            monkeypatch.setenv("SECRET_KEY", key)
        return runpy.run_path(str(SECURITY_PATH))

    return load


@pytest.fixture
def decode_token(load_security, monkeypatch):
    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return TOKEN_TIME.astimezone(tz)

    monkeypatch.setattr(jwt.api_jwt, "datetime", FrozenDatetime)
    return load_security(TEST_KEY)["decode_access_token"]


@pytest.mark.parametrize(
    "key",
    [None, "", " " * 40, "too-short", " " * 40 + "too-short", "change-this-in-production-please"],
    ids=["missing", "blank", "whitespace", "short", "padded-short", "legacy-fallback"],
)
def test_rejects_invalid_signing_configuration(load_security, key):
    with pytest.raises(RuntimeError, match="Set SECRET_KEY") as error:
        load_security(key)

    if key and key.strip():
        assert key.strip() not in str(error.value)


def test_round_trip_preserves_existing_token_format(load_security):
    key = TEST_KEY + " "  # An explicit key keeps its exact signing bytes.
    security = load_security(key)
    token = security["create_access_token"](42)

    assert security["decode_access_token"](token) == 42
    payload = jwt.decode(token, key, algorithms=["HS256"])
    assert payload["sub"] == "42"
    assert payload["exp"] > datetime.now(timezone.utc).timestamp()


def test_key_change_invalidates_old_token(load_security):
    old_security = load_security(TEST_KEY)
    old_token = old_security["create_access_token"](42)
    new_security = load_security(OTHER_TEST_KEY)

    assert new_security["decode_access_token"](old_token) is None
    assert new_security["decode_access_token"](new_security["create_access_token"](42)) == 42


def test_rejects_wrong_algorithm_and_malformed_token(decode_token):
    token = jwt.encode({"sub": "1", "exp": VALID_EXPIRATION}, TEST_KEY, algorithm="HS384")

    assert decode_token(token) is None
    assert decode_token("invalid-token") is None


@pytest.mark.parametrize(
    "claims",
    [
        {"sub": "1"},
        {"exp": VALID_EXPIRATION},
        {"sub": "1", "exp": VALID_EXPIRATION - 60},
        {"sub": "1", "exp": []},
        {"sub": "1", "exp": str(VALID_EXPIRATION)},
    ],
    ids=["missing-exp", "missing-sub", "expired", "invalid-exp", "string-exp"],
)
def test_rejects_missing_or_invalid_claims(decode_token, claims):
    assert decode_token(jwt.encode(claims, TEST_KEY, algorithm="HS256")) is None


@pytest.mark.parametrize("subject", ["", "unknown", "0", "-1", " 1", "١", "9223372036854775808", 1])
def test_rejects_invalid_subjects(decode_token, subject):
    token = jwt.encode({"sub": subject, "exp": VALID_EXPIRATION}, TEST_KEY, algorithm="HS256")

    assert decode_token(token) is None


def test_accepts_largest_sqlite_user_id(decode_token):
    token = jwt.encode(
        {"sub": "9223372036854775807", "exp": VALID_EXPIRATION}, TEST_KEY, algorithm="HS256"
    )

    assert decode_token(token) == 9223372036854775807
