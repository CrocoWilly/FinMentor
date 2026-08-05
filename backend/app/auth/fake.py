"""Deterministic verifier for tests and offline development.

Tokens are signed and verified with a local shared secret (HS256), so a test can mint a
"valid" token without Supabase, a network call, or non-determinism — the same role the
MockProvider plays for the model. Never selected in production (see factory).
"""

import jwt

from app.auth.verifier import AuthenticatedUser, AuthVerifier, user_from_claims
from app.errors import UnauthorizedError


class FakeVerifier(AuthVerifier):
    def __init__(self, secret: str, audience: str = "authenticated") -> None:
        self._secret = secret
        self._audience = audience

    def verify(self, token: str) -> AuthenticatedUser:
        try:
            claims = jwt.decode(
                token,
                self._secret,
                algorithms=["HS256"],
                audience=self._audience,
            )
        except jwt.PyJWTError as exc:
            raise UnauthorizedError("Invalid or expired token.") from exc
        return user_from_claims(claims)
