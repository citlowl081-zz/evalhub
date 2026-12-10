from __future__ import annotations

from celery import Celery

from evalhub.config import settings

celery_app = Celery(
    "evalhub",
    broker=settings.redis_url,
    backend=None,
    include=["evalhub.worker.tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
)

