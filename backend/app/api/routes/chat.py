"""Chat streaming endpoint.

Foundation slice of API_SPEC §7: proves the streaming machinery end to end with the mock
provider, without auth or persistence (those arrive in Epic 2/3, when this evolves into
POST /api/conversations/{id}/messages). The route only serialises the service's domain
events into SSE frames — no business logic here.
"""

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.providers.base import ChatMessage
from app.service.chat import stream_chat_events
from app.sse import format_sse

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


@router.post("/stream")
async def stream(request: Request, body: ChatRequest) -> StreamingResponse:
    provider = request.app.state.llm_provider
    messages = [ChatMessage(role="user", content=body.content)]

    async def event_source():
        try:
            async for name, data in stream_chat_events(provider, messages):
                # Stop generating if the client went away (browser closed / user cancelled).
                # Epic 3 will additionally mark the assistant message "cancelled" here.
                if await request.is_disconnected():
                    break
                yield format_sse(name, data)
        except Exception:
            # Never leak internals to the client (API_SPEC §12.6). Epic 3 marks the
            # assistant message "failed" and preserves the user message.
            yield format_sse(
                "error",
                {"code": "INTERNAL_ERROR", "message": "The model failed to respond."},
            )

    return StreamingResponse(
        event_source(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            # Tell nginx/proxies not to buffer, or tokens arrive in one lump, not streamed.
            "X-Accel-Buffering": "no",
        },
    )
