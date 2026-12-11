"""phase 2 model providers and rag contracts

Revision ID: e2a4c6d8f901
Revises: c4a1d2e8f903
Create Date: 2026-12-10 20:40:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e2a4c6d8f901"
down_revision: str | Sequence[str] | None = "c4a1d2e8f903"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "model_providers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("purpose", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "name"),
    )
    op.create_index(
        op.f("ix_model_providers_project_id"),
        "model_providers",
        ["project_id"],
        unique=False,
    )

    op.create_table(
        "model_provider_versions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("provider_id", sa.String(length=36), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("provider_name", sa.String(length=100), nullable=False),
        sa.Column("purpose", sa.String(length=32), nullable=False),
        sa.Column("base_url", sa.String(length=1000), nullable=False),
        sa.Column("model_id", sa.String(length=300), nullable=False),
        sa.Column("model_version", sa.String(length=200), nullable=True),
        sa.Column("secret_ref", sa.String(length=500), nullable=False),
        sa.Column("timeout_seconds", sa.Float(), nullable=False),
        sa.Column("max_tokens", sa.Integer(), nullable=True),
        sa.Column("temperature", sa.Float(), nullable=True),
        sa.Column("max_concurrency", sa.Integer(), nullable=False),
        sa.Column("max_retries", sa.Integer(), nullable=False),
        sa.Column("embedding_dimensions", sa.Integer(), nullable=True),
        sa.Column(
            "allowed_hosts",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "capabilities",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "extra_params",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("config_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["provider_id"], ["model_providers.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_id", "version_no"),
    )
    op.create_index(
        op.f("ix_model_provider_versions_project_id"),
        "model_provider_versions",
        ["project_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_model_provider_versions_provider_id"),
        "model_provider_versions",
        ["provider_id"],
        unique=False,
    )

    op.add_column(
        "benchmark_versions",
        sa.Column("rag_mode", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "evaluator_versions",
        sa.Column(
            "supported_modes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.execute(
        """
        UPDATE evaluator_versions
        SET supported_modes = CASE
            WHEN name IN ('recall_at_k', 'precision_at_k', 'mrr', 'ndcg_at_k')
                THEN '["RETRIEVAL_ONLY", "END_TO_END"]'::jsonb
            WHEN name IN ('exact_match', 'json_schema')
                THEN '["GENERATION_ONLY", "RETRIEVAL_ONLY",
                       "END_TO_END"]'::jsonb
            ELSE supported_modes
        END
        """
    )
    op.add_column(
        "evaluation_runs",
        sa.Column("rag_mode", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "judge_configs",
        sa.Column("provider_version_id", sa.String(length=36), nullable=True),
    )
    op.create_foreign_key(
        "fk_judge_configs_provider_version_id",
        "judge_configs",
        "model_provider_versions",
        ["provider_version_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_judge_configs_provider_version_id",
        "judge_configs",
        type_="foreignkey",
    )
    op.drop_column("judge_configs", "provider_version_id")
    op.drop_column("evaluation_runs", "rag_mode")
    op.drop_column("evaluator_versions", "supported_modes")
    op.drop_column("benchmark_versions", "rag_mode")
    op.drop_index(
        op.f("ix_model_provider_versions_provider_id"),
        table_name="model_provider_versions",
    )
    op.drop_index(
        op.f("ix_model_provider_versions_project_id"),
        table_name="model_provider_versions",
    )
    op.drop_table("model_provider_versions")
    op.drop_index(
        op.f("ix_model_providers_project_id"),
        table_name="model_providers",
    )
    op.drop_table("model_providers")
