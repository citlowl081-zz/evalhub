from __future__ import annotations

import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from evalhub.api.routes import router
from evalhub.config import Settings, settings
from evalhub.persistence.db import create_database_engine, create_session_factory


def create_app(
    *,
    session_factory=None,
    app_settings: Settings = settings,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI):
        if session_factory is None:
            engine = create_database_engine(app_settings.database_url)
            application.state.engine = engine
            application.state.session_factory = create_session_factory(engine)
        else:
            application.state.engine = None
            application.state.session_factory = session_factory
        yield
        if application.state.engine is not None:
            application.state.engine.dispose()

    application = FastAPI(
        title="EvalHub API",
        version="0.2.0",
        lifespan=lifespan,
    )
    application.include_router(router)

    @application.middleware("http")
    async def security_and_request_id(request: Request, call_next):
        request_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "request validation failed",
                    "requestId": request.state.request_id,
                    "details": exc.errors(),
                }
            },
        )

    @application.exception_handler(HTTPException)
    async def http_error_handler(request: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail
        if isinstance(detail, dict):
            body = detail
        else:
            body = {"code": f"HTTP_{exc.status_code}", "message": str(detail)}
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    **body,
                    "requestId": request.state.request_id,
                }
            },
        )

    return application


app = create_app()
