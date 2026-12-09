import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.api.foundation import dev_router, router
from app.core.db import build_engine
from app.core.settings import Settings
from app.schemas.common import error_response

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None):
    settings = settings or Settings()
    production = settings.app_env == "production"

    @asynccontextmanager
    async def lifespan(api):
        engine = build_engine(settings)
        api.state.engine = engine
        try:
            yield
        finally:
            if engine is not None:
                engine.dispose()

    api = FastAPI(
        title="Reality Shift",
        lifespan=lifespan,
        docs_url=None if production else "/docs",
        redoc_url=None,
        openapi_url=None if production else "/openapi.json",
    )
    api.include_router(router)
    if settings.app_env == "development":
        api.include_router(dev_router)

    @api.exception_handler(HTTPException)
    async def handle_http_error(_request, exc):
        messages = {
            401: ("unauthenticated", "Authentication required."),
            403: ("forbidden", "Access denied."),
            404: ("not_found", "Resource not found."),
            405: ("method_not_allowed", "Method not allowed."),
        }
        code, message = messages.get(
            exc.status_code, ("request_failed", "Request failed.")
        )
        return error_response(exc.status_code, code, message, exc.headers)

    @api.exception_handler(RequestValidationError)
    async def handle_validation_error(_request, _exc):
        return error_response(422, "invalid_request", "Request validation failed.")

    class SecurityMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request: Request, call_next):
            try:
                response = await call_next(request)
            except Exception:  # noqa: BLE001 - sanitize unexpected request failures
                logger.error("Unhandled request failure")
                response = error_response(
                    500, "internal_error", "Unexpected server error."
                )
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["Permissions-Policy"] = (
                "camera=(), microphone=(), geolocation=()"
            )
            if production:
                response.headers["Strict-Transport-Security"] = "max-age=31536000"
                response.headers["Content-Security-Policy"] = (
                    "default-src 'none'; frame-ancestors 'none'"
                )
            return response

    wrapped = SecurityMiddleware(api)
    return CORSMiddleware(
        wrapped,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Retry-After"],
    )


app = create_app()
