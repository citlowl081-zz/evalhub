from __future__ import annotations

import asyncio
import logging

from evalhub.config import settings
from evalhub.persistence.db import create_database_engine, create_session_factory
from evalhub.persistence.postgres import PostgresRepository
from evalhub.worker.celery_app import celery_app
from evalhub.worker.factory import create_worker_runner

logger = logging.getLogger(__name__)


def _repository(project_id: str) -> PostgresRepository:
    engine = create_database_engine(settings.database_url)
    factory = create_session_factory(engine)
    return PostgresRepository(factory, project_id)


@celery_app.task(bind=True, acks_late=True)
def execute_trial_task(
    self,
    project_id: str,
    run_id: str,
    trial_id: str,
    event_type: str = "EXECUTE_TRIAL",
) -> None:
    logger.info(
        "trial task start project=%s run=%s trial=%s event=%s",
        project_id,
        run_id,
        trial_id,
        event_type,
    )
    repository = _repository(project_id)
    runner = create_worker_runner(
        repository,
        run_id,
        worker_id=f"celery:{self.request.id}",
    )
    if event_type == "SCORE_EXISTING":
        asyncio.run(
            runner.evaluate_existing_trial(run_id=run_id, trial_id=trial_id)
        )
        return
    trial = asyncio.run(runner.run_trial(run_id, trial_id))
    if trial is None:
        current = next(
            (item for item in repository.list_trials(run_id) if item.id == trial_id),
            None,
        )
        logger.info(
            "trial claim skipped run=%s trial=%s status=%s execution=%s batch=%s",
            run_id,
            trial_id,
            current.status.value if current else None,
            current.execution_result_id if current else None,
            current.evaluation_batch_id if current else None,
        )
        if current and current.execution_result_id and not current.evaluation_batch_id:
            asyncio.run(
                runner.evaluate_existing_trial(run_id=run_id, trial_id=trial_id)
            )
    else:
        logger.info(
            "trial task finished run=%s trial=%s status=%s",
            run_id,
            trial_id,
            trial.status.value,
        )


@celery_app.task(bind=True, acks_late=True)
def rescore_execution_task(
    self,
    project_id: str,
    run_id: str,
    execution_id: str,
    evaluator_version_ids: list[str],
) -> None:
    repository = _repository(project_id)
    runner = create_worker_runner(
        repository,
        run_id,
        worker_id=f"celery-rescore:{self.request.id}",
    )
    asyncio.run(
        runner.rescore_execution(
            run_id=run_id,
            execution_result_id=execution_id,
            evaluator_version_ids=evaluator_version_ids,
        )
    )
