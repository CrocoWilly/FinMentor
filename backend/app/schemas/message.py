"""Request/response DTOs for messages."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    client_message_id: uuid.UUID


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    status: str
    retrieval_sources: list[dict] | None
    model_provider: str | None
    model_name: str | None
    time_to_first_token_ms: int | None
    total_latency_ms: int | None
    tokens_generated: int | None
    tokens_per_second: Decimal | None
    created_at: datetime


class MessageList(BaseModel):
    items: list[MessageResponse]
    next_cursor: str | None
