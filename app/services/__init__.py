"""Services package for Bol UP."""

try:
    from app.services.celery_app import celery_app
except ImportError:  # Optional for local MVP without Celery/Redis
    celery_app = None

__all__ = ["celery_app"]
