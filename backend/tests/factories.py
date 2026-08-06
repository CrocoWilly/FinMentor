"""Test helpers for minting FakeVerifier tokens (HS256 with the test secret)."""

import time
import uuid

import jwt

FAKE_SECRET = "fake-secret-for-tests-only-do-not-use-in-prod"


def make_token(
    *,
    user_id: uuid.UUID | None = None,
    email: str | None = None,
    secret: str = FAKE_SECRET,
    audience: str = "authenticated",
    exp_offset: int = 3600,
    **claims: object,
) -> str:
    """A signed JWT the FakeVerifier will accept. Override secret/exp_offset/claims to
    build the invalid variants (bad signature, expired, missing sub, wrong audience).

    Email defaults to one derived from the subject, so two distinct users in a single test
    never collide on the UNIQUE(email) constraint."""
    now = int(time.time())
    sub = str(user_id or uuid.uuid4())
    payload: dict = {
        "sub": sub,
        "email": email if email is not None else f"{sub}@example.com",
        "aud": audience,
        "iat": now,
        "exp": now + exp_offset,
    }
    payload.update(claims)
    return jwt.encode(payload, secret, algorithm="HS256")


def auth_header(**kwargs) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(**kwargs)}"}
