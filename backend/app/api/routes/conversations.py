"""Conversation CRUD (API_SPEC §6). Thin handlers; ownership is enforced in the service."""

import uuid

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, SessionDep
from app.schemas.conversation import (
    ConversationCreate,
    ConversationList,
    ConversationResponse,
)
from app.service import conversation_service

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


@router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    body: ConversationCreate, current_user: CurrentUser, session: SessionDep
) -> ConversationResponse:
    conversation = await conversation_service.create_conversation(
        session, current_user.id, body.title
    )
    return ConversationResponse.model_validate(conversation)


@router.get("", response_model=ConversationList)
async def list_conversations(
    current_user: CurrentUser,
    session: SessionDep,
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = Query(default=None),
) -> ConversationList:
    items, next_cursor = await conversation_service.list_conversations(
        session, current_user.id, limit=limit, cursor=cursor
    )
    return ConversationList(
        items=[ConversationResponse.model_validate(c) for c in items],
        next_cursor=next_cursor,
    )


@router.get("/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(
    conversation_id: uuid.UUID, current_user: CurrentUser, session: SessionDep
) -> ConversationResponse:
    conversation = await conversation_service.get_conversation(
        session, current_user.id, conversation_id
    )
    return ConversationResponse.model_validate(conversation)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: uuid.UUID, current_user: CurrentUser, session: SessionDep
) -> Response:
    await conversation_service.delete_conversation(session, current_user.id, conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
