"""Verifies real Supabase-issued access tokens.

Supabase signs access tokens with asymmetric keys and publishes the public keys at a JWKS
endpoint; we fetch the matching public key by the token's `kid` and verify the signature,
issuer, audience, and expiry. PyJWKClient caches keys, so this is not a per-request fetch.

Assumes the project uses asymmetric (JWKS) signing keys, Supabase's current default. A
project still on the legacy shared HS256 secret would instead verify with that secret —
a small, isolated change to this class only; nothing else in the codebase would move.
"""

import jwt
from jwt import PyJWKClient

from app.auth.verifier import AuthenticatedUser, AuthVerifier, user_from_claims
from app.errors import UnauthorizedError


class SupabaseVerifier(AuthVerifier):
    def __init__(self, supabase_url: str, audience: str = "authenticated") -> None:
        base = supabase_url.rstrip("/")
        self._issuer = f"{base}/auth/v1"
        self._audience = audience
        self._jwks = PyJWKClient(f"{base}/auth/v1/.well-known/jwks.json")

    def verify(self, token: str) -> AuthenticatedUser:
        try:
            signing_key = self._jwks.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["ES256", "RS256"],
                audience=self._audience,
                issuer=self._issuer,
            )
        except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
            raise UnauthorizedError("Invalid or expired token.") from exc
        return user_from_claims(claims)
