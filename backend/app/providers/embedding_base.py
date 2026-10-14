"""Embedding provider abstraction.

Configured independently of the LLM provider (ADR-0007): BGE-M3 is small enough to run on
CPU, so retrieval can survive a GPU-host outage that takes generation down. Business code
depends only on this interface.
"""

from abc import ABC, abstractmethod

from .errors import EmbeddingError


class EmbeddingBatchMismatchError(EmbeddingError):
    """The endpoint returned a different number of vectors than texts sent.

    Raised rather than tolerated: the caller pairs vectors with chunks positionally, so a
    short or reordered batch would attach the wrong text to the wrong vector and degrade
    retrieval with no visible failure.
    """

    code = "EMBEDDING_BATCH_MISMATCH"


class EmbeddingDimensionError(EmbeddingError):
    """The endpoint returned vectors of the wrong width.

    Checked because the count check alone cannot catch it: a base_url serving a different
    model than EMBEDDING_MODEL names returns the right number of wrong-width vectors, which
    otherwise surfaces as a raw Postgres rejection after a whole embedding run.
    """

    code = "EMBEDDING_DIMENSION_MISMATCH"


class EmbeddingProvider(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        """Short identifier recorded on ingested documents."""

    @property
    @abstractmethod
    def model(self) -> str:
        """Model identifier, recorded per document so a model change is detectable."""

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Vector width, compared against the column width before ingestion starts."""

    @abstractmethod
    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch, one vector per input, in input order.

        Separate from embed_query because the two have different optimisation targets
        (throughput vs latency) and because some models require different instruction
        prefixes for corpus and query text — an asymmetry that belongs to the provider,
        not to its callers.
        """

    @abstractmethod
    async def embed_query(self, text: str) -> list[float]:
        """Embed a single search query."""

    async def health_check(self) -> bool:
        return True
