"""API-Layer – geschützte Routes, Dependencies und Middleware."""

from .deps import verify_api_key, verify_admin_api_key
from .routes import router as api_router
from .routes_admin import router as admin_router

__all__ = [
    "verify_api_key",
    "verify_admin_api_key",
    "api_router",
    "admin_router",
]