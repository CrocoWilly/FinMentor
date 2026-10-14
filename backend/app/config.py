"""Application settings, loaded from environment variables / .env.

Every knob the app needs comes from here, so nothing is hard-coded and the same code
runs locally, in tests, and in the cloud by changing environment only (12-factor config).
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

# Default mock answer: a multi-sentence Traditional-Chinese explanation in the voice of a
# financial mentor, so streaming and the UI can be developed without loading a model and the
# typewriter effect is actually visible over a realistic length of text.
DEFAULT_MOCK_RESPONSE = (
    "ETF（指數股票型基金）是一種在證券交易所買賣的基金，它把資金投入一籃子資產。"
    "以追蹤台灣 50 指數的 ETF 為例，你買進一股，就等於同時持有 50 家公司的股票。"
    "因為資金分散在許多標的上，單一公司的漲跌對整體的影響有限，這就是「分散風險」的效果。"
    "ETF 的管理費通常比主動型基金低，交易方式也和股票一樣方便，"
    "很適合想參與市場、又不想花大量時間挑選個股的初學者。"
    "不過要提醒你：分散風險不等於沒有風險，當整體市場下跌時，ETF 一樣會跟著受影響。"
)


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
    llm_api_key: str | None = None
    # Generous default: the M4's prefill is slow, so first-token latency can be tens of
    # seconds; too short a timeout would kill legitimate slow responses (design §4.4/§7).
    llm_timeout_s: float = 120.0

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

    # Embedding is configured independently of the LLM so a GPU-host outage cannot take
    # retrieval and generation down together (ADR-0007). Dimension is fixed at DDL time.
    embedding_provider: str = "mock"
    embedding_base_url: str | None = None
    embedding_model: str | None = None
    embedding_api_key: str | None = None
    embedding_dimension: int = 1024
    embedding_timeout_s: float = 60.0
    embedding_batch_size: int = 64

    retrieval_top_k: int = 3
    # Uncalibrated estimate (spec §10). Calibrating it is the evaluation-set epic's job.
    retrieval_similarity_threshold: float = 0.5

    # The corpus is lecture slides at a median 146 chars/page, so chunking merges adjacent
    # pages rather than splitting them (ADR-0013). No overlap: splitting barely happens.
    chunk_target_chars: int = 500
    chunk_min_chars: int = 40


@lru_cache
def get_settings() -> Settings:
    """Cached so the .env is read once and the same Settings instance is reused."""
    return Settings()
