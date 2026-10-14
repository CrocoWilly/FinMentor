import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

PAGE_STATUSES = ("pending", "completed", "failed")


class DocumentPage(Base, TimestampMixin):
    """One page of a PDF. `raw_text` is kept so re-chunking never re-parses the PDF —
    which matters because tuning the chunking strategy is the next epic's work."""

    __tablename__ = "document_pages"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    page_number: Mapped[int] = mapped_column(nullable=False)
    raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    processing_status: Mapped[str] = mapped_column(String, nullable=False)

    __table_args__ = (
        UniqueConstraint("document_id", "page_number", name="uq_document_pages_document_page"),
        CheckConstraint("page_number >= 1", name="page_number"),
        CheckConstraint(
            "processing_status IN ('pending', 'completed', 'failed')", name="processing_status"
        ),
    )
