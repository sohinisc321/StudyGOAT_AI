"""
models/__init__.py
==================
Importing all models here ensures SQLAlchemy's metadata knows about
every table. This is required for two things:

1. create_all() — creates all tables on first startup
2. Alembic migrations — detects schema changes when you run
   `alembic revision --autogenerate`

If you add a new model file, import it here.
"""

from backend.models.user import User
from backend.models.session import StudySession

__all__ = ["User", "StudySession"]
