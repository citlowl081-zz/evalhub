from __future__ import annotations

import logging
import time
from collections.abc import Callable

from evalhub.config import settings
from evalhub.domain.models import OutboxEvent
from evalhub.persistence.db import create_database_engine, create_session_factory
from evalhub.persistence.postgres import PostgresRepository

logger = logging.getLogger(__name__)


class OutboxDispatcher:
    def __init__(
        self,
        *,
        session_factory,
        sender: Callable[[OutboxEvent], None] | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.sender = sender or _celery_sender

    def run_once(self, *, limit: int = 50) -> int:
        dispatched = 0
        for project in PostgresRepository.list_projects(self.session_factory):
            repository = PostgresRepository(self.session_factory, project.id)
            repository.recover_expired_outbox()
            events = repository.claim_outbox_batch(
                dispatcher_id="outbox-dispatcher",
                limit=limit,
                lease_seconds=60,
            )
            for event in events:
                try:
                    self.sender(event)
                    repository.mark_outbox_dispatched(
                        event.id, event.lease_token or ""
                    )
                    dispatched += 1
                except Exception as exc:  # noqa: BLE001
                    logger.exception("outbox dispatch failed: %s", event.id)
                    repository.mark_outbox_failed(
                        event.id,
                        event.lease_token or "",
                        type(exc).__name__,
                    )
        return dispatched

    def run_forever(self) -> None:
        while True:
            self.run_once()
            time.sleep(settings.dispatcher_poll_seconds)


def _celery_sender(event: OutboxEvent) -> None:
    from evalhub.worker.tasks import execute_trial_task, rescore_execution_task

    payload = event.payload
    if event.event_type == "RESCORE_EXECUTION":
        rescore_execution_task.apply_async(
            kwargs={
                "project_id": event.project_id,
                "run_id": payload["runId"],
                "execution_id": payload["executionId"],
                "evaluator_version_ids": payload["evaluatorVersionIds"],
                "judge_config_version_id": payload.get("judgeConfigVersionId"),
            }
        )
    else:
        execute_trial_task.apply_async(
            kwargs={
                "project_id": event.project_id,
                "run_id": payload["runId"],
                "trial_id": payload["trialId"],
                "event_type": event.event_type,
            }
        )


def main() -> None:
    engine = create_database_engine(settings.database_url)
    factory = create_session_factory(engine)
    OutboxDispatcher(session_factory=factory).run_forever()


if __name__ == "__main__":
    main()
