from celery import Celery
from celery.schedules import crontab

from backend.config import settings

celery_app = Celery(
    "leadhunter_ai",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["backend.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=300,
    beat_schedule={
        "process-due-followups-every-15-min": {
            "task": "backend.tasks.process_due_followups",
            "schedule": crontab(minute="*/15"),
        },
    },
)
