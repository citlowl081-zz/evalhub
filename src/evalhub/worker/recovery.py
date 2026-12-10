from __future__ import annotations

import logging
import time

from evalhub.config import settings
from evalhub.persistence.db import create_database_engine, create_session_factory
from evalhub.persistence.postgres import PostgresRepository

logger = logging.getLogger(__name__)


def run_recovery_once(session_factory) -> tuple[int, int, int]:
    attempts = 0
    unscored = 0
    orphans = 0
    for project in PostgresRepository.list_projects(session_factory):
        repository = PostgresRepository(session_factory, project.id)
        attempts += repository.recover_expired_attempts()
        unscored += repository.recover_unscored_trials()
        orphans += repository.recover_orphan_pending_trials()
        repository.recover_expired_outbox()
    return attempts, unscored, orphans


def main() -> None:
    engine = create_database_engine(settings.database_url)
    factory = create_session_factory(engine)
    while True:
        try:
            run_recovery_once(factory)
        except Exception:  # noqa: BLE001
            logger.exception("recovery cycle failed")
        time.sleep(max(1, settings.dispatcher_poll_seconds))


if __name__ == "__main__":
    main()
