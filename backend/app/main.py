import asyncio
import logging
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path

from alembic.script import ScriptDirectory
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import DBAPIError, TimeoutError
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException

from app.api import auth, evidence, game, leaderboard, organiser
from app.api.foundation import dev_router, router
from app.core.db import build_engine
from app.core.settings import Settings
from app.engine import streams
from app.engine.broadcast import Broadcast
from app.engine.errors import GameError
from app.engine.http import BodyLimit
from app.engine.private_storage import verify_private_asset
from app.schemas.common import error_response
from app.services.content import load_pack
from app.services.limits import RateLimits
from app.services.sessions import now_utc

logger = logging.getLogger(__name__)


class SecurityHeaders:
    def __init__(self, app, environment):
        self.app = app
        self.environment = environment

    async def __call__(self, scope, receive, send):
        async def secure_send(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Permissions-Policy"] = (
                    "camera=(), microphone=(), geolocation=()"
                )
                if scope["path"].startswith("/api/v1"):
                    headers.setdefault("Cache-Control", "private, no-store")
                if self.environment in {"staging", "production", "lan"}:
                    if scope["path"] == "/health/ready":
                        headers["X-Reality-Shift-Environment"] = self.environment
                    headers["Content-Security-Policy"] = (
                        "default-src 'none'; frame-ancestors 'none'"
                    )
                    if self.environment in {"staging", "production"}:
                        headers["Strict-Transport-Security"] = "max-age=31536000"
            await send(message)

        await self.app(scope, receive, secure_send)


def create_app(settings: Settings | None = None):
    settings = settings or Settings()
    protected_runtime = settings.protected_runtime

    @asynccontextmanager
    async def lifespan(api):
        engine = build_engine(settings)
        api.state.engine = engine
        api.state.settings = settings
        api.state.migration_head = (
            ScriptDirectory(
                str(Path(__file__).resolve().parents[1] / "migrations")
            ).get_current_head()
            if protected_runtime
            else None
        )
        api.state.limits = RateLimits()
        api.state.operation_errors = deque(maxlen=40)
        api.state.broadcast = Broadcast(asyncio.get_running_loop(), settings)
        try:
            if settings.app_env == "staging":
                required = (
                    settings.supabase_url,
                    settings.supabase_service_role_key,
                    settings.pack_storage_bucket,
                    settings.pack_storage_object,
                    settings.synthetic_pack_release,
                    settings.synthetic_asset_sha256,
                    settings.synthetic_pack_fingerprint,
                )
                if (
                    not all(required)
                    or not settings.private_data_dir.is_absolute()
                    or settings.private_data_dir.name != settings.synthetic_pack_release
                    or settings.pack_storage_object
                    != f"synthetic/{settings.synthetic_pack_release}/assets/briefing.txt"
                ):
                    raise ValueError("Incomplete private synthetic pack configuration")
                verify_private_asset(
                    settings.private_data_dir,
                    settings.synthetic_pack_release,
                    settings.synthetic_asset_sha256,
                )
            api.state.pack = (
                load_pack(
                    settings.private_data_dir,
                    synthetic=settings.enable_synthetic,
                    partial_rehearsal=settings.enable_partial_rehearsal,
                )
                if settings.event_slug
                else None
            )
            if (
                settings.app_env == "staging"
                and api.state.pack.fingerprint != settings.synthetic_pack_fingerprint
            ):
                raise ValueError("Synthetic pack fingerprint mismatch")
        except Exception:  # noqa: BLE001 - never log private pack validation inputs
            if engine is not None:
                engine.dispose()
            raise RuntimeError(
                "Could not load or validate the configured event pack"
            ) from None
        try:
            yield
        finally:
            if engine is not None:
                engine.dispose()

    api = FastAPI(
        title="Reality Shift",
        lifespan=lifespan,
        docs_url=None if protected_runtime else "/docs",
        redoc_url=None if protected_runtime else "/redoc",
        openapi_url=None if protected_runtime else "/openapi.json",
    )
    for routes in (
        router,
        auth.router,
        game.router,
        evidence.router,
        streams.router,
        organiser.router,
        leaderboard.router,
    ):
        api.include_router(routes)
    if settings.app_env == "development":
        api.include_router(dev_router)

    @api.exception_handler(GameError)
    async def handle_game_error(_request, exc):
        return error_response(exc.status, exc.code, exc.message, exc.headers)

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

    @api.exception_handler(DBAPIError)
    @api.exception_handler(TimeoutError)
    async def database_error(_request, exc):
        logger.error("Database operation failed (%s)", type(exc).__name__)
        api.state.operation_errors.append(("database_unavailable", now_utc()))
        return error_response(503, "database_unavailable", "Database is unavailable.")

    class SafeErrors:
        # Handle before Starlette's ServerErrorMiddleware re-raises to the ASGI server.
        def __init__(self, app):
            self.app = app

        async def __call__(self, scope, receive, send):
            started = False

            async def track(message):
                nonlocal started
                if message["type"] == "http.response.start":
                    started = True
                await send(message)

            if scope["type"] != "http":
                await self.app(scope, receive, send)
                return
            try:
                await self.app(scope, receive, track)
            except Exception as exc:  # noqa: BLE001 - suppress credentials and private data
                logger.error("Unhandled request failure (%s)", type(exc).__name__)
                api.state.operation_errors.append(("internal_error", now_utc()))
                if started:
                    await send({"type": "http.response.body", "body": b""})
                else:
                    response = error_response(
                        500, "internal_error", "Unexpected server error."
                    )
                    await response(scope, receive, send)

    api.add_middleware(SafeErrors)
    wrapped = SecurityHeaders(BodyLimit(api, settings.max_body_bytes), settings.app_env)
    return CORSMiddleware(
        wrapped,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Retry-After"],
    )


app = create_app()
