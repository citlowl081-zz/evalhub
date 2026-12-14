from __future__ import annotations

import hashlib

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, sessionmaker

from evalhub.config import Settings, settings
from evalhub.domain.models import Project
from evalhub.persistence.postgres import PostgresRepository
from evalhub.services.evalhub import EvalHubService

bearer = HTTPBearer(auto_error=False)


def get_settings() -> Settings:
    return settings


def get_session_factory(request: Request) -> sessionmaker[Session]:
    return request.app.state.session_factory


def require_admin(
    x_admin_token: str = Header(default="", alias="X-Admin-Token"),
    app_settings: Settings = Depends(get_settings),
) -> None:
    if x_admin_token != app_settings.admin_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN", "message": "admin token required"},
        )


def require_operator(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session_factory: sessionmaker[Session] = Depends(get_session_factory),
) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "UNAUTHORIZED", "message": "login required"},
        )
    token_hash = hashlib.sha256(credentials.credentials.encode()).hexdigest()
    username = PostgresRepository.operator_username(session_factory, token_hash)
    if username is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "invalid session"},
        )
    return username


def require_project(
    project_id: str,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session_factory: sessionmaker[Session] = Depends(get_session_factory),
) -> Project:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "UNAUTHORIZED", "message": "Bearer project token required"},
        )
    token_hash = hashlib.sha256(credentials.credentials.encode()).hexdigest()
    if PostgresRepository.operator_username(session_factory, token_hash) is not None:
        project = PostgresRepository.project_by_id(session_factory, project_id)
        if project is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "PROJECT_NOT_FOUND", "message": "project not found"},
            )
        return project
    project = PostgresRepository.project_by_token_hash(session_factory, token_hash)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "invalid project token"},
        )
    if project.id != project_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "PROJECT_MISMATCH", "message": "project token mismatch"},
        )
    return project


def get_repository(
    project_id: str,
    project: Project = Depends(require_project),
    session_factory: sessionmaker[Session] = Depends(get_session_factory),
) -> PostgresRepository:
    del project
    return PostgresRepository(session_factory, project_id)


def get_service(
    repository: PostgresRepository = Depends(get_repository),
    app_settings: Settings = Depends(get_settings),
) -> EvalHubService:
    return EvalHubService(repository, settings=app_settings)


def get_bootstrap_service(
    session_factory: sessionmaker[Session] = Depends(get_session_factory),
    app_settings: Settings = Depends(get_settings),
) -> EvalHubService:
    return EvalHubService(
        PostgresRepository(session_factory, "bootstrap"),
        settings=app_settings,
    )
