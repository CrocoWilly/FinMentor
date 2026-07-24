"""Liveness and readiness probes (API_SPEC §11).

Liveness answers "is the process up?"; readiness answers "can it actually serve?" by
checking its dependencies. Orchestrators and load balancers use the distinction: a live
but not-ready instance should receive no traffic yet, rather than being killed.
"""

from fastapi import APIRouter, Request, Response

from app.db.session import check_database

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    """Liveness: the API process is running. No dependency checks."""
    return {"status": "ok"}


@router.get("/ready")
async def ready(request: Request, response: Response) -> dict[str, object]:
    """Readiness: verify dependencies. Returns 503 if any required one is down."""
    provider = request.app.state.llm_provider
    checks = {
        "database": await check_database(),
        "llm": await provider.health_check(),
        # "storage" is added when object storage lands (Epic 5).
    }
    all_ok = all(checks.values())
    if not all_ok:
        response.status_code = 503
    return {"status": "ready" if all_ok else "not_ready", "checks": checks}
