"""add test case ordinal

Revision ID: b78914a9568f
Revises: e5bf25ad8347
Create Date: 2026-12-10 19:26:45.171219
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b78914a9568f'
down_revision: Union[str, Sequence[str], None] = 'e5bf25ad8347'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "test_cases",
        sa.Column("ordinal", sa.Integer(), nullable=False, server_default="0"),
    )
    op.execute(
        """
        WITH ranked AS (
          SELECT id, row_number() OVER (
            PARTITION BY dataset_version_id ORDER BY id
          ) - 1 AS ordinal
          FROM test_cases
        )
        UPDATE test_cases AS target
        SET ordinal = ranked.ordinal
        FROM ranked
        WHERE target.id = ranked.id
        """
    )
    op.alter_column("test_cases", "ordinal", server_default=None)


def downgrade() -> None:
    op.drop_column('test_cases', 'ordinal')
