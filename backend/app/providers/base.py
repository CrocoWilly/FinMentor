"""LLM provider abstraction.

Business code depends only on the `LLMProvider` interface, never on a concrete model
backend (Ollama, vLLM, a hosted endpoint, or the mock). This is dependency inversion:
the service layer states *what* it needs (stream tokens for these messages) and stays
ignorant of *how* it is produced. See ADR-0005.
"""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass


@dataclass(frozen=True)
class ChatMessage:
    """One turn in a conversation handed to the model. Immutable on purpose."""

    role: str  # "user" | "assistant" | "system"
    content: str


class LLMProvider(ABC):
    """Contract every model backend must satisfy."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Short identifier recorded on messages and emitted in SSE metadata."""

    @abstractmethod
    def stream_chat(
        self,
        messages: list[ChatMessage],
        *,
        model: str | None = None,
    ) -> AsyncIterator[str]:
        """Stream the response as text chunks ("tokens").

        Concrete implementations are async generators, so callers consume with
        `async for chunk in provider.stream_chat(...)`. Streaming (not a single string)
        is the contract because the whole product is built around token-by-token SSE.
        """

    async def health_check(self) -> bool:
        """Whether the backend is reachable. Overridden by real providers that ping an
        endpoint; the default suits always-available in-process providers like the mock.
        """
        return True
