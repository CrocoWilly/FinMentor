"""Request/response DTOs for conversations."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ConversationCreate(BaseModel):
    """Body of POST /api/conversations. Only the title is accepted; the server decides the
    model (API_SPEC §6.3), so model_provider/model_name are deliberately absent here."""

    title: str | None = Field(default=None, max_length=200)


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    title_source: str
    model_provider: str | None
    model_name: str | None
    created_at: datetime
    updated_at: datetime


class ConversationList(BaseModel):
    """One page plus the token for the next (null on the last page), per API_SPEC §4."""

    items: list[ConversationResponse]
    next_cursor: str | None
