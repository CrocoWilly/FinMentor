import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

SOURCE_TYPES = ("pdf", "markdown")
PROCESSING_STATUSES = ("uploaded", "processing", "completed", "failed", "outdated")


class Document(Base, TimestampMixin):
    """One ingested source file."""

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    topic_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("topics.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    # 'pdf' | 'markdown' (design doc 5.3). Decides how a citation is rendered.
    source_type: Mapped[str] = mapped_column(String, nullable=False)
    source_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_name: Mapped[str] = mapped_column(Text, nullable=False)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str | None] = mapped_column(String, nullable=True)
    page_count: Mapped[int | None] = mapped_column(nullable=True)
    file_hash: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    content_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    version: Mapped[int] = mapped_column(nullable=False, default=1, server_default="1")
    processing_status: Mapped[str] = mapped_column(String, nullable=False)
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    parser_name: Mapped[str | None] = mapped_column(String, nullable=True)
    parser_version: Mapped[str | None] = mapped_column(String, nullable=True)
    # Recorded per document so a model change can be found and reindexed rather than
    # leaving two vector spaces mixed in one table (ADR-0007).
    embedding_model: Mapped[str | None] = mapped_column(String, nullable=True)
    embedding_version: Mapped[str | None] = mapped_column(String, nullable=True)
    embedding_dimension: Mapped[int | None] = mapped_column(nullable=True)
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("source_type IN ('pdf', 'markdown')", name="source_type"),
        CheckConstraint(
            "processing_status IN ('uploaded', 'processing', 'completed', 'failed', 'outdated')",
            name="processing_status",
        ),
        CheckConstraint("page_count IS NULL OR page_count >= 1", name="page_count"),
    )
