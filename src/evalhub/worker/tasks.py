from __future__ import annotations

import asyncio
import logging
from contextlib import ExitStack, contextmanager

from pydantic import ValidationError

from evalhub.config import settings
from evalhub.domain.models import (
    ErrorClass,
    ErrorInfo,
    RunStatus,
    TrialStatus,
    utc_now,
)
from evalhub.persistence.db import create_database_engine, create_session_factory
from evalhub.persistence.postgres import PostgresRepository
from evalhub.repositories.memory import RepositoryError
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
    try:
        runner = create_worker_runner(
            repository,
            run_id,
            worker_id=f"celery:{self.request.id}",
        )
    except (
        ImportError,
        ValueError,
        KeyError,
        RepositoryError,
        ValidationError,
    ) as exc:
        changed = repository.fail_trial_initialization(
            run_id=run_id,
            trial_id=trial_id,
            error=ErrorInfo(
                error_class=ErrorClass.PLATFORM_INFRA,
                code="WORKER_INITIALIZATION_ERROR",
                message=type(exc).__name__,
                retryable=False,
            ),
        )
        if changed:
            _finalize_failed_initialization(repository, run_id)
        raise
    except Exception as exc:
        raise self.retry(
            countdown=2,
            max_retries=30,
            exc=exc,
        ) from exc
    with _execution_slots(
        repository,
        run_id,
        trial_id,
        acquire_target=event_type != "SCORE_EXISTING",
    ) as acquired:
        if not acquired:
            raise self.retry(
                countdown=2,
                max_retries=30,
                exc=RuntimeError("run or model concurrency slot is busy"),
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
                    runner.evaluate_existing_trial(
                        run_id=run_id,
                        trial_id=trial_id,
                    )
                )
        else:
            logger.info(
                "trial task finished run=%s trial=%s status=%s",
                run_id,
                trial_id,
                trial.status.value,
            )


@contextmanager
def _execution_slots(
    repository: PostgresRepository,
    run_id: str,
    trial_id: str | None = None,
    *,
    acquire_target: bool = True,
):
    run = repository.get_run(run_id)
    with ExitStack() as stack:
        acquired = True
        if trial_id is not None:
            acquired = stack.enter_context(
                repository.resource_slot(
                    key=f"trial:{trial_id}",
                    limit=1,
                )
            )
        acquired = acquired and stack.enter_context(
            repository.resource_slot(
                key=f"run:{run_id}",
                limit=run.spec.max_concurrency,
            )
        )
        if acquired and acquire_target:
            target = repository.get_target(run.spec.target_version_id)
            target_provider_id = target.adapter_config.get(
                "target_provider_version_id"
            ) or target.adapter_config.get("provider_version_id")
            if target.adapter_name == "openai-compatible-agent" and target_provider_id:
                provider = repository.get_model_provider_version(
                    target_provider_id
                )
                acquired = acquired and stack.enter_context(
                    repository.resource_slot(
                        key=f"target-provider:{provider.id}",
                        limit=provider.max_concurrency,
                    )
                )
        if acquired and run.spec.judge_config_version_ids:
            judge_config = repository.get_judge_config(
                run.spec.judge_config_version_ids[0]
            )
            if judge_config.provider_version_id:
                provider = repository.get_model_provider_version(
                    judge_config.provider_version_id
                )
                acquired = acquired and stack.enter_context(
                    repository.resource_slot(
                        key=f"judge-provider:{provider.id}",
                        limit=provider.max_concurrency,
                    )
                )
        yield acquired


def _finalize_failed_initialization(
    repository: PostgresRepository,
    run_id: str,
) -> None:
    from evalhub.aggregators.default import DefaultAggregator

    run = repository.get_run(run_id)
    if run.status in {
        RunStatus.COMPLETED,
        RunStatus.COMPLETED_WITH_ERRORS,
        RunStatus.FAILED,
        RunStatus.CANCELLED,
    }:
        return
    trials = repository.list_trials(run_id)
    if any(
        trial.status
        in {
            TrialStatus.PENDING,
            TrialStatus.RUNNING,
            TrialStatus.EVALUATING,
        }
        for trial in trials
    ):
        return
    executions = [
        repository.get_execution(trial.execution_result_id)
        for trial in trials
        if trial.execution_result_id
    ]
    batches = [
        batch
        for execution in executions
        for batch in repository.list_batches(execution.id)
    ]
    results = [
        result
        for batch in batches
        for result in repository.list_results(batch.id)
    ]
    summary = DefaultAggregator().aggregate(
        run=run,
        trials=trials,
        executions=executions,
        batches=batches,
        results=results,
    )
    repository.save_summary(summary)
    run.status = RunStatus.COMPLETED_WITH_ERRORS
    run.finished_at = utc_now()
    repository.save_run(run)


@celery_app.task(bind=True, acks_late=True)
def rescore_execution_task(
    self,
    project_id: str,
    run_id: str,
    execution_id: str,
    evaluator_version_ids: list[str],
    judge_config_version_id: str | None = None,
) -> None:
    repository = _repository(project_id)
    judge_ids = [judge_config_version_id] if judge_config_version_id else None
    runner = create_worker_runner(
        repository,
        run_id,
        worker_id=f"celery-rescore:{self.request.id}",
        judge_config_version_ids=judge_ids,
        extra_evaluator_version_ids=evaluator_version_ids,
    )
    trial = next(
        (
            item
            for item in repository.list_trials(run_id)
            if item.execution_result_id == execution_id
        ),
        None,
    )
    if trial is None:
        raise RuntimeError("execution result is not associated with a run trial")
    with _execution_slots(
        repository,
        run_id,
        trial.id,
        acquire_target=False,
    ) as acquired:
        if not acquired:
            raise self.retry(
                countdown=2,
                max_retries=30,
                exc=RuntimeError("run or model concurrency slot is busy"),
            )
        asyncio.run(
            runner.rescore_execution(
                run_id=run_id,
                execution_result_id=execution_id,
                evaluator_version_ids=evaluator_version_ids,
                judge_config_version_ids=judge_ids,
            )
        )
