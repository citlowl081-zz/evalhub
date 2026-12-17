from __future__ import annotations

from typing import Annotated

from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy.exc import IntegrityError

from evalhub.api.deps import (
    get_bootstrap_service,
    get_repository,
    get_service,
    require_admin,
    require_operator,
    require_project,
)
from evalhub.api.schemas import (
    AgentCompatibilityRequest,
    BenchmarkCreateRequest,
    BenchmarkVersionRequest,
    DatasetCaseCreateRequest,
    DatasetCaseUpdateRequest,
    DatasetCreateRequest,
    DatasetCreateResponse,
    DatasetUpdateRequest,
    EvaluationStandardRequest,
    EvaluationStandardUpdateRequest,
    JudgeConfigRequest,
    JudgeScoreRequest,
    LoginRequest,
    LoginResponse,
    ModelProviderCreateRequest,
    ModelProviderUpdateRequest,
    ModelProviderVersionRequest,
    ProjectCreateRequest,
    ProjectCreateResponse,
    PublishResponse,
    RagCompatibilityRequest,
    RescoreRequest,
    RunCreateRequest,
    RunCreateResponse,
    TargetCreateRequest,
    TargetVersionRequest,
    WorkspaceBootstrapRequest,
    WorkspaceProjectResponse,
)
from evalhub.application.agent_observability import sanitize_value
from evalhub.application.provenance import (
    execution_class_for_adapter,
    public_secret_ref,
    worker_can_execute,
)
from evalhub.application.scoring_standards import require_prompt, require_scoring_case_type
from evalhub.application.task_flows import list_task_flows, require_task_flow
from evalhub.domain.models import CaseType, ModelProviderPurpose, Project
from evalhub.persistence.postgres import PostgresRepository
from evalhub.repositories.memory import RepositoryError, StateConflictError
from evalhub.services.evalhub import EvalHubService

router = APIRouter(prefix="/api/v1")


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post(
    "/projects",
    response_model=ProjectCreateResponse,
    dependencies=[Depends(require_admin)],
)
def create_project(
    payload: ProjectCreateRequest,
    service: EvalHubService = Depends(get_bootstrap_service),
) -> ProjectCreateResponse:
    project, token = service.create_project(
        service.repository.session_factory,
        name=payload.name,
        category=_category(payload.category),
    )
    return ProjectCreateResponse(id=project.id, name=project.name, token=token)


@router.post("/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    service: EvalHubService = Depends(get_bootstrap_service),
) -> LoginResponse:
    try:
        token = service.open_workbench(
            username=payload.username,
            password=payload.password,
        )
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_LOGIN", "message": "用户名或密码不正确"},
        ) from exc
    return LoginResponse(token=token, username=service.settings.login_username)


@router.get("/workspace/projects")
def list_workspace_projects(
    _username: str = Depends(require_operator),
    service: EvalHubService = Depends(get_bootstrap_service),
) -> dict:
    projects = service.list_workspace_projects()
    return {"data": [item.model_dump(mode="json") for item in projects]}


@router.post("/workspace/projects", response_model=WorkspaceProjectResponse)
def create_workspace_project(
    payload: ProjectCreateRequest,
    _username: str = Depends(require_operator),
    service: EvalHubService = Depends(get_bootstrap_service),
) -> Project:
    try:
        project, _token = service.create_project(
            service.repository.session_factory,
            name=payload.name,
            category=_category(payload.category),
        )
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "PROJECT_EXISTS", "message": "同名项目已存在"},
        ) from exc
    return project


def _category(value: str) -> str:
    cleaned = " ".join(value.split())
    return cleaned or "未分类"


@router.get("/projects/{project_id}")
def get_project(project: Project = Depends(require_project)) -> dict:
    return {"id": project.id, "name": project.name, "createdAt": project.created_at}


@router.post(
    "/projects/{project_id}/datasets",
    response_model=DatasetCreateResponse,
)
def create_dataset(
    payload: DatasetCreateRequest,
    service: EvalHubService = Depends(get_service),
) -> DatasetCreateResponse:
    dataset_id = service.create_dataset(
        name=payload.name,
        kind=payload.kind,
        description=payload.description,
    )
    return DatasetCreateResponse(id=dataset_id, name=payload.name)


@router.get("/projects/{project_id}/datasets")
def list_datasets(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, alias="pageSize", ge=1, le=100),
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    return _paginate(repository.list_datasets(), page, page_size)


@router.patch("/projects/{project_id}/datasets/{dataset_id}")
def update_dataset(
    dataset_id: str,
    payload: DatasetUpdateRequest,
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    try:
        return repository.update_dataset(
            dataset_id,
            name=payload.name,
            kind=payload.kind,
            description=payload.description,
        )
    except RepositoryError as exc:
        raise HTTPException(status_code=404, detail="dataset not found") from exc
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="同名数据集已存在") from exc


