"""Import every model here so Base.metadata is complete for Alembic autogenerate."""

from app.db.base import Base
from app.db.models.conversation import Conversation
from app.db.models.learning_profile import LearningProfile
from app.db.models.message import Message
from app.db.models.topic import Topic
from app.db.models.user import User

__all__ = ["Base", "Conversation", "LearningProfile", "Message", "Topic", "User"]
