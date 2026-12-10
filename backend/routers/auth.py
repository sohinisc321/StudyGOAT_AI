"""
backend/routers/auth.py — Authentication Endpoints
====================================================

ENDPOINTS:
    POST /auth/register   Create a new account
    POST /auth/login      Log in, receive a JWT token
    GET  /auth/me         Get the current user's profile (protected)

HOW AUTH FLOW WORKS END TO END:
    1. User fills the register form → POST /auth/register
       → password is hashed, user saved to DB, JWT returned

    2. User fills the login form → POST /auth/login
       → password verified against hash, JWT returned

    3. Client stores the JWT (in memory or localStorage)

    4. Every subsequent request includes the header:
       Authorization: Bearer <token>

    5. Protected routes use Depends(get_current_user) to verify
       the token and load the user automatically
"""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from backend.core.database import get_db
from backend.core.security import hash_password, verify_password, create_access_token
from backend.core.dependencies import get_current_user
from backend.models.user import User
from backend.schemas.auth import (
    RegisterRequest,
    LoginRequest,
    TokenResponse,
    UserResponse,
)

class AuthRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request):
            try:
                return await handler(request)
            except RequestValidationError as exc:
                # The default validation response can include the submitted password or body.
                errors = [
                    {key: error[key] for key in ("loc", "msg", "type")}
                    for error in exc.errors()
                ]
                raise HTTPException(status_code=422, detail=errors) from None

        return handle


router = APIRouter(prefix="/auth", tags=["Authentication"], route_class=AuthRoute)


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
async def register(
    body: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """
    Create a new account.

    - Rejects duplicate emails with a clear error
    - Hashes the password before storing
    - Returns a JWT so the user is immediately logged in
    """
    # Create the user with a hashed password
    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
        full_name=body.full_name,
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing_id = await db.scalar(select(User.id).where(User.email == body.email))
        if existing_id is None:
            raise
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from None
    await db.refresh(user)  # Loads the auto-generated id and created_at

    # Return a JWT so the user is logged in immediately after registering
    token = create_access_token(user.id)
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Log in with email and password",
)
async def login(
    body: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """
    Log in with email and password.

    Returns a JWT token on success.
    Returns 401 for both "email not found" and "wrong password"
    — intentionally vague to prevent user enumeration attacks.
    """
    # Load user by email
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()

    # Verify password — same error for both "not found" and "wrong password"
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated.",
        )

    token = create_access_token(user.id)
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
    )


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get the current user's profile",
)
async def get_me(
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    """
    Returns the profile of the currently logged-in user.
    Protected — requires a valid JWT in the Authorization header.
    Used by the frontend to show the user's name and verify the session.
    """
    return UserResponse.model_validate(current_user)
