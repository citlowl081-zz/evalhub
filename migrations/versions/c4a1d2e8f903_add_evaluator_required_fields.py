"""add evaluator required fields

Revision ID: c4a1d2e8f903
Revises: b78914a9568f
Create Date: 2026-12-10 19:50:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c4a1d2e8f903"
down_revision: str | Sequence[str] | None = "b78914a9568f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "evaluator_versions",
        sa.Column(
            "required_fields",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.execute(
        """
        UPDATE evaluator_versions
        SET required_fields = CASE
            WHEN name IN ('recall_at_k', 'precision_at_k', 'mrr', 'ndcg_at_k')
                THEN '["case.evaluationContext.expected.evidence",
                       "execution.retrieval.items"]'::jsonb
            WHEN name IN ('task_completion', 'environment_state')
                THEN '["case.evaluationContext.expected.completionChecks",
                       "execution.environmentSnapshot.state"]'::jsonb
            WHEN name IN ('tool_selection', 'tool_argument_correctness')
                THEN '["case.evaluationContext.expected.toolExpectation",
                       "execution.toolCalls"]'::jsonb
            WHEN name = 'critical_rule_compliance'
                THEN '["case.evaluationContext.expected.toolExpectation",
                       "execution.environmentSnapshot.state",
                       "execution.toolCalls"]'::jsonb
            WHEN name = 'exact_match'
                THEN '["case.evaluationContext.expected",
                       "execution.output"]'::jsonb
            WHEN name = 'json_schema'
                THEN '["execution.output"]'::jsonb
            ELSE required_fields
        END
        """
    )


def downgrade() -> None:
    op.drop_column("evaluator_versions", "required_fields")
