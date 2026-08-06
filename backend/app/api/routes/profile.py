"""Learning profile endpoints (API_SPEC §5, refined to GET + PUT).

Handlers only parse input, call the service, and shape output — no business logic
(CLAUDE.md). current_user comes from the verified token via the dependency, never the body.
"""

from fastapi import APIRouter

from app.api.deps import CurrentUser, SessionDep
from app.schemas.profile import ProfileResponse, ProfileUpdate
from app.service import profile_service

router = APIRouter(prefix="/api/learning", tags=["learning"])


@router.get("/profile", response_model=ProfileResponse)
async def get_profile(current_user: CurrentUser, session: SessionDep) -> ProfileResponse:
    profile = await profile_service.get_profile(session, current_user.id)
    return ProfileResponse.model_validate(profile)


@router.put("/profile", response_model=ProfileResponse)
async def put_profile(
    body: ProfileUpdate, current_user: CurrentUser, session: SessionDep
) -> ProfileResponse:
    profile = await profile_service.put_profile(
        session,
        current_user.id,
        experience_level=body.experience_level,
        learning_goal=body.learning_goal,
        preferred_style=body.preferred_style,
    )
    return ProfileResponse.model_validate(profile)
