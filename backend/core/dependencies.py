"""
backend/core/dependencies.py — FastAPI Shared Dependencies
===========================================================

PURPOSE:
    Provides reusable FastAPI dependencies — primarily get_current_user(),
    which any protected route uses to identify who is making the request.

HOW PROTECTED ROUTES WORK:
    1. Client sends request with header: Authorization: Bearer <token>
    2. FastAPI calls get_current_user() automatically (via Depends)
    3. get_current_user() extracts the token, decodes it, loads the user
    4. If valid → the user object is passed into the route handler
    5. If invalid → 401 Unauthorized is returned before the route runs

USAGE IN ANY ROUTE:
    @router.get("/protected")
    async def protected_route(
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ):
        return {"message": f"Hello {current_user.email}"}

    If the token is missing or expired, FastAPI returns 401 automatically.
    The route handler only runs if auth succeeds.
"""

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from backend.core.database import get_db
from backend.core.security import decode_access_token
from backend.models.user import User

# HTTPBearer extracts the token from the "Authorization: Bearer <token>" header.
# auto_error=False means we handle missing tokens ourselves with a clear message.
bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Decode the JWT from the request header and return the User object.

    Raises HTTP 401 if:
    - No Authorization header is present
    - Token is expired or invalid
    - User account is missing or deactivated

    Args:
        credentials: Extracted automatically from Authorization header
        db:          Database session injected by FastAPI

    Returns:
        The authenticated User model instance.
    """
    # No token provided at all
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated. Please log in.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Decode the token — returns user_id or None
    user_id = decode_access_token(credentials.credentials)

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token is invalid or has expired. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Load the user from the database
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is unavailable.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user
