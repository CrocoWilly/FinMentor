"""Data access for learning profiles. Pure SQL; no business rules."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.learning_profile import LearningProfile


async def get(session: AsyncSession, user_id: uuid.UUID) -> LearningProfile | None:
    return await session.scalar(
        select(LearningProfile).where(LearningProfile.user_id == user_id)
    )


async def upsert(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    experience_level: str,
    learning_goal: str,
    preferred_style: str,
) -> LearningProfile:
    """Create the profile, or replace all three fields if one already exists.

    The UNIQUE(user_id) constraint is what turns this into "one profile per user": the
    conflict target is user_id, so a second write updates instead of inserting a duplicate.
    """
    stmt = (
        pg_insert(LearningProfile)
        .values(
            user_id=user_id,
            experience_level=experience_level,
            learning_goal=learning_goal,
            preferred_style=preferred_style,
        )
        .on_conflict_do_update(
            index_elements=["user_id"],
            set_={
                "experience_level": experience_level,
                "learning_goal": learning_goal,
                "preferred_style": preferred_style,
                "updated_at": func.now(),
            },
        )
        .returning(LearningProfile)
    )
    return (await session.scalars(stmt)).one()
