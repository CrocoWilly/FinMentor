"""Provider-layer errors. stream_turn maps these to SSE error codes (API_SPEC §3)."""


class ProviderError(Exception):
    """Base for expected provider failures. `code` becomes the SSE error event's code."""

    code = "INTERNAL_ERROR"


class LLMUnavailableError(ProviderError):
    code = "LLM_UNAVAILABLE"


class LLMTimeoutError(ProviderError):
    code = "LLM_TIMEOUT"


class EmbeddingError(ProviderError):
    code = "EMBEDDING_ERROR"


class EmbeddingUnavailableError(EmbeddingError):
    code = "EMBEDDING_UNAVAILABLE"
