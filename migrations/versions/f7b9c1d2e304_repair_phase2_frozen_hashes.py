"""repair phase 2 frozen hashes and result uniqueness

Revision ID: f7b9c1d2e304
Revises: e2a4c6d8f901
Create Date: 2026-12-10 21:30:00.000000
"""

import json
from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

from evalhub.domain.models import (
    JudgeConfigVersion,
    ModelProviderCapability,
    ModelProviderPurpose,
    ModelProviderVersion,
    RunSpec,
)

revision: str = "f7b9c1d2e304"
down_revision: str | Sequence[str] | None = "e2a4c6d8f901"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RESULT_UNIQUE_NAME = (
    "evaluation_results_evaluation_batch_id_evaluator_version_id_key"
)


def _repair_judge_configs(bind: sa.Connection) -> None:
    rows = bind.execute(
        sa.text(
            """
            SELECT id, version_no, provider_version_id, provider_name, model,
                   prompt_template, generation_params, response_schema, created_at
            FROM judge_configs
            """
        )
    ).mappings()
    for row in rows:
        config = JudgeConfigVersion(
            id=row["id"],
            version=row["version_no"],
            provider_version_id=row["provider_version_id"],
            provider_name=row["provider_name"],
            model=row["model"],
            prompt_template=row["prompt_template"],
            generation_params=row["generation_params"],
            response_schema=row["response_schema"],
            created_at=row["created_at"],
        )
        bind.execute(
            sa.text(
                "UPDATE judge_configs SET config_sha256=:hash WHERE id=:id"
            ),
            {"hash": config.config_sha256, "id": row["id"]},
        )


def _repair_model_providers(bind: sa.Connection) -> None:
    rows = bind.execute(
        sa.text(
            """
            SELECT id, provider_id, version_no, name, provider_name, purpose,
                   base_url, model_id, model_version, secret_ref, timeout_seconds,
                   max_tokens, temperature, max_concurrency, max_retries,
                   embedding_dimensions, allowed_hosts, capabilities, extra_params,
                   created_at
            FROM model_provider_versions
            """
        )
    ).mappings()
    for row in rows:
        config = ModelProviderVersion(
            id=row["id"],
            provider_id=row["provider_id"],
            version=row["version_no"],
            name=row["name"],
            provider_name=row["provider_name"],
            purpose=ModelProviderPurpose(row["purpose"]),
            base_url=row["base_url"],
            model_id=row["model_id"],
            model_version=row["model_version"],
            secret_ref=row["secret_ref"],
            timeout_seconds=row["timeout_seconds"],
            max_tokens=row["max_tokens"],
            temperature=row["temperature"],
            max_concurrency=row["max_concurrency"],
            max_retries=row["max_retries"],
            embedding_dimensions=row["embedding_dimensions"],
            allowed_hosts=set(row["allowed_hosts"]),
            capabilities={
                ModelProviderCapability(item) for item in row["capabilities"]
            },
            extra_params=row["extra_params"],
            created_at=row["created_at"],
        )
        bind.execute(
            sa.text(
                "UPDATE model_provider_versions SET config_sha256=:hash WHERE id=:id"
            ),
            {"hash": config.config_sha256, "id": row["id"]},
        )


def _repair_run_snapshots(bind: sa.Connection) -> None:
    rows = bind.execute(
        sa.text(
            """
            SELECT id, run_id, canonical_json
            FROM run_spec_snapshots
            """
        )
    ).mappings()
    for row in rows:
        payload: dict[str, Any] = dict(row["canonical_json"])
        payload["id"] = row["run_id"]
        payload.pop("manifest", None)
        payload.pop("manifest_sha256", None)
        payload.pop("manifestSha256", None)
        spec = RunSpec.model_validate(payload)
        canonical_json = spec.model_dump(mode="json")
        bind.execute(
            sa.text(
                """
                UPDATE run_spec_snapshots
                SET canonical_json=CAST(:payload AS jsonb),
                    canonical_sha256=:hash
                WHERE id=:id
                """
            ),
            {
                "payload": json.dumps(canonical_json),
                "hash": spec.manifest_sha256,
                "id": row["id"],
            },
        )
        bind.execute(
            sa.text(
                """
                UPDATE evaluation_runs
                SET manifest=CAST(:manifest AS jsonb), spec_hash=:hash
                WHERE id=:run_id
                """
            ),
            {
                "manifest": json.dumps(spec.manifest),
                "hash": spec.manifest_sha256,
                "run_id": row["run_id"],
            },
        )


def _repair_result_constraint(bind: sa.Connection) -> None:
    bind.execute(
        sa.text(
            f"ALTER TABLE evaluation_results DROP CONSTRAINT {RESULT_UNIQUE_NAME}"
        )
    )
    bind.execute(
        sa.text(
            """
            ALTER TABLE evaluation_results
            ADD CONSTRAINT evaluation_results_batch_evaluator_judge_attempt_key
            UNIQUE NULLS NOT DISTINCT (
                evaluation_batch_id,
                evaluator_version_id,
                judge_config_version_id,
                attempt_no
            )
            """
        )
    )


def _repair_attempt_versions(bind: sa.Connection) -> None:
    bind.execute(
        sa.text(
            """
            UPDATE evaluation_attempts AS attempt
            SET evaluator_version_id = result.evaluator_version_id
            FROM evaluation_results AS result
            WHERE result.evaluation_attempt_id = attempt.id
              AND attempt.evaluator_version_id <> result.evaluator_version_id
            """
        )
    )


def upgrade() -> None:
    bind = op.get_bind()
    _repair_model_providers(bind)
    _repair_judge_configs(bind)
    _repair_run_snapshots(bind)
    _repair_attempt_versions(bind)
    _repair_result_constraint(bind)


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        sa.text(
            """
            ALTER TABLE evaluation_results
            DROP CONSTRAINT evaluation_results_batch_evaluator_judge_attempt_key
            """
        )
    )
    bind.execute(
        sa.text(
            f"""
            ALTER TABLE evaluation_results
            ADD CONSTRAINT {RESULT_UNIQUE_NAME}
            UNIQUE (
                evaluation_batch_id,
                evaluator_version_id,
                judge_config_version_id,
                attempt_no
            )
            """
        )
    )
