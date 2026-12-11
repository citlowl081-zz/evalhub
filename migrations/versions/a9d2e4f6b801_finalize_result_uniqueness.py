"""finalize result uniqueness per evaluator

Revision ID: a9d2e4f6b801
Revises: f7b9c1d2e304
Create Date: 2026-12-11 09:40:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a9d2e4f6b801"
down_revision: str | Sequence[str] | None = "f7b9c1d2e304"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        sa.text(
            """
            DELETE FROM evaluation_results AS duplicate
            USING (
                SELECT id,
                       row_number() OVER (
                           PARTITION BY evaluation_batch_id,
                                        evaluator_version_id,
                                        COALESCE(judge_config_version_id, '')
                           ORDER BY created_at, id
                       ) AS row_no
                FROM evaluation_results
            ) AS ranked
            WHERE duplicate.id = ranked.id
              AND ranked.row_no > 1
            """
        )
    )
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
            """
            ALTER TABLE evaluation_results
            ADD CONSTRAINT evaluation_results_batch_evaluator_judge_key
            UNIQUE NULLS NOT DISTINCT (
                evaluation_batch_id,
                evaluator_version_id,
                judge_config_version_id
            )
            """
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        sa.text(
            """
            ALTER TABLE evaluation_results
            DROP CONSTRAINT evaluation_results_batch_evaluator_judge_key
            """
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
