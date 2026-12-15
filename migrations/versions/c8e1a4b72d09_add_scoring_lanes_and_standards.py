"""add scoring model lanes and project evaluation standards

Revision ID: c8e1a4b72d09
Revises: d4f8a1c63b20
Create Date: 2026-12-14 16:10:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c8e1a4b72d09"
down_revision: str | Sequence[str] | None = "d4f8a1c63b20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("model_providers", sa.Column("case_type", sa.String(length=16), nullable=True))
    op.add_column(
        "model_providers",
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute(
        "UPDATE model_providers SET case_type = 'AGENT' WHERE purpose = 'JUDGE' AND case_type IS NULL"
    )
    op.execute(
        """
        UPDATE model_providers AS chosen
        SET active = true
        WHERE chosen.id IN (
            SELECT DISTINCT ON (project_id) id
            FROM model_providers
            WHERE purpose = 'JUDGE'
            ORDER BY project_id, created_at DESC
        )
        """
    )
    op.create_table(
        "evaluation_standards",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("project_id", sa.String(length=36), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("case_type", sa.String(length=16), nullable=False),
        sa.Column("prompt_template", sa.Text(), nullable=False),
        sa.Column("standard_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("project_id", "case_type", "name", name="uq_evaluation_standard_name"),
    )
    op.create_index("ix_evaluation_standards_project_id", "evaluation_standards", ["project_id"])


def downgrade() -> None:
    op.drop_index("ix_evaluation_standards_project_id", table_name="evaluation_standards")
    op.drop_table("evaluation_standards")
    op.drop_column("model_providers", "active")
    op.drop_column("model_providers", "case_type")
