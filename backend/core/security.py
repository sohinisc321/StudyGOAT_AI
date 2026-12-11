import os
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from dotenv import load_dotenv

load_dotenv()

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7
MAX_USER_ID = 2**63 - 1  # SQLite's signed INTEGER limit.
BCRYPT_MAX_PASSWORD_BYTES = 72


def _load_signing_key() -> str:
    key = os.environ.get("SECRET_KEY", "")
    trimmed_key = key.strip()
    if (
        len(trimmed_key.encode("utf-8")) < 32
        or trimmed_key == "change-this-in-production-please"
    ):
        raise RuntimeError(
            "Set SECRET_KEY using at least 32 random bytes. "
            "A blank value or the legacy fallback is invalid."
        )
    # Preserve the exact signing bytes for previously configured keys.
    return key


SECRET_KEY = _load_signing_key()


def hash_password(password: str) -> str:
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > BCRYPT_MAX_PASSWORD_BYTES:
        raise ValueError("Password must be at most 72 bytes when encoded as UTF-8.")
    return bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    # Older registrations could exceed bcrypt's limit and were hashed using this prefix.
    password_bytes = plain_password.encode("utf-8")[:BCRYPT_MAX_PASSWORD_BYTES]
    try:
        return bcrypt.checkpw(password_bytes, hashed_password.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode({"sub": str(user_id), "exp": expire}, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> int | None:
    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
    except (jwt.InvalidTokenError, TypeError, ValueError, OverflowError):
        return None

    if type(payload["exp"]) is not int:
        return None

    subject = payload["sub"]
    if not (subject.isascii() and subject.isdecimal() and len(subject) <= 19):
        return None

    user_id = int(subject)
    return user_id if 1 <= user_id <= MAX_USER_ID else None
