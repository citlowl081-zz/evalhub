from __future__ import annotations

from typing import Any

from pydantic import Field

from evalhub.domain.models import StrictModel


class ProjectCreateRequest(StrictModel):
    name: str = Field(min_length=1, max_length=200)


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
    publish: bool = True


class JudgeConfigRequest(StrictModel):
    name: str
    model: str
    promptTemplate: str
    generationParams: dict[str, Any] = Field(default_factory=dict)
    responseSchema: dict[str, Any]


class RunCreateRequest(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    benchmarkVersionId: str
    targetVersionId: str
    evaluatorVersionIds: list[str] | None = None
    judgeConfigVersionIds: list[str] | None = None
    maxConcurrency: int = Field(default=4, ge=1, le=64)
    timeoutSeconds: float = Field(default=60, gt=0, le=86400)
    maxAttempts: int = Field(default=2, ge=1, le=10)
    evaluatorMaxAttempts: int = Field(default=1, ge=1, le=10)
    seed: int = 42


class RunCreateResponse(StrictModel):
    id: str
    status: str
    totalTrials: int
    specHash: str


class RescoreRequest(StrictModel):
    executionResultId: str
    evaluatorVersionIds: list[str] = Field(min_length=1)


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
