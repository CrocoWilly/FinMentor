"""Shared FastAPI dependencies.

get_current_user is the single entry point for identity and ownership (ADR-0003/0010):
every protected route declares it, so the "verify token -> provision user -> hand back a
trusted id" sequence happens in exactly one place, and current_user_id can only ever come
from a verified token — never from the request body (API_SPEC §12.4).
"""

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.verifier import AuthenticatedUser, AuthVerifier
from app.db.session import get_session
from app.errors import UnauthorizedError
from app.service import user_service

SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def get_current_user(request: Request, session: SessionDep) -> AuthenticatedUser:
    header = request.headers.get("Authorization")
    if not header or not header.startswith("Bearer "):
        raise UnauthorizedError("Missing bearer token.")
    token = header.removeprefix("Bearer ").strip()

    verifier: AuthVerifier = request.app.state.auth_verifier
    user = verifier.verify(token)  # raises UnauthorizedError on a bad token

    # First authenticated request from this identity provisions the row (idempotent after).
    await user_service.upsert_from_auth(session, user)
    await session.commit()
    return user


CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]
