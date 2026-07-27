"""Declarative base and shared column mixins for all ORM models.

Every model inherits from Base, so Base.metadata collects the full schema. Alembic
reads that metadata to autogenerate migrations, so importing every model (see
app/db/models/__init__.py) before running Alembic is what makes the schema complete.
"""

from datetime import datetime

from sqlalchemy import DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    """created_at / updated_at, filled by the database clock (UTC via TIMESTAMPTZ)."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
