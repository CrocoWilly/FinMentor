import uuid
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

ROLES = ("user", "assistant", "system")
STATUSES = ("pending", "streaming", "completed", "failed", "cancelled")
TOPIC_SOURCES = ("rule", "llm", "user", "unknown")


class Message(Base, TimestampMixin):
    """Table only in Epic 2 — the read/write endpoints (SSE persistence) arrive in Epic 3.

    Built now so the conversation subsystem's cascades and the per-conversation
    idempotency constraint (design doc 5.6) are in place from the start.
    """

    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    client_message_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    role: Mapped[str] = mapped_column(String, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)

    # Topic classification (populated in later epics).
    topic_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("topics.id", ondelete="SET NULL"), nullable=True
    )
    topic_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    topic_source: Mapped[str | None] = mapped_column(String, nullable=True)

    # Citations, rebuilt on reload so refreshed pages keep their references (design doc 6.1).
    # none_as_null, because this column's three states are load-bearing: citations,
    # [] for a search that matched nothing, SQL NULL for one that never ran. Plain
    # JSONB passes Python None through as the JSON value `null`, which would give NULL
    # two spellings and hide half of them from `IS NULL`.
    retrieval_sources: Mapped[list[dict] | None] = mapped_column(
        JSONB(none_as_null=True), nullable=True
    )

    # Generation metrics (mirrors the SSE metadata event).
    model_provider: Mapped[str | None] = mapped_column(String, nullable=True)
    model_name: Mapped[str | None] = mapped_column(String, nullable=True)
    time_to_first_token_ms: Mapped[int | None] = mapped_column(nullable=True)
    total_latency_ms: Mapped[int | None] = mapped_column(nullable=True)
    tokens_generated: Mapped[int | None] = mapped_column(nullable=True)
    tokens_per_second: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)

    __table_args__ = (
        # Per-conversation idempotency (design doc 5.6): a retried client_message_id
        # within the same conversation cannot create a duplicate message.
        UniqueConstraint(
            "conversation_id", "client_message_id", name="uq_messages_conversation_client_msg"
        ),
        Index("ix_messages_conversation_created", "conversation_id", "created_at"),
        CheckConstraint("role IN ('user', 'assistant', 'system')", name="role"),
        CheckConstraint(
            "status IN ('pending', 'streaming', 'completed', 'failed', 'cancelled')",
            name="status",
        ),
        CheckConstraint(
            "topic_source IS NULL OR topic_source IN ('rule', 'llm', 'user', 'unknown')",
            name="topic_source",
        ),
    )
