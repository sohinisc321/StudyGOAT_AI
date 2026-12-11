"""
backend/core/database.py — Database Engine & Session Management
================================================================

PURPOSE:
    Sets up the SQLAlchemy async engine and provides a session factory.
    Every database operation in the app goes through this file.

KEY CONCEPTS:

    Engine:
        The connection to the database file. Think of it as the phone line
        between your Python code and SQLite. Created once at startup.

    AsyncSession:
        A single "conversation" with the database. You open a session,
        run queries, then close it. Like opening and closing a file.
        Each API request gets its own session — they don't share.

    get_db() — the dependency:
        FastAPI has a "dependency injection" system. Any route that needs
        the database just declares `db: AsyncSession = Depends(get_db)`
        in its parameters, and FastAPI automatically calls get_db(),
        passes the session in, and closes it when the request is done.
        You never manually open or close sessions in route handlers.

DATABASE URL:
    SQLite stores everything in a single file: studygoat.db
    The "sqlite+aiosqlite:///" prefix tells SQLAlchemy to use the
    async aiosqlite driver instead of the default blocking one.

SWITCHING TO POSTGRESQL LATER:
    Change DATABASE_URL to:
        postgresql+asyncpg://user:password@localhost/studygoat
    Install asyncpg. Everything else stays the same.
"""

import os
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

# ─────────────────────────────────────────────────────────────────
# Database URL
# ─────────────────────────────────────────────────────────────────
# Points to a file called studygoat.db in the backend/ directory.
# Created automatically on first run — no setup needed.
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATABASE_URL = f"sqlite+aiosqlite:///{os.path.join(BASE_DIR, 'studygoat.db')}"

# ─────────────────────────────────────────────────────────────────
# Engine
# ─────────────────────────────────────────────────────────────────
# echo=False in production — set to True temporarily to see all SQL
# queries printed to the terminal (useful for debugging).
# check_same_thread=False is required for SQLite with async.
engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    hide_parameters=True,
    connect_args={"check_same_thread": False},
)

# ─────────────────────────────────────────────────────────────────
# Session Factory
# ─────────────────────────────────────────────────────────────────
# async_sessionmaker creates AsyncSession objects on demand.
# expire_on_commit=False means objects stay usable after a commit,
# which is important in async code where you might access them later.
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

# ─────────────────────────────────────────────────────────────────
# Base Model Class
# ─────────────────────────────────────────────────────────────────
# All database models (User, StudySession, etc.) inherit from this.
# It gives them the __tablename__ attribute and column mapping.
class Base(DeclarativeBase):
    pass

# ─────────────────────────────────────────────────────────────────
# FastAPI Dependency
# ─────────────────────────────────────────────────────────────────
async def get_db():
    """
    Yield a database session for a single request.

    Usage in any router:
        @router.get("/example")
        async def example(db: AsyncSession = Depends(get_db)):
            result = await db.execute(...)

    The 'async with' ensures the session is always closed, even if
    the route throws an exception.
    """
    async with AsyncSessionLocal() as session:
        yield session
