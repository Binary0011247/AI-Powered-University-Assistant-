"""Health check routes."""

from fastapi import APIRouter

from app.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness probe used by Docker Compose and CI."""
    settings = get_settings()
    return {"status": "ok", "service": settings.app_name}
