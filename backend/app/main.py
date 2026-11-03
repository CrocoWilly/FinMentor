"""FastAPI application factory.

`create_app()` builds and wires the app: a factory (rather than a module-level app built
inline) lets tests construct isolated instances and keeps startup wiring in one place.
Shared singletons (settings, the LLM provider, the auth verifier) live on `app.state`.
"""

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import conversations, health, messages, profile
from app.auth.factory import build_auth_verifier
from app.config import get_settings
from app.errors import AppError
from app.providers.embedding_factory import build_embedding_provider
from app.providers.factory import build_llm_provider

logger = logging.getLogger("finmentor")


def _error_body(request: Request, *, code: str, message: str, details: object = None) -> dict:
    """The single error shape (API_SPEC §3), always carrying the request's id."""
    return {
        "code": code,
        "message": message,
        "details": details,
        "request_id": getattr(request.state, "request_id", None),
    }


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

    # Build shared singletons once. Business code reads these off app.state and never
    # constructs a provider or verifier itself (ADR-0003/0005).
    app.state.settings = settings
    app.state.llm_provider = build_llm_provider(settings)
    app.state.embedding_provider = build_embedding_provider(settings)
    app.state.auth_verifier = build_auth_verifier(settings)

    @app.middleware("http")
    async def assign_request_id(request: Request, call_next):
        """Tag every request with an id so any error can be traced back to a log line."""
        request.state.request_id = str(uuid.uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(request, code=exc.code, message=exc.message, details=exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # Pydantic rejected the request body/params — surface it in our format, not FastAPI's.
        return JSONResponse(
            status_code=422,
            content=_error_body(
                request,
                code="VALIDATION_ERROR",
                message="The request is invalid.",
                details=exc.errors(),
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        # Never leak a stack trace or internals to the client (API_SPEC §12.6); log the
        # real cause server-side, keyed by request_id, and return an opaque 500.
        request_id = getattr(request.state, "request_id", None)
        logger.exception("Unhandled error for request %s", request_id)
        return JSONResponse(
            status_code=500,
            content=_error_body(request, code="INTERNAL_ERROR", message="Something went wrong."),
        )

    app.include_router(health.router)
    app.include_router(profile.router)
    app.include_router(conversations.router)
    app.include_router(messages.router)

    return app


app = create_app()
