"""conversation_repo title/updated_at helpers used by the chat turn."""

import uuid

from sqlalchemy import select

from app.db.models.conversation import Conversation
from app.db.session import async_session
from app.repository import conversation_repo, user_repo


async def _conversation(title_source: str) -> uuid.UUID:
    uid = uuid.uuid4()
    async with async_session() as s:
        await user_repo.upsert(s, id=uid, email=f"{uid}@example.com")
        conv = await conversation_repo.create(
            s, user_id=uid, title="新對話", title_source=title_source
        )
        await s.commit()
        return conv.id


async def test_update_title():
    conv_id = await _conversation("fallback")
    async with async_session() as s:
        await conversation_repo.update_title(
            s, conversation_id=conv_id, title="什麼是 ETF?", title_source="generated"
        )
        await s.commit()
    async with async_session() as s:
        conv = await s.scalar(select(Conversation).where(Conversation.id == conv_id))
    assert conv.title == "什麼是 ETF?"
    assert conv.title_source == "generated"
