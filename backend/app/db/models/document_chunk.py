import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

# BGE-M3 (ADR-0007). Fixed at DDL time: changing it means a migration plus a reindex,
# never a silent swap.
EMBEDDING_DIM = 1024
CHUNK_TYPES = ("text", "table")


class DocumentChunk(Base):
    """One retrievable unit.

    A chunk may span several pages (ADR-0013), so it carries a page range rather than a
    foreign key to one page, and citations render that range.
    """

    __tablename__ = "document_chunks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    sequence_index: Mapped[int] = mapped_column(nullable=False)
    chunk_type: Mapped[str] = mapped_column(String, nullable=False, server_default="text")
    # Denormalised: citations are on the retrieval hot path and should not need a join.
    page_start: Mapped[int | None] = mapped_column(nullable=True)
    page_end: Mapped[int | None] = mapped_column(nullable=True)
    # The citation handle for Markdown sources, which have no page numbers.
    section_title: Mapped[str | None] = mapped_column(Text, nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int | None] = mapped_column(nullable=True)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String, nullable=False)
    embedding_version: Mapped[str | None] = mapped_column(String, nullable=True)
    # `metadata` is taken by SQLAlchemy's declarative API (Base.metadata), so the attribute
    # is renamed while the column keeps the name the schema spec gives it.
    chunk_metadata: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("document_id", "sequence_index", name="uq_document_chunks_document_seq"),
        CheckConstraint("chunk_type IN ('text', 'table')", name="chunk_type"),
        CheckConstraint(
            "page_start IS NULL OR page_end IS NULL OR page_end >= page_start",
            name="page_range",
        ),
        Index("ix_document_chunks_document_id", "document_id"),
    )
