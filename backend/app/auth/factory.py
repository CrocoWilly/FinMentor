"""Selects and builds the auth verifier from settings — the one place that knows the
concrete verifier classes, exactly like providers/factory.py for the LLM.
"""

from app.auth.fake import FakeVerifier
from app.auth.supabase import SupabaseVerifier
from app.auth.verifier import AuthVerifier
from app.config import Settings


def build_auth_verifier(settings: Settings) -> AuthVerifier:
    if settings.auth_provider == "fake":
        # A forged token would be trivially accepted, so this must never run in production.
        if settings.environment == "production":
            raise RuntimeError(
                "Refusing to use FakeVerifier in production; set AUTH_PROVIDER=supabase."
            )
        return FakeVerifier(
            secret=settings.fake_jwt_secret,
            audience=settings.supabase_jwt_audience,
        )
    if settings.auth_provider == "supabase":
        if not settings.supabase_url:
            raise ValueError("SUPABASE_URL is required when AUTH_PROVIDER=supabase.")
        return SupabaseVerifier(
            supabase_url=settings.supabase_url,
            audience=settings.supabase_jwt_audience,
        )
    raise ValueError(f"Unknown auth_provider: {settings.auth_provider!r}")
