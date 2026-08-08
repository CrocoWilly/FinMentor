"""Learning profile: one per user, and get signals onboarding via NotFound."""

import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.auth.verifier import AuthenticatedUser
from app.db.models.learning_profile import LearningProfile
from app.db.session import async_session
from app.errors import NotFoundError
from app.service import profile_service, user_service


async def _make_user(user_id: uuid.UUID) -> None:
    async with async_session() as s:
        await user_service.upsert_from_auth(
            s, AuthenticatedUser(id=user_id, email=f"{user_id}@example.com")
        )
        await s.commit()


async def test_get_profile_missing_raises_not_found():
    user_id = uuid.uuid4()
    await _make_user(user_id)
    async with async_session() as s:
        with pytest.raises(NotFoundError):
            await profile_service.get_profile(s, user_id)


async def test_put_creates_then_replaces_a_single_row():
    user_id = uuid.uuid4()
    await _make_user(user_id)

    async with async_session() as s:
        await profile_service.put_profile(
            s,
            user_id,
            experience_level="beginner",
            learning_goal="personal_finance",
            preferred_style="real_life_examples",
        )
    async with async_session() as s:
        await profile_service.put_profile(
            s,
            user_id,
            experience_level="basic_knowledge",
            learning_goal="investment_basics",
            preferred_style="concise_bullets",
        )

    async with async_session() as s:
        count = await s.scalar(
            select(func.count()).select_from(LearningProfile).where(
                LearningProfile.user_id == user_id
            )
        )
        profile = await profile_service.get_profile(s, user_id)

    assert count == 1  # replaced, not duplicated
    assert profile.experience_level == "basic_knowledge"
    assert profile.learning_goal == "investment_basics"


async def test_unique_constraint_blocks_two_profiles_for_one_user():
    user_id = uuid.uuid4()
    await _make_user(user_id)
    async with async_session() as s:
        for _ in range(2):
            s.add(
                LearningProfile(
                    user_id=user_id,
                    experience_level="beginner",
                    learning_goal="personal_finance",
                    preferred_style="real_life_examples",
                )
            )
        with pytest.raises(IntegrityError):
            await s.commit()
