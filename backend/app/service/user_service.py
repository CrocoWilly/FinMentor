"""User provisioning. Thin today, but it is the layer boundary: routes and dependencies
call the service, never the repository directly, so business rules have one home to grow in.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.verifier import AuthenticatedUser
from app.repository import user_repo


async def upsert_from_auth(session: AsyncSession, user: AuthenticatedUser) -> None:
    """Ensure a users row exists for a verified identity (ADR-0003). Idempotent."""
    await user_repo.upsert(session, id=user.id, email=user.email)
