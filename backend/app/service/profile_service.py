"""Learning-profile rules. One profile per user; get signals onboarding via 404."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.learning_profile import LearningProfile
from app.errors import NotFoundError
from app.repository import profile_repo


async def get_profile(session: AsyncSession, user_id: uuid.UUID) -> LearningProfile:
    """Return the user's profile, or raise NotFound — the frontend reads that 404 as
    "this user still needs onboarding" (design doc §7)."""
    profile = await profile_repo.get(session, user_id)
    if profile is None:
        raise NotFoundError("Learning profile not found.")
    return profile


async def put_profile(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    experience_level: str,
    learning_goal: str,
    preferred_style: str,
) -> LearningProfile:
    """Create or replace the profile (onboarding submit and later edits use this)."""
    profile = await profile_repo.upsert(
        session,
        user_id=user_id,
        experience_level=experience_level,
        learning_goal=learning_goal,
        preferred_style=preferred_style,
    )
    await session.commit()
    return profile
