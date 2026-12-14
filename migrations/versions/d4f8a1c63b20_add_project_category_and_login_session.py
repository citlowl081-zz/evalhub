"""add project category and local login session

Revision ID: d4f8a1c63b20
Revises: a9d2e4f6b801
Create Date: 2026-12-14 13:35:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4f8a1c63b20"
down_revision: str | Sequence[str] | None = "a9d2e4f6b801"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "projects",
        sa.Column(
            "category",
            sa.String(length=80),
            nullable=False,
            server_default="未分类",
        ),
    )
    op.create_table(
        "operator_sessions",
        sa.Column("token_hash", sa.String(length=64), primary_key=True),
        sa.Column("username", sa.String(length=80), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("operator_sessions")
    op.drop_column("projects", "category")
