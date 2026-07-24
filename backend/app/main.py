"""FastAPI application factory.

`create_app()` builds and wires the app: a factory (rather than a module-level app built
inline) lets tests construct isolated instances and keeps startup wiring in one place.
Shared singletons (settings, the LLM provider) live on `app.state`.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import chat, health
from app.config import get_settings
from app.providers.factory import build_llm_provider


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(title="FinMentor API", version="0.1.0")

    # CORS is restricted to known origins (API_SPEC §12.9); the frontend is a separate
    # deployable (Vercel), so the browser needs explicit permission to call this API.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Build the provider once and share it. Business code will read it off app.state,
    # never construct a provider itself (ADR-0005).
    app.state.settings = settings
    app.state.llm_provider = build_llm_provider(settings)

    app.include_router(health.router)
    app.include_router(chat.router)

    return app


app = create_app()
