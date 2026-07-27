import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

TITLE_SOURCES = ("user", "generated", "fallback")


class Conversation(Base, TimestampMixin):
    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String, nullable=False)
    title_source: Mapped[str] = mapped_column(String, nullable=False)
    # Server-decided (API_SPEC 6.3); the client may not set these.
    model_provider: Mapped[str | None] = mapped_column(String, nullable=True)
    model_name: Mapped[str | None] = mapped_column(String, nullable=True)
    summary: Mapped[str | None] = mapped_column(String, nullable=True)
    # Soft delete: set a timestamp instead of removing the row; normal queries exclude it.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "title_source IN ('user', 'generated', 'fallback')",
            name="ck_conversation_title_source",
        ),
        # Partial index (design doc 5.7): covers exactly the list query — a user's
        # non-deleted conversations, newest first — and skips soft-deleted rows.
        Index(
            "ix_conversations_user_updated_active",
            "user_id",
            text("updated_at DESC"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )
