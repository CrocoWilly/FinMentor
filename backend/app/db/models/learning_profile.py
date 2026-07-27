import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

EXPERIENCE_LEVELS = ("beginner", "basic_knowledge", "completed_finance_course")
LEARNING_GOALS = ("personal_finance", "investment_basics", "financial_products", "financial_news")
PREFERRED_STYLES = ("real_life_examples", "concise_bullets", "mathematical_explanation")


def _in(column: str, values: tuple[str, ...]) -> str:
    joined = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({joined})"


class LearningProfile(Base, TimestampMixin):
    __tablename__ = "learning_profiles"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    experience_level: Mapped[str] = mapped_column(String, nullable=False)
    learning_goal: Mapped[str] = mapped_column(String, nullable=False)
    preferred_style: Mapped[str] = mapped_column(String, nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", name="uq_learning_profiles_user_id"),
        CheckConstraint(_in("experience_level", EXPERIENCE_LEVELS), name="ck_profile_experience"),
        CheckConstraint(_in("learning_goal", LEARNING_GOALS), name="ck_profile_goal"),
        CheckConstraint(_in("preferred_style", PREFERRED_STYLES), name="ck_profile_style"),
    )
