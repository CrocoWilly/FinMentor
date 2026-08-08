"""Request/response DTOs for the learning profile.

The API's promised shape, kept separate from the ORM model. Literal types are the type
contract: a value outside the allowed set is rejected as a 422 before any handler runs,
and the same string sets are the single source the frontend's Zod enums mirror.
"""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

ExperienceLevel = Literal["beginner", "basic_knowledge", "completed_finance_course"]
LearningGoal = Literal[
    "personal_finance", "investment_basics", "financial_products", "financial_news"
]
PreferredStyle = Literal["real_life_examples", "concise_bullets", "mathematical_explanation"]


class ProfileUpdate(BaseModel):
    """Body of PUT /api/learning/profile — all three answers, set together."""

    experience_level: ExperienceLevel
    learning_goal: LearningGoal
    preferred_style: PreferredStyle


class ProfileResponse(BaseModel):
    # from_attributes lets FastAPI build this straight from the ORM object's attributes.
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    experience_level: str
    learning_goal: str
    preferred_style: str
    created_at: datetime
    updated_at: datetime
