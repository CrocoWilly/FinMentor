"""users provisioning is idempotent: a returning student never creates a duplicate row."""

import uuid

from sqlalchemy import func, select

from app.auth.verifier import AuthenticatedUser
from app.db.models.user import User
from app.db.session import async_session
from app.service import user_service


async def test_upsert_is_idempotent():
    uid = uuid.uuid4()
    user = AuthenticatedUser(id=uid, email="student@example.com")

    for _ in range(3):
        async with async_session() as s:
            await user_service.upsert_from_auth(s, user)
            await s.commit()

    async with async_session() as s:
        count = await s.scalar(select(func.count()).select_from(User).where(User.id == uid))
    assert count == 1


async def test_upsert_updates_email_on_conflict():
    uid = uuid.uuid4()

    async with async_session() as s:
        await user_service.upsert_from_auth(s, AuthenticatedUser(id=uid, email="old@example.com"))
        await s.commit()
    async with async_session() as s:
        await user_service.upsert_from_auth(s, AuthenticatedUser(id=uid, email="new@example.com"))
        await s.commit()

    async with async_session() as s:
        email = await s.scalar(select(User.email).where(User.id == uid))
    assert email == "new@example.com"
