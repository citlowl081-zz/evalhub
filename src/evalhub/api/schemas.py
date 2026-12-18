from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from evalhub.domain.models import RagEvaluationMode, StrictModel


class ProjectCreateRequest(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(default="未分类", min_length=1, max_length=80)


class LoginRequest(StrictModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


class LoginResponse(StrictModel):
    token: str
    username: str


class WorkspaceProjectResponse(StrictModel):
    id: str
    name: str
    category: str
    created_at: datetime


class ProjectCreateResponse(StrictModel):
    id: str
    name: str
    token: str


class DatasetCreateRequest(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    kind: str = "CUSTOM"
    description: str | None = None


class DatasetCreateResponse(StrictModel):
    id: str
    name: str


class DatasetUpdateRequest(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    kind: str | None = Field(default=None, min_length=1, max_length=32)
    description: str | None = None


class DatasetCaseUpdateRequest(StrictModel):
    query: str | None = None
    fields: dict[str, str | int | float | bool | None] = Field(default_factory=dict)


class DatasetCaseCreateRequest(StrictModel):
    caseKey: str = Field(min_length=1, max_length=200)
    caseType: Literal["RAG", "AGENT", "LLM"] = "LLM"
    query: str = Field(min_length=1)
    fields: dict[str, str] = Field(default_factory=dict)


class PublishResponse(StrictModel):
    status: str = "PUBLISHED"
    versionId: str


class TargetCreateRequest(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    targetType: str = "CUSTOM"


class TargetVersionRequest(StrictModel):
    adapterName: str
    adapterConfig: dict[str, Any] = Field(default_factory=dict)
    capabilities: list[str] = Field(default_factory=list)
    publish: bool = True


class BenchmarkCreateRequest(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    benchmarkType: str = "MIXED"
    description: str | None = None


class BenchmarkVersionRequest(StrictModel):
    datasetVersionId: str
    evaluatorNames: list[str] = Field(min_length=1)
    trialsPerCase: int = Field(default=1, ge=1, le=100)
    thresholdPolicy: dict[str, Any] = Field(default_factory=dict)
    ragMode: RagEvaluationMode | None = None
    publish: bool = True


class ModelProviderCreateRequest(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    purpose: str
    caseType: Literal["RAG", "LLM", "AGENT"] | None = None


class ModelProviderUpdateRequest(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    caseType: Literal["RAG", "LLM", "AGENT"] | None = None


class EvaluationStandardRequest(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    caseType: Literal["RAG", "LLM", "AGENT"]
    promptTemplate: str
    standard: str = Field(min_length=1, max_length=4000)


class EvaluationStandardUpdateRequest(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    caseType: Literal["RAG", "LLM", "AGENT"] | None = None
    promptTemplate: str | None = None
    standard: str | None = Field(default=None, min_length=1, max_length=4000)


class ModelProviderVersionRequest(StrictModel):
    providerName: str = "openai-compatible"
    baseUrl: str
    modelId: str
    modelVersion: str | None = None
    secretRef: str
    timeoutSeconds: float = Field(default=60, gt=0, le=86400)
    maxTokens: int | None = Field(default=None, ge=1)
    temperature: float | None = Field(default=None, ge=0, le=2)
    maxConcurrency: int = Field(default=4, ge=1, le=256)
    maxRetries: int = Field(default=1, ge=0, le=10)
    embeddingDimensions: int | None = Field(default=None, ge=1)
    allowedHosts: list[str] = Field(default_factory=list)
    capabilities: list[str] = Field(default_factory=list)
    extraParams: dict[str, Any] = Field(default_factory=dict)


class JudgeConfigRequest(StrictModel):
    name: str
    providerVersionId: str | None = None
    model: str
    promptTemplate: str
    generationParams: dict[str, Any] = Field(default_factory=dict)
    responseSchema: dict[str, Any]


class RunCreateRequest(StrictModel):
    name: str | None = Field(default=None, max_length=200)
    experimentName: str | None = None
    experimentAllowedChanges: list[str] | None = None
    datasetVersionId: str | None = None
    benchmarkVersionId: str | None = None
    targetVersionId: str
    evaluatorVersionIds: list[str] | None = None
    judgeConfigVersionIds: list[str] | None = None
    ragMode: RagEvaluationMode | None = None
    maxConcurrency: int = Field(default=4, ge=1, le=64)
    timeoutSeconds: float = Field(default=60, gt=0, le=86400)
    maxAttempts: int = Field(default=2, ge=1, le=10)
    evaluatorMaxAttempts: int = Field(default=1, ge=1, le=10)
    seed: int = 42
    workflowId: str | None = None


class RunCreateResponse(StrictModel):
    id: str
    status: str
    totalTrials: int
    specHash: str


class RescoreRequest(StrictModel):
    executionResultId: str
    evaluatorVersionIds: list[str] = Field(min_length=1)
    judgeConfigVersionId: str | None = None


class JudgeScoreRequest(StrictModel):
    standardId: str | None = None


class RagCompatibilityRequest(StrictModel):
    benchmarkVersionId: str
    targetVersionId: str
    ragMode: RagEvaluationMode | None = None
    evaluatorVersionIds: list[str] | None = None
    judgeConfigVersionIds: list[str] | None = None


class WorkspaceBootstrapRequest(StrictModel):
    kind: Literal["rag", "rag_demo", "agent", "agent_demo"]


class AgentCompatibilityRequest(StrictModel):
    benchmarkVersionId: str
    targetVersionId: str
    evaluatorVersionIds: list[str] | None = None
    judgeConfigVersionIds: list[str] | None = None


class ErrorBody(StrictModel):
    code: str
    message: str
    requestId: str | None = None
    details: Any = None


class ErrorResponse(StrictModel):
    error: ErrorBody


class Pagination(StrictModel):
    page: int
    pageSize: int
    hasMore: bool
