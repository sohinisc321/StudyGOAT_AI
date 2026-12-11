"""Canonical account identities and the V1.6 SQLite data upgrade."""

from unicodedata import normalize

from sqlalchemy import bindparam, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from backend.models.user import User


def canonical_email(value: str) -> str:
    return normalize("NFC", value.strip().casefold())


async def normalize_existing_user_emails(connection: AsyncConnection) -> None:
    users = User.__table__
    seen = set()
    changes = []
    async with connection.stream(select(users.c.id, users.c.email)) as rows:
        async for user_id, email in rows:
            canonical = canonical_email(email)
            if canonical in seen:
                raise RuntimeError(
                    "Existing accounts share an email after normalization. "
                    "Back up SQLite and resolve the account identities before startup."
                )
            seen.add(canonical)
            if canonical != email:
                changes.append({"account_id": user_id, "canonical_email": canonical})

    if changes:
        await connection.execute(
            update(users).where(users.c.id == bindparam("account_id"))
            .values(email=bindparam("canonical_email")),
            changes,
        )
