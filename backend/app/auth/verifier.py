"""Auth verification abstraction.

The backend is a resource server: it trusts nothing from the client except a token whose
signature it can verify, and derives identity from that token alone (ADR-0003). Business
code depends only on `AuthVerifier`; concrete verifiers differ by config, mirroring the
LLM provider seam. This is what lets tests run against a `FakeVerifier` with no network.
"""

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.errors import UnauthorizedError


@dataclass(frozen=True)
class AuthenticatedUser:
    """The verified identity carried by a request. `id` is the token `sub`."""

    id: uuid.UUID
    email: str


class AuthVerifier(ABC):
    @abstractmethod
    def verify(self, token: str) -> AuthenticatedUser:
        """Return the identity for a valid token, or raise UnauthorizedError."""


def user_from_claims(claims: dict) -> AuthenticatedUser:
    """Extract identity from verified JWT claims. Raises if required claims are missing or
    malformed — a token that verified but lacks a usable subject is still unusable."""
    sub = claims.get("sub")
    email = claims.get("email")
    if not sub or not email:
        raise UnauthorizedError("Token is missing required claims.")
    try:
        user_id = uuid.UUID(str(sub))
    except ValueError as exc:
        raise UnauthorizedError("Token subject is not a valid id.") from exc
    return AuthenticatedUser(id=user_id, email=str(email))
