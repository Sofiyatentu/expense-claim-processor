"""
routes/health.py
GET /api/v1/health  — Service health check
GET /api/v1/history — Past session runs
"""
try:
    from fastapi import APIRouter
except ImportError:  # pragma: no cover
    class APIRouter:  # type: ignore[override]
        def __init__(self, *args, **kwargs):
            pass

        def get(self, *args, **kwargs):
            def decorator(func):
                return func

            return decorator
from backend.schemas.models import HealthResponse, HistoryResponse, HistoryEntry, SessionStatus
from backend.agents.team import get_session_history
from backend.config import get_settings

router = APIRouter(prefix="/api/v1", tags=["Health"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Service liveness check."""
    settings = get_settings()
    return HealthResponse(
        service=settings.app_name,
        version=settings.app_version,
        status="ok",
    )


@router.get("/history", response_model=HistoryResponse)
async def get_history() -> HistoryResponse:
    """Retrieve past session runs stored in memory."""
    raw = get_session_history()
    entries = [
        HistoryEntry(
            session_id=s["session_id"],
            prompt=s["prompt"],
            employee_id=s["employee_id"],
            status=SessionStatus(s["status"]) if s["status"] else SessionStatus.ERROR,
            created_at=s["created_at"],
            expense_claim_name=s.get("expense_claim_name"),
        )
        for s in raw
    ]
    return HistoryResponse(sessions=entries, total=len(entries))