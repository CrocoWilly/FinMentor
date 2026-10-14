"""Message endpoints (API_SPEC §7). POST streams a turn; GET loads history.

The POST does the prepare step first (ownership 404 / duplicate 409 as normal JSON), then
returns an SSE stream — so error status codes are set before the stream body starts.
"""

import uuid

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, SessionDep
from app.schemas.message import MessageList, MessageResponse, SendMessageRequest
from app.service import message_service
from app.service.retrieval_service import RetrievalService
from app.sse import format_sse

router = APIRouter(prefix="/api/conversations/{conversation_id}/messages", tags=["messages"])


@router.post("")
async def send_message(
    conversation_id: uuid.UUID,
    body: SendMessageRequest,
    request: Request,
    current_user: CurrentUser,
    session: SessionDep,
) -> StreamingResponse:
    # Wiring only — constructing a service is not business logic. The service layer still
    # owns every decision about what to retrieve and whether to use it.
    retrieval_service = RetrievalService(
        session,
        request.app.state.embedding_provider,
        settings=request.app.state.settings,
    )
    # Raises ConversationNotFoundError (404) or DuplicateMessageError (409) before streaming.
    prepared = await message_service.prepare_turn(
        session,
        conversation_id=conversation_id,
        user_id=current_user.id,
        content=body.content,
        client_message_id=body.client_message_id,
        retrieval_service=retrieval_service,
    )
    provider = request.app.state.llm_provider

    async def event_source():
        async for name, data in message_service.stream_turn(
            session, provider, prepared, is_disconnected=request.is_disconnected
        ):
            yield format_sse(name, data)

    return StreamingResponse(
        event_source(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("", response_model=MessageList)
async def list_messages(
    conversation_id: uuid.UUID,
    current_user: CurrentUser,
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = Query(default=None),
) -> MessageList:
    items, next_cursor = await message_service.list_messages(
        session,
        conversation_id=conversation_id,
        user_id=current_user.id,
        limit=limit,
        cursor=cursor,
    )
    return MessageList(
        items=[MessageResponse.model_validate(m) for m in items], next_cursor=next_cursor
    )
