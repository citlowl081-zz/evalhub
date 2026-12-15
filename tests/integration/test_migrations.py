from __future__ import annotations

import json
import os
import subprocess

import pytest
from sqlalchemy import inspect, text

from evalhub.domain.models import RunSpec
from evalhub.persistence.db import create_database_engine, create_session_factory
from evalhub.persistence.postgres import PostgresRepository

DATABASE_URL = os.getenv(
    "EVALHUB_TEST_DATABASE_URL",
    "postgresql+psycopg://evalhub:evalhub_dev_password@127.0.0.1:55432/evalhub_test",
)


def run_alembic(revision: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "EVALHUB_DATABASE_URL": DATABASE_URL}
    return subprocess.run(
        ["uv", "run", "alembic", "upgrade", revision],
        cwd=os.getcwd(),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


@pytest.mark.postgres
def test_alembic_migrates_empty_postgres_database() -> None:
    try:
        engine = create_database_engine(DATABASE_URL)
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"PostgreSQL unavailable: {exc}")
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))

    result = run_alembic("head")

    assert result.returncode == 0, result.stderr
    with engine.connect() as connection:
        revision = connection.scalar(text("SELECT version_num FROM alembic_version"))
        table_count = connection.scalar(
            text(
                "SELECT count(*) FROM information_schema.tables "
                "WHERE table_schema='public'"
            )
        )
    assert revision == "c8e1a4b72d09"
    schema = inspect(engine)
    assert {"case_type", "active"} <= {c["name"] for c in schema.get_columns("model_providers")}
    assert {"project_id", "case_type", "prompt_template", "standard_text"} <= {
        c["name"] for c in schema.get_columns("evaluation_standards")
    }
    assert table_count and table_count >= 20
    engine.dispose()


