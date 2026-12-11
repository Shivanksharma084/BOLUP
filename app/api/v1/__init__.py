"""API v1 package for Bol UP."""

try:
    from app.api.v1.routes import router
except ImportError:
    router = None

__all__ = ["router"]
