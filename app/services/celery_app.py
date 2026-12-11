"""Celery configuration for Bol UP background tasks."""

from celery import Celery
from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "bolup",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "app.services.tasks.asr_tasks",
        "app.services.tasks.tts_tasks",
        "app.services.tasks.case_tasks",
        "app.services.tasks.notification_tasks",
    ],
)

# Celery configuration
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=30 * 60,  # 30 minutes
    task_soft_time_limit=25 * 60,  # 25 minutes
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=1000,
    result_expires=3600,  # 1 hour
)

# Beat schedule for periodic tasks
celery_app.conf.beat_schedule = {
    "cleanup-old-cases": {
        "task": "app.services.tasks.case_tasks.cleanup_old_cases",
        "schedule": 3600.0,  # Every hour
    },
    "generate-wer-report": {
        "task": "app.services.tasks.benchmark_tasks.generate_wer_report",
        "schedule": 86400.0,  # Daily
    },
}

if __name__ == "__main__":
    celery_app.start()