@pytest.mark.postgres
def test_phase2_migration_repairs_existing_judge_and_run_hashes() -> None:
    try:
        engine = create_database_engine(DATABASE_URL)
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"PostgreSQL unavailable: {exc}")
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))

    c4 = run_alembic("c4a1d2e8f903")
    assert c4.returncode == 0, c4.stderr

    project_id = "00000000-0000-0000-0000-000000000001"
    dataset_id = "00000000-0000-0000-0000-000000000002"
    dataset_version_id = "00000000-0000-0000-0000-000000000003"
    benchmark_id = "00000000-0000-0000-0000-000000000004"
    benchmark_version_id = "00000000-0000-0000-0000-000000000005"
    target_id = "00000000-0000-0000-0000-000000000006"
    target_version_id = "00000000-0000-0000-0000-000000000007"
    judge_id = "00000000-0000-0000-0000-000000000008"
    run_id = "00000000-0000-0000-0000-000000000009"
    snapshot_id = "00000000-0000-0000-0000-000000000010"
    manifest = {
        "dataset_version_id": dataset_version_id,
        "benchmark_version_id": benchmark_version_id,
        "target_version_id": target_version_id,
        "evaluator_set_hash": "a" * 64,
        "judge_set_hash": "b" * 64,
        "execution_conditions_hash": "c" * 64,
    }
    spec_payload = {
        "id": run_id,
        "name": "old-run",
        "datasetVersionId": dataset_version_id,
        "benchmarkVersionId": benchmark_version_id,
        "targetVersionId": target_version_id,
        "evaluatorVersionIds": [],
        "judgeConfigVersionIds": [judge_id],
        "experiment": {
            "name": "preserved-experiment",
            "requiredEqual": [
                "dataset_version_id",
                "benchmark_version_id",
                "evaluator_set_hash",
                "judge_set_hash",
                "execution_conditions_hash",
            ],
            "allowedChanges": ["target_version_id"],
        },
        "maxConcurrency": 2,
        "timeoutSeconds": 30,
        "maxAttempts": 2,
        "evaluatorMaxAttempts": 1,
        "seed": 42,
        "createdAt": "2026-12-10T00:00:00Z",
        "manifest": manifest,
        "manifestSha256": "d" * 64,
    }

    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO projects (id,name,token_hash,settings) "
                "VALUES (:id,'old-project',:token,'{}'::jsonb)"
            ),
            {"id": project_id, "token": "1" * 64},
        )
        connection.execute(
            text(
                "INSERT INTO datasets (id,project_id,name,kind,description) "
                "VALUES (:id,:project,'old-dataset','GOLDEN',NULL)"
            ),
            {"id": dataset_id, "project": project_id},
        )
        connection.execute(
            text(
                "INSERT INTO dataset_versions "
                "(id,project_id,dataset_id,version_no,status,schema_json,"
                "content_sha256,case_count) VALUES "
                "(:id,:project,:dataset,1,'PUBLISHED','{}'::jsonb,:hash,0)"
            ),
            {
                "id": dataset_version_id,
                "project": project_id,
                "dataset": dataset_id,
                "hash": "2" * 64,
            },
        )
        connection.execute(
            text(
                "INSERT INTO benchmarks "
                "(id,project_id,name,benchmark_type,description) "
                "VALUES (:id,:project,'old-benchmark','RAG',NULL)"
            ),
            {"id": benchmark_id, "project": project_id},
        )
        connection.execute(
            text(
                "INSERT INTO benchmark_versions "
                "(id,project_id,benchmark_id,version_no,dataset_version_id,"
                "evaluator_version_ids,trials_per_case,metric_policy,status,"
                "config_sha256) VALUES "
                "(:id,:project,:benchmark,1,:dataset,'[]'::jsonb,1,"
                "'{}'::jsonb,'PUBLISHED',:hash)"
            ),
            {
                "id": benchmark_version_id,
                "project": project_id,
                "benchmark": benchmark_id,
                "dataset": dataset_version_id,
                "hash": "3" * 64,
            },
        )
        connection.execute(
            text(
                "INSERT INTO targets "
                "(id,project_id,name,target_type) "
                "VALUES (:id,:project,'old-target','CUSTOM')"
            ),
            {"id": target_id, "project": project_id},
        )
        connection.execute(
            text(
                "INSERT INTO target_versions "
                "(id,project_id,target_id,version_no,adapter_name,adapter_config,"
                "capabilities,config_sha256,status) VALUES "
                "(:id,:project,:target,1,'python','{}'::jsonb,'[]'::jsonb,"
                ":hash,'PUBLISHED')"
            ),
            {
                "id": target_version_id,
                "project": project_id,
                "target": target_id,
                "hash": "4" * 64,
            },
        )
        connection.execute(
            text(
                "INSERT INTO judge_configs "
                "(id,project_id,name,version_no,provider_name,model,"
                "prompt_template,generation_params,response_schema,config_sha256) "
                "VALUES (:id,:project,'old-judge',1,'openai-compatible','judge',"
                "'answer={answer}','{}'::jsonb,'{\"type\":\"object\"}'::jsonb,:hash)"
            ),
            {"id": judge_id, "project": project_id, "hash": "e" * 64},
        )
        connection.execute(
            text(
                "INSERT INTO evaluation_runs "
                "(id,project_id,name,status,benchmark_version_id,"
                "target_version_id,evaluator_version_ids,judge_config_version_ids,"
                "spec_hash,max_concurrency,timeout_seconds,max_attempts,"
                "evaluator_max_attempts,seed,manifest) VALUES "
                "(:id,:project,'old-run','QUEUED',:benchmark,:target,"
                "'[]'::jsonb,:judges,:spec_hash,2,30,2,1,42,"
                "CAST(:manifest AS jsonb))"
            ),
            {
                "id": run_id,
                "project": project_id,
                "benchmark": benchmark_version_id,
                "target": target_version_id,
                "judges": json.dumps([judge_id]),
                "spec_hash": "d" * 64,
                "manifest": json.dumps(manifest),
            },
        )
        connection.execute(
            text(
                "INSERT INTO run_spec_snapshots "
                "(id,project_id,run_id,canonical_json,canonical_sha256) VALUES "
                "(:id,:project,:run,CAST(:payload AS jsonb),:hash)"
            ),
            {
                "id": snapshot_id,
                "project": project_id,
                "run": run_id,
                "payload": json.dumps(spec_payload),
                "hash": "d" * 64,
            },
        )

    upgraded = run_alembic("head")
    assert upgraded.returncode == 0, upgraded.stderr

    factory = create_session_factory(engine)
    repository = PostgresRepository(factory, project_id)
    judge = repository.get_judge_config(judge_id)
    assert judge.provider_version_id is None
    with engine.connect() as connection:
        snapshot_payload = connection.scalar(
            text(
                "SELECT canonical_json FROM run_spec_snapshots WHERE id=:id"
            ),
            {"id": snapshot_id},
        )
        constraint = connection.scalar(
            text(
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                "WHERE conrelid='evaluation_results'::regclass "
                "AND contype='u'"
            )
        )
    spec = RunSpec.model_validate(snapshot_payload)
    assert spec.experiment.name == "preserved-experiment"
    assert spec.id == run_id
    assert spec.rag_mode is None
    assert "NULLS NOT DISTINCT" in constraint
    engine.dispose()