@router.delete("/projects/{project_id}/datasets/{dataset_id}", status_code=204)
def delete_dataset(
    dataset_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> None:
    try:
        repository.delete_dataset(dataset_id)
    except RepositoryError as exc:
        message = str(exc)
        if "引用" in message:
            raise HTTPException(status_code=409, detail=message) from exc
        raise HTTPException(status_code=404, detail="dataset not found") from exc


@router.post("/projects/{project_id}/datasets/{dataset_id}/versions/import")
async def import_dataset(
    dataset_id: str,
    file: Annotated[UploadFile | None, File()] = None,
    files: Annotated[list[UploadFile] | None, File()] = None,
    paths: Annotated[list[str] | None, Form()] = None,
    case_type: CaseType = Form(alias="caseType"),
    publish: bool = Form(default=False),
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        if files:
            entries = []
            for index, upload in enumerate(files):
                relative = paths[index] if paths and index < len(paths) else (upload.filename or "")
                entries.append((relative, await upload.read()))
            dataset = service.import_dataset_entries(
                dataset_id=dataset_id,
                entries=entries,
                case_type=case_type,
                publish=publish,
            )
        elif file is not None:
            dataset = service.import_dataset(
                dataset_id=dataset_id,
                filename=file.filename or "dataset.jsonl",
                content=await file.read(),
                case_type=case_type,
                publish=publish,
            )
        else:
            raise ValueError("dataset file is required")
    except (ValueError, RepositoryError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return dataset.model_dump(mode="json")


@router.get("/projects/{project_id}/datasets/{dataset_id}/versions")
def list_dataset_versions(
    dataset_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> list[dict]:
    return repository.list_versions("dataset", dataset_id)


@router.post(
    "/projects/{project_id}/datasets/{dataset_id}/versions/{version_id}/publish",
    response_model=PublishResponse,
)
def publish_dataset_version(
    dataset_id: str,
    version_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> PublishResponse:
    del dataset_id
    repository.publish_version("dataset", version_id)
    return PublishResponse(versionId=version_id)


@router.post(
    "/projects/{project_id}/datasets/{dataset_id}/versions/{version_id}/unfreeze",
    response_model=PublishResponse,
)
def unfreeze_dataset_version(
    dataset_id: str,
    version_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> PublishResponse:
    del dataset_id
    try:
        repository.unfreeze_dataset_version(version_id)
    except RepositoryError as exc:
        message = str(exc)
        status_code = 409 if "不能" in message else 404
        raise HTTPException(status_code=status_code, detail=message) from exc
    return PublishResponse(status="DRAFT", versionId=version_id)


@router.post("/projects/{project_id}/datasets/{dataset_id}/cases")
def add_dataset_case(
    dataset_id: str,
    payload: DatasetCaseCreateRequest,
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        return service.add_dataset_case(
            dataset_id=dataset_id,
            case_key=payload.caseKey.strip(),
            case_type=CaseType(payload.caseType),
            query=payload.query,
            fields=payload.fields,
        )
    except RepositoryError as exc:
        message = str(exc)
        if message == "dataset not found" or "not found" in message:
            raise HTTPException(status_code=404, detail="dataset not found") from exc
        status_code = 409 if any(word in message for word in ("不能", "解冻", "已存在")) else 422
        raise HTTPException(status_code=status_code, detail=message) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/projects/{project_id}/dataset-versions/{version_id}")
def get_dataset_version(
    version_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    dataset = repository.get_dataset(version_id)
    return {
        "id": dataset.id,
        "datasetId": dataset.dataset_id,
        "version": dataset.version,
        "caseCount": len(dataset.cases),
        "contentSha256": dataset.content_sha256,
        "cases": [
            {
                "id": case.id,
                "caseKey": case.case_key,
                "caseType": case.case_type.value,
                "targetInput": case.target_input.model_dump(mode="json"),
                "metadata": case.metadata,
            }
            for case in dataset.cases
        ],
    }


@router.get("/projects/{project_id}/dataset-versions/{version_id}/cases")
def list_dataset_cases(
    version_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, alias="pageSize", ge=1, le=100),
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    try:
        total = repository.count_test_cases(version_id)
    except RepositoryError as exc:
        raise HTTPException(status_code=404, detail="dataset version not found") from exc
    rows = repository.list_test_cases(
        version_id,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    return _page(rows, page, page_size, total)


@router.get("/projects/{project_id}/dataset-versions/{version_id}/structure")
def get_dataset_structure(
    version_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    try:
        return repository.dataset_structure(version_id)
    except RepositoryError as exc:
        raise HTTPException(status_code=404, detail="dataset version not found") from exc


@router.patch("/projects/{project_id}/dataset-versions/{version_id}/cases/{case_id}")
def update_dataset_case(
    version_id: str,
    case_id: str,
    payload: DatasetCaseUpdateRequest,
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    try:
        return repository.update_draft_case(
            version_id,
            case_id,
            query=payload.query,
            fields=payload.fields,
        )
    except RepositoryError as exc:
        message = str(exc)
        if "不能" in message:
            raise HTTPException(status_code=409, detail=message) from exc
        status_code = 404 if "not found" in message else 422
        raise HTTPException(status_code=status_code, detail=message) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete(
    "/projects/{project_id}/dataset-versions/{version_id}/cases/{case_id}",
    status_code=204,
)
def delete_dataset_case(
    version_id: str,
    case_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> None:
    try:
        repository.delete_draft_case(version_id, case_id)
    except RepositoryError as exc:
        message = str(exc)
        if "不能" in message:
            raise HTTPException(status_code=409, detail=message) from exc
        raise HTTPException(status_code=404, detail=message) from exc


@router.get("/projects/{project_id}/dataset-versions/{version_id}/evaluation-view")
def get_dataset_evaluation_view(
    version_id: str,
    service: EvalHubService = Depends(get_service),
) -> dict:
    return sanitize_value(
        _not_found(service.dataset_evaluation_view, version_id, "dataset version")
    )


@router.post("/projects/{project_id}/targets")
def create_target(
    payload: TargetCreateRequest,
    service: EvalHubService = Depends(get_service),
) -> dict:
    return {
        "id": service.create_target(
            name=payload.name,
            target_type=payload.targetType,
        )
    }


@router.get("/projects/{project_id}/targets")
def list_targets(
    service: EvalHubService = Depends(get_service),
) -> list[dict]:
    return service.list_targets()


@router.delete("/projects/{project_id}/targets/{target_id}", status_code=204)
def delete_target(
    target_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> None:
    try:
        repository.delete_target(target_id)
    except RepositoryError as exc:
        message = str(exc)
        if "引用" in message:
            raise HTTPException(status_code=409, detail=message) from exc
        raise HTTPException(status_code=404, detail="target not found") from exc


@router.post("/projects/{project_id}/model-providers")
def create_model_provider(
    payload: ModelProviderCreateRequest,
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        provider_id = service.create_model_provider(
            name=payload.name,
            purpose=payload.purpose,
            case_type=payload.caseType,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "id": provider_id,
        "name": payload.name,
        "purpose": payload.purpose,
        "caseType": payload.caseType,
    }


@router.patch("/projects/{project_id}/model-providers/{provider_id}")
def update_model_provider(
    provider_id: str,
    payload: ModelProviderUpdateRequest,
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    try:
        return repository.update_model_provider(
            provider_id,
            name=payload.name,
            case_type=payload.caseType,
        )
    except RepositoryError as exc:
        message = str(exc)
        if "不能" in message or "只有" in message:
            raise HTTPException(status_code=409, detail=message) from exc
        raise HTTPException(status_code=404, detail="model provider not found") from exc
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="同名模型已存在") from exc


@router.post("/projects/{project_id}/model-providers/{provider_id}/activation")
def activate_model_provider(
    provider_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    try:
        return repository.activate_model_provider(provider_id)
    except RepositoryError as exc:
        message = str(exc)
        if "请先" in message:
            raise HTTPException(status_code=409, detail=message) from exc
        raise HTTPException(status_code=404, detail="model provider not found") from exc


@router.delete("/projects/{project_id}/model-providers/{provider_id}", status_code=204)
def delete_model_provider(
    provider_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> None:
    try:
        repository.delete_model_provider(provider_id)
    except RepositoryError as exc:
        message = str(exc)
        if "不能" in message:
            raise HTTPException(status_code=409, detail=message) from exc
        raise HTTPException(status_code=404, detail="model provider not found") from exc


@router.get("/projects/{project_id}/model-providers")
def list_model_providers(
    repository: PostgresRepository = Depends(get_repository),
) -> list[dict]:
    rows = repository.list_model_provider_versions()
    for row in rows:
        if row.get("secretRef"):
            row["secretRef"] = public_secret_ref(str(row["secretRef"]))
        row["extraParams"] = sanitize_value(row.get("extraParams") or {})
    return rows


@router.post("/projects/{project_id}/model-providers/{provider_id}/versions")
def create_model_provider_version(
    provider_id: str,
    payload: ModelProviderVersionRequest,
    repository: PostgresRepository = Depends(get_repository),
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        provider = repository.get_model_provider(provider_id)
        version = service.create_model_provider_version(
            provider_id=provider_id,
            name=provider["name"],
            purpose=ModelProviderPurpose(provider["purpose"]),
            provider_name=payload.providerName,
            base_url=payload.baseUrl,
            model_id=payload.modelId,
            model_version=payload.modelVersion,
            secret_ref=payload.secretRef,
            timeout_seconds=payload.timeoutSeconds,
            max_tokens=payload.maxTokens,
            temperature=payload.temperature,
            max_concurrency=payload.maxConcurrency,
            max_retries=payload.maxRetries,
            embedding_dimensions=payload.embeddingDimensions,
            allowed_hosts=set(payload.allowedHosts),
            capabilities=set(payload.capabilities),
            extra_params=payload.extraParams,
        )
    except (RepositoryError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return version.model_dump(mode="json")


@router.get("/projects/{project_id}/model-provider-versions/{version_id}")
def get_model_provider_version(
    version_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    try:
        payload = repository.describe_model_provider_version(version_id)
    except RepositoryError as exc:
        raise HTTPException(status_code=404, detail="model provider version not found") from exc
    payload["secretRef"] = public_secret_ref(str(payload["secretRef"]))
    return sanitize_value(payload)


@router.get("/projects/{project_id}/model-providers/{provider_id}/versions")
def list_model_provider_versions(
    provider_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> list[dict]:
    return repository.list_versions("model_provider", provider_id)


@router.post("/projects/{project_id}/model-providers/versions/{version_id}/connection-tests")
async def test_model_provider_connection(
    version_id: str,
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        return await service.test_model_provider_connection(version_id)
    except (RepositoryError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/projects/{project_id}/targets/{target_id}/versions")
def create_target_version(
    target_id: str,
    payload: TargetVersionRequest,
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        target = service.create_target_version(
            target_id=target_id,
            adapter_name=payload.adapterName,
            adapter_config=payload.adapterConfig,
            capabilities=set(payload.capabilities),
            publish=payload.publish,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return target.model_dump(mode="json")


@router.get("/projects/{project_id}/target-versions/{version_id}")
def get_target_version(
    version_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    try:
        payload = repository.describe_target_version(version_id)
    except RepositoryError as exc:
        raise HTTPException(status_code=404, detail="target version not found") from exc
    adapter_name = str(payload["adapterName"])
    payload["adapterConfig"] = sanitize_value(payload["adapterConfig"])
    payload["executionClass"] = execution_class_for_adapter(adapter_name, payload["adapterConfig"])
    payload["workerExecutable"] = worker_can_execute(adapter_name)
    return payload


@router.get("/projects/{project_id}/targets/{target_id}/versions")
def list_target_versions(
    target_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> list[dict]:
    return repository.list_versions("target", target_id)


@router.post(
    "/projects/{project_id}/targets/{target_id}/versions/{version_id}/publish",
    response_model=PublishResponse,
)
def publish_target_version(
    target_id: str,
    version_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> PublishResponse:
    del target_id
    repository.publish_version("target", version_id)
    return PublishResponse(versionId=version_id)


@router.post("/projects/{project_id}/electric-knowledge")
async def electric_knowledge(
    kb: Annotated[str | None, Body(max_length=36)] = None,
    query: Annotated[str | None, Body(max_length=2000)] = None,
    save: Annotated[bool, Body()] = False,
    service: EvalHubService = Depends(get_service),
) -> dict:
    from evalhub.services.electric import connect

    return sanitize_value(await connect(service, kb, query, save))


@router.post("/projects/{project_id}/target-versions/{version_id}/retrieval-preview")
async def retrieval_preview(
    version_id: str,
    query: Annotated[str, Body(embed=True, min_length=1, max_length=2000)],
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        return sanitize_value(await service.preview_kb(version_id, query))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/projects/{project_id}/targets/{target_id}/versions/{version_id}/connection-tests")
def test_target_connection(
    target_id: str,
    version_id: str,
    service: EvalHubService = Depends(get_service),
) -> dict:
    del target_id
    try:
        return service.test_target_connection(version_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/projects/{project_id}/benchmarks")
def create_benchmark(
    payload: BenchmarkCreateRequest,
    service: EvalHubService = Depends(get_service),
) -> dict:
    return {
        "id": service.create_benchmark(
            name=payload.name,
            benchmark_type=payload.benchmarkType,
            description=payload.description,
        )
    }


@router.get("/projects/{project_id}/benchmarks/overview")
def benchmark_overview(
    service: EvalHubService = Depends(get_service),
) -> list[dict]:
    return sanitize_value(service.benchmark_overview())


@router.get("/projects/{project_id}/benchmarks")
def list_benchmarks(
    repository: PostgresRepository = Depends(get_repository),
) -> list[dict]:
    return repository.list_benchmarks()


@router.post("/projects/{project_id}/benchmarks/{benchmark_id}/versions")
def create_benchmark_version(
    benchmark_id: str,
    payload: BenchmarkVersionRequest,
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        benchmark = service.create_benchmark_version(
            benchmark_id=benchmark_id,
            dataset_version_id=payload.datasetVersionId,
            evaluator_names=payload.evaluatorNames,
            trials_per_case=payload.trialsPerCase,
            threshold_policy=payload.thresholdPolicy,
            rag_mode=payload.ragMode,
            publish=payload.publish,
        )
    except (ValueError, RepositoryError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return benchmark.model_dump(mode="json")


@router.get("/projects/{project_id}/benchmark-versions/{version_id}")
def get_benchmark_version(
    version_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    try:
        return repository.describe_benchmark_version(version_id)
    except RepositoryError as exc:
        raise HTTPException(status_code=404, detail="benchmark version not found") from exc


@router.get("/projects/{project_id}/benchmarks/{benchmark_id}/versions")
def list_benchmark_versions(
    benchmark_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> list[dict]:
    return repository.list_versions("benchmark", benchmark_id)


@router.get("/projects/{project_id}/evaluators")
def list_evaluators(
    repository: PostgresRepository = Depends(get_repository),
    service: EvalHubService = Depends(get_service),
) -> list[dict]:
    service.ensures_builtin_evaluators()
    return repository.list_evaluator_versions()


@router.get("/projects/{project_id}/ragas/metrics")
def list_ragas_metrics(
    repository: PostgresRepository = Depends(get_repository),
    service: EvalHubService = Depends(get_service),
) -> list[dict]:
    service.ensures_builtin_evaluators()
    return [
        item
        for item in repository.list_evaluator_versions()
        if item["config"].get("implementation") == "ragas"
    ]


@router.get("/projects/{project_id}/deepeval/metrics")
def list_deepeval_metrics(
    repository: PostgresRepository = Depends(get_repository),
    service: EvalHubService = Depends(get_service),
) -> list[dict]:
    service.ensures_builtin_evaluators()
    return [
        item
        for item in repository.list_evaluator_versions()
        if item["config"].get("implementation") == "deepeval"
    ]


@router.get("/projects/{project_id}/dataset-versions/{version_id}/agent-environments")
def list_agent_environments(
    version_id: str,
    service: EvalHubService = Depends(get_service),
) -> list[dict]:
    return sanitize_value(
        _not_found(
            service.agent_environment_configs,
            version_id,
            "dataset version",
        )
    )


def _standard_http_error(exc: RepositoryError) -> HTTPException:
    if str(exc) == "这一类已经有提示词标准":
        return HTTPException(status_code=409, detail=str(exc))
    return HTTPException(status_code=404, detail="evaluation standard not found")


@router.get("/projects/{project_id}/evaluation-standards")
def list_evaluation_standards(
    repository: PostgresRepository = Depends(get_repository),
) -> list[dict]:
    return repository.list_evaluation_standards()


@router.post("/projects/{project_id}/evaluation-standards")
def create_evaluation_standard(
    payload: EvaluationStandardRequest,
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    try:
        require_scoring_case_type(payload.caseType)
        prompt = require_prompt(payload.promptTemplate)
        return repository.create_evaluation_standard(
            name=payload.name.strip(),
            case_type=payload.caseType,
            prompt_template=prompt,
            standard_text=payload.standard.strip(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RepositoryError as exc:
        raise _standard_http_error(exc) from exc
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="同一类下已有同名标准") from exc


@router.patch("/projects/{project_id}/evaluation-standards/{standard_id}")
def update_evaluation_standard(
    standard_id: str,
    payload: EvaluationStandardUpdateRequest,
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    try:
        prompt = None if payload.promptTemplate is None else require_prompt(payload.promptTemplate)
        if payload.caseType is not None:
            require_scoring_case_type(payload.caseType)
        return repository.update_evaluation_standard(
            standard_id,
            name=None if payload.name is None else payload.name.strip(),
            case_type=payload.caseType,
            prompt_template=prompt,
            standard_text=None if payload.standard is None else payload.standard.strip(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RepositoryError as exc:
        raise _standard_http_error(exc) from exc
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="同一类下已有同名标准") from exc


@router.delete(
    "/projects/{project_id}/evaluation-standards/{standard_id}",
    status_code=204,
)
def delete_evaluation_standard(
    standard_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> None:
    try:
        repository.delete_evaluation_standard(standard_id)
    except RepositoryError as exc:
        raise HTTPException(status_code=404, detail="evaluation standard not found") from exc


@router.get("/projects/{project_id}/judge-configs")
def list_judge_configs(
    repository: PostgresRepository = Depends(get_repository),
) -> list[dict]:
    return repository.list_judge_configs()


@router.post("/projects/{project_id}/workspace/bootstrap")
def bootstrap_workspace(
    payload: WorkspaceBootstrapRequest,
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        return service.bootstrap_candidate_workspace(kind=payload.kind)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/projects/{project_id}/judge-configs")
def create_judge_config(
    payload: JudgeConfigRequest,
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        config = service.create_judge_config(
            name=payload.name,
            provider_version_id=payload.providerVersionId,
            model=payload.model,
            prompt_template=payload.promptTemplate,
            generation_params=payload.generationParams,
            response_schema=payload.responseSchema,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return config.model_dump(mode="json")


@router.post("/projects/{project_id}/rag/compatibility-checks")
def check_rag_compatibility(
    payload: RagCompatibilityRequest,
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        return service.rag_compatibility(
            benchmark_version_id=payload.benchmarkVersionId,
            target_version_id=payload.targetVersionId,
            rag_mode=payload.ragMode,
            evaluator_version_ids=payload.evaluatorVersionIds,
            judge_config_version_ids=payload.judgeConfigVersionIds,
        )
    except (RepositoryError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/projects/{project_id}/agent/compatibility-checks")
def check_agent_compatibility(
    payload: AgentCompatibilityRequest,
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        return service.agent_compatibility(
            benchmark_version_id=payload.benchmarkVersionId,
            target_version_id=payload.targetVersionId,
            evaluator_version_ids=payload.evaluatorVersionIds,
            judge_config_version_ids=payload.judgeConfigVersionIds,
        )
    except (RepositoryError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/projects/{project_id}/judge-configs/{config_id}/connection-tests")
async def test_judge_connection(
    config_id: str,
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        return await service.test_judge_connection(config_id)
    except RepositoryError as exc:
        raise HTTPException(status_code=404, detail="judge config not found") from exc


@router.get("/projects/{project_id}/task-flows")
def list_flows(project: Project = Depends(require_project)) -> dict:
    del project
    return {"data": list_task_flows()}


@router.post(
    "/projects/{project_id}/runs",
    response_model=RunCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_run(
    payload: RunCreateRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8)],
    service: EvalHubService = Depends(get_service),
) -> RunCreateResponse:
    try:
        run, trials = service.start_run(
            name=payload.name,
            experiment_name=payload.experimentName,
            experiment_allowed_changes=payload.experimentAllowedChanges,
            benchmark_version_id=payload.benchmarkVersionId,
            dataset_version_id=payload.datasetVersionId,
            target_version_id=payload.targetVersionId,
            evaluator_version_ids=payload.evaluatorVersionIds,
            judge_config_version_ids=payload.judgeConfigVersionIds,
            rag_mode=payload.ragMode,
            max_concurrency=payload.maxConcurrency,
            timeout_seconds=payload.timeoutSeconds,
            max_attempts=payload.maxAttempts,
            evaluator_max_attempts=payload.evaluatorMaxAttempts,
            seed=payload.seed,
            workflow_id=require_task_flow(payload.workflowId),
            idempotency_key=idempotency_key,
        )
    except (RepositoryError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return RunCreateResponse(
        id=run.id,
        status=run.status.value,
        totalTrials=len(trials),
        specHash=run.spec.manifest_sha256,
    )


@router.get("/projects/{project_id}/runs")
def list_runs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, alias="pageSize", ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    items = repository.list_runs(
        limit=page_size,
        offset=(page - 1) * page_size,
        status=status_filter,
    )
    total = repository.count_runs(status_filter)
    return _page(
        [item.model_dump(mode="json") for item in items],
        page,
        page_size,
        total,
    )


@router.get("/projects/{project_id}/runs/board")
def run_board(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, alias="pageSize", ge=1, le=100),
    lane: str | None = Query(default=None, pattern="^(AGENT|RAG|LLM|OTHER)$"),
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, max_length=200),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    service: EvalHubService = Depends(get_service),
) -> dict:
    return service.run_board(
        lane=lane,
        status=status_filter,
        query=q,
        newest_first=order == "desc",
        page=page,
        page_size=page_size,
    )


@router.get("/projects/{project_id}/runs/{run_id}")
def get_run(
    run_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    run = _not_found(repository.get_run, run_id, "run")
    return run.model_dump(mode="json")


@router.get("/projects/{project_id}/runs/{run_id}/progress")
def get_run_progress(
    run_id: str,
    service: EvalHubService = Depends(get_service),
) -> dict:
    return _not_found(service.run_progress, run_id, "run")


@router.delete("/projects/{project_id}/runs/{run_id}", status_code=204)
def delete_run(
    run_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> None:
    try:
        repository.delete_run(run_id)
    except RepositoryError as exc:
        message = str(exc)
        if "进行" in message:
            raise HTTPException(status_code=409, detail=message) from exc
        raise HTTPException(status_code=404, detail="run not found") from exc


@router.post("/projects/{project_id}/runs/{run_id}/cancel")
def cancel_run(
    run_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    try:
        cancelled = repository.cancel_run(run_id)
    except StateConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RepositoryError as exc:
        raise HTTPException(status_code=404, detail="run not found") from exc
    return {"runId": run_id, "cancelledTrials": cancelled}


@router.get("/projects/{project_id}/runs/{run_id}/trials")
def list_trials(
    run_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, alias="pageSize", ge=1, le=100),
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    repository.get_run(run_id)
    trials = [item.model_dump(mode="json") for item in repository.list_trials(run_id)]
    return _paginate(trials, page, page_size)


@router.get("/projects/{project_id}/runs/{run_id}/trials/{trial_id}")
def get_trial(
    run_id: str,
    trial_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    trial = next(
        (item for item in repository.list_trials(run_id) if item.id == trial_id),
        None,
    )
    if trial is None:
        raise HTTPException(status_code=404, detail="trial not found")
    return trial.model_dump(mode="json")


@router.get("/projects/{project_id}/execution-results/{execution_id}")
def get_execution(
    execution_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    execution = _not_found(repository.get_execution, execution_id, "execution result")
    return sanitize_value(execution.model_dump(mode="json"))


@router.get("/projects/{project_id}/traces")
def list_trace_records(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, alias="pageSize", ge=1, le=100),
    query: str | None = Query(default=None, alias="q", max_length=200),
    group_by: str | None = Query(default=None, alias="groupBy", pattern="^run$"),
    hide_legacy: bool = Query(default=False, alias="hideLegacy"),
    lane: str | None = Query(default=None, pattern="^(RAG|AGENT|LLM|OTHER)$"),
    service: EvalHubService = Depends(get_service),
) -> dict:
    return service.list_trace_records(
        page=page,
        page_size=page_size,
        query=query,
        group_by=group_by,
        hide_legacy=hide_legacy,
        lane=lane,
    )


@router.get("/projects/{project_id}/traces/{trace_id}")
def get_trace_record(
    trace_id: str,
    service: EvalHubService = Depends(get_service),
) -> dict:
    return sanitize_value(_not_found(service.get_trace_record, trace_id, "trace"))


@router.get("/projects/{project_id}/execution-results/{execution_id}/trace")
def get_trace(
    execution_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    trace = repository.get_trace(execution_id)
    if trace is None:
        raise HTTPException(status_code=404, detail="trace not found")
    return sanitize_value(trace.model_dump(mode="json"))


@router.get("/projects/{project_id}/runs/{run_id}/execution-results/{execution_id}/agent-trace")
def get_agent_trace(
    run_id: str,
    execution_id: str,
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        return service.agent_trace_view(
            run_id=run_id,
            execution_result_id=execution_id,
        )
    except (RepositoryError, ValueError) as exc:
        raise HTTPException(status_code=404, detail="agent trace not found") from exc


@router.get("/projects/{project_id}/execution-results/{execution_id}/batches")
def list_batches(
    execution_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> list[dict]:
    return [
        sanitize_value(batch.model_dump(mode="json"))
        for batch in repository.list_batches(execution_id)
    ]


@router.get("/projects/{project_id}/evaluation-batches/{batch_id}")
def get_batch(
    batch_id: str,
    repository: PostgresRepository = Depends(get_repository),
) -> dict:
    batch = _not_found(repository.get_batch, batch_id, "batch")
    return {
        "batch": sanitize_value(batch.model_dump(mode="json")),
        "attempts": [
            sanitize_value(item.model_dump(mode="json"))
            for item in repository.list_evaluation_attempts(batch_id)
        ],
        "results": [
            sanitize_value(item.model_dump(mode="json"))
            for item in repository.list_results(batch_id)
        ],
    }


@router.post(
    "/projects/{project_id}/runs/{run_id}/rescore",
    status_code=status.HTTP_202_ACCEPTED,
)
def rescore_run(
    run_id: str,
    payload: RescoreRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8)],
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        return service.rescore(
            run_id=run_id,
            execution_result_id=payload.executionResultId,
            evaluator_version_ids=payload.evaluatorVersionIds,
            idempotency_key=idempotency_key,
            judge_config_version_id=payload.judgeConfigVersionId,
        )
    except (RepositoryError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post(
    "/projects/{project_id}/runs/{run_id}/judge-scores",
    status_code=status.HTTP_202_ACCEPTED,
)
def judge_score_run(
    run_id: str,
    payload: JudgeScoreRequest,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8)],
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        return service.judge_score_run(
            run_id=run_id,
            standard_id=payload.standardId,
            idempotency_key=idempotency_key,
        )
    except (RepositoryError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/projects/{project_id}/runs/{run_id}/judge-scores")
def list_judge_scores(
    run_id: str,
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        return {"data": sanitize_value(service.judge_scores(run_id))}
    except RepositoryError as exc:
        raise HTTPException(status_code=404, detail="run not found") from exc


@router.post("/projects/{project_id}/runs/{run_id}/analysis")
async def analyze_run(
    run_id: str,
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        return sanitize_value(await service.analyze_run(run_id))
    except RepositoryError as exc:
        raise HTTPException(status_code=404, detail="run not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/projects/{project_id}/runs/{run_id}/report")
def get_report(
    run_id: str,
    service: EvalHubService = Depends(get_service),
) -> dict:
    return sanitize_value(_not_found(service.run_report, run_id, "summary"))


@router.get("/projects/{project_id}/runs/{run_id}/diagnosis")
def get_diagnosis(
    run_id: str,
    baseline_run_id: str | None = Query(default=None, alias="baselineRunId"),
    service: EvalHubService = Depends(get_service),
) -> dict:
    try:
        return sanitize_value(
            service.run_diagnosis(run_id, baseline_run_id=baseline_run_id)
        )
    except RepositoryError as exc:
        raise HTTPException(status_code=404, detail="run not found") from exc


@router.get("/projects/{project_id}/runs/{run_id}/agent-stability")
def get_agent_stability(
    run_id: str,
    service: EvalHubService = Depends(get_service),
) -> dict:
    return sanitize_value(_not_found(service.run_agent_stability, run_id, "run"))


@router.get("/projects/{project_id}/runs/{run_id}/agent-failures")
def get_agent_failures(
    run_id: str,
    service: EvalHubService = Depends(get_service),
) -> list[dict]:
    return sanitize_value(
        _not_found(service.run_agent_attributions, run_id, "run")
    )


@router.get("/projects/{project_id}/runs/{run_id}/agent-report")
def get_agent_report(
    run_id: str,
    service: EvalHubService = Depends(get_service),
) -> dict:
    return sanitize_value(_not_found(service.run_agent_report, run_id, "summary"))


@router.get("/projects/{project_id}/runs/{run_id}/trace-analysis")
def get_trace_analysis(
    run_id: str,
    service: EvalHubService = Depends(get_service),
) -> dict:
    return sanitize_value(_not_found(service.run_trace_analysis, run_id, "run"))


@router.get("/projects/{project_id}/runs/{run_id}/attributions")
def get_run_attributions(
    run_id: str,
    service: EvalHubService = Depends(get_service),
) -> list[dict]:
    return sanitize_value(_not_found(service.run_attributions, run_id, "run"))


@router.get("/projects/{project_id}/experiments/compare-runs")
def compare_runs(
    left_run_id: str = Query(alias="leftRunId"),
    right_run_id: str = Query(alias="rightRunId"),
    service: EvalHubService = Depends(get_service),
) -> dict:
    return _not_found(service.compare_runs, left_run_id, "left run", right_run_id)


@router.get("/projects/{project_id}/experiments/compare-batches")
def compare_batches(
    left_batch_id: str = Query(alias="leftBatchId"),
    right_batch_id: str = Query(alias="rightBatchId"),
    service: EvalHubService = Depends(get_service),
) -> dict:
    return _not_found(
        service.compare_batches,
        left_batch_id,
        "evaluation batch",
        right_batch_id,
    )


@router.get("/projects/{project_id}/experiments/sample-diff")
def sample_diff(
    left_batch_id: str = Query(alias="leftBatchId"),
    right_batch_id: str = Query(alias="rightBatchId"),
    service: EvalHubService = Depends(get_service),
) -> list[dict]:
    return sanitize_value(
        _not_found(
            service.sample_score_diff,
            left_batch_id,
            "evaluation batch",
            right_batch_id,
        )
    )


def _paginate(items: list, page: int, page_size: int) -> dict:
    return _page(items[(page - 1) * page_size : page * page_size], page, page_size, len(items))


def _page(items: list, page: int, page_size: int, total: int) -> dict:
    return {
        "data": items,
        "pagination": {
            "page": page,
            "pageSize": page_size,
            "hasMore": page * page_size < total,
            "total": total,
        },
    }


def _not_found(function, identifier: str, label: str, *args):
    try:
        return function(identifier, *args)
    except RepositoryError as exc:
        raise HTTPException(status_code=404, detail=f"{label} not found") from exc
