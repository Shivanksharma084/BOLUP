"""API package for Bol UP."""

try:
    from app.api.routes import router
except ImportError:
    router = None

__all__ = ["router"]
