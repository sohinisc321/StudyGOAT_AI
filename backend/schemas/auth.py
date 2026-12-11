"""
backend/schemas/auth.py — Auth Request & Response Schemas
===========================================================

PURPOSE:
    Pydantic models that define the exact shape of data coming INTO
    and going OUT OF the auth endpoints.

WHY SCHEMAS SEPARATE FROM MODELS?
    Database models (models/user.py) define how data is stored.
    Schemas define how data moves over the API.

    They are intentionally different:
    - The DB model has password_hash — schemas NEVER expose this
    - RegisterRequest has password (plain) — DB model never stores this
    - UserResponse has only safe fields to send to the client

VALIDATION:
    Pydantic validates automatically. If a client sends:
        {"email": "not-an-email", "password": "x"}
    FastAPI returns a 422 error with a clear message before your
    code even runs. No manual validation needed.

SCHEMAS IN THIS FILE:
    RegisterRequest  → POST /auth/register  (client → server)
    LoginRequest     → POST /auth/login     (client → server)
    TokenResponse    → response from both   (server → client)
    UserResponse     → GET /auth/me         (server → client)
"""

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, StringConstraints, field_validator

from backend.core.email_identity import canonical_email
from backend.core.security import BCRYPT_MAX_PASSWORD_BYTES


# ─────────────────────────────────────────────────────────────────
# Inbound schemas (client → server)
# ─────────────────────────────────────────────────────────────────

AccountEmail = Annotated[EmailStr, AfterValidator(canonical_email)]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]
MAX_LOGIN_PASSWORD_BYTES = 4096


class RegisterRequest(BaseModel):
    """Body for POST /auth/register"""
    email: AccountEmail
    password: str
    full_name: FullName | None = None

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters.")
        if len(v.encode("utf-8")) > BCRYPT_MAX_PASSWORD_BYTES:
            raise ValueError("Password must be at most 72 bytes when encoded as UTF-8.")
        return v


class LoginRequest(BaseModel):
    """Body for POST /auth/login"""
    email: AccountEmail
    password: str

    @field_validator("password")
    @classmethod
    def validate_password_size(cls, value: str) -> str:
        if len(value.encode("utf-8")) > MAX_LOGIN_PASSWORD_BYTES:
            raise ValueError(f"Password must be at most {MAX_LOGIN_PASSWORD_BYTES} bytes when encoded as UTF-8.")
        return value


# ─────────────────────────────────────────────────────────────────
# Outbound schemas (server → client)
# ─────────────────────────────────────────────────────────────────

class TokenResponse(BaseModel):
    """
    Returned after successful register or login.
    The client stores this token and sends it with every future request
    in the Authorization: Bearer <token> header.
    """
    access_token: str
    token_type: str = "bearer"
    user_id: int
    email: str
    full_name: str | None


class UserResponse(BaseModel):
    """
    Safe representation of a user — returned by GET /auth/me.
    password_hash is intentionally excluded.
    """
    id: int
    email: str
    full_name: str | None
    created_at: datetime

    # model_config tells Pydantic to read data from SQLAlchemy model
    # attributes (ORM mode) instead of requiring a plain dict.
    model_config = {"from_attributes": True}
