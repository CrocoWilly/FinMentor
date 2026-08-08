"""Data access for users. Pure SQL; no business rules (those live in the service layer)."""

import uuid

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.user import User


async def upsert(session: AsyncSession, *, id: uuid.UUID, email: str) -> None:
    """Insert the user, or update the email if the id already exists.

    ON CONFLICT makes this a single atomic statement, so two concurrent first requests
    from the same identity cannot race into a duplicate or an error — the second simply
    updates. created_at is left to the column default; updated_at is bumped explicitly
    because a bulk upsert does not trigger the ORM's onupdate.
    """
    stmt = (
        pg_insert(User)
        .values(id=id, email=email)
        .on_conflict_do_update(
            index_elements=["id"],
            set_={"email": email, "updated_at": func.now()},
        )
    )
    await session.execute(stmt)
