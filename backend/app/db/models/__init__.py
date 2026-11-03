"""Import every model here so Base.metadata is complete for Alembic autogenerate."""

from app.db.base import Base
from app.db.models.conversation import Conversation
from app.db.models.document import Document
from app.db.models.document_chunk import DocumentChunk
from app.db.models.document_page import DocumentPage
from app.db.models.learning_profile import LearningProfile
from app.db.models.message import Message
from app.db.models.topic import Topic
from app.db.models.user import User

__all__ = [
    "Base",
    "Conversation",
    "Document",
    "DocumentChunk",
    "DocumentPage",
    "LearningProfile",
    "Message",
    "Topic",
    "User",
]
