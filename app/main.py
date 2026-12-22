"""FastAPI application entrypoint."""

from fastapi import FastAPI

from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.errors import register_error_handlers
from app.api.health import router as health_router
from app.api.middleware import RequestLoggingMiddleware
from app.api.rate_limit import RateLimitMiddleware
from app.config import get_settings
from app.logging import configure_logging


def create_app() -> FastAPI:
    """Build the FastAPI application."""
    settings = get_settings()
    configure_logging(settings)
    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description=(
            "Multilingual university RAG assistant with access control enforced outside the LLM."
        ),
    )
    application.add_middleware(RequestLoggingMiddleware)
    application.add_middleware(RateLimitMiddleware)
    register_error_handlers(application)
    application.include_router(health_router)
    application.include_router(auth_router)
    application.include_router(chat_router)
    application.include_router(admin_router)
    return application


app = create_app()
