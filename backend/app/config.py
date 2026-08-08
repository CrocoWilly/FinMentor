"""Application settings, loaded from environment variables / .env.

Every knob the app needs comes from here, so nothing is hard-coded and the same code
runs locally, in tests, and in the cloud by changing environment only (12-factor config).
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

# Default mock answer: a short Traditional-Chinese sentence, so streaming and the UI can
# be developed without loading a model.
DEFAULT_MOCK_RESPONSE = "ETF 是一種在證券交易所買賣的基金，內含一籃子資產，可分散單一標的的風險。"


class Settings(BaseSettings):
    # Look for .env in the backend dir first, then the repo root, so it works whether the
    # app is launched from backend/ or from the project root.
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "development"

    # Points at the docker-compose Postgres in dev; overridden by the pooled Supabase URL
    # in production. `postgresql+psycopg` selects the async-capable psycopg 3 driver.
    database_url: str = "postgresql+psycopg://finmentor:finmentor@localhost:5432/finmentor"

    cors_origins: list[str] = ["http://localhost:3000"]

    # Which LLM provider to build. Providers differ by config, not by business code
    # (ADR-0005). Only "mock" is implemented so far; "openai_compatible" arrives in Epic 4.
    llm_provider: str = "mock"
    llm_base_url: str | None = None
    llm_model: str | None = None

    # MockProvider shaping — lets it imitate a real model's timing for load-test
    # experiment A (design doc §11.5). 0 = as fast as possible.
    mock_response: str = DEFAULT_MOCK_RESPONSE
    mock_first_token_delay_ms: int = 0
    mock_inter_token_delay_ms: int = 0

    # Authentication. The backend never issues tokens — Supabase does — it only *verifies*
    # a JWT and derives identity from it. The verifier is config-selected, mirroring the LLM
    # seam: "supabase" verifies real tokens; "fake" self-signs with a local secret for tests
    # and offline dev (ADR-0003). The factory refuses "fake" in production.
    auth_provider: str = "fake"
    supabase_url: str | None = None  # e.g. https://<project>.supabase.co
    supabase_jwt_audience: str = "authenticated"  # Supabase access tokens carry this aud
    fake_jwt_secret: str = "fake-secret-for-tests-only-do-not-use-in-prod"


@lru_cache
def get_settings() -> Settings:
    """Cached so the .env is read once and the same Settings instance is reused."""
    return Settings()
