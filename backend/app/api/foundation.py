import asyncio
import json
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.engine.errors import GameError
from app.schemas.common import ErrorResponse, error_response
from app.services.sessions import current_event

router = APIRouter()
dev_router = APIRouter(prefix="/dev")


class LiveStatus(BaseModel):
    status: Literal["ok"] = "ok"


class ReadyStatus(LiveStatus):
    database: Literal["connected"] = "connected"


@router.get("/health/live")
def liveness() -> LiveStatus:
    return LiveStatus()


@router.get(
    "/health/ready",
    response_model=ReadyStatus,
    responses={503: {"model": ErrorResponse}},
)
def readiness(request: Request) -> ReadyStatus | JSONResponse:
    engine = request.app.state.engine
    if engine is not None:
        try:
            with engine.connect() as connection:
                if request.app.state.settings.protected_runtime:
                    revisions = (
                        connection.execute(
                            text("SELECT version_num FROM alembic_version")
                        )
                        .scalars()
                        .all()
                    )
                    if revisions != [request.app.state.migration_head]:
                        return error_response(
                            503, "game_unavailable", "Game is temporarily unavailable."
                        )
                    with Session(bind=connection) as db:
                        current_event(db, request)
                else:
                    connection.execute(text("SELECT 1"))
            return ReadyStatus()
        except GameError as error:
            return error_response(error.status, error.code, error.message)
        except SQLAlchemyError:
            pass
    return error_response(503, "database_unavailable", "Database is unavailable.")


@dev_router.get("/stream", response_class=StreamingResponse)
async def stream(request: Request):
    async def frames():
        yield ": development stream\n\n"
        for sequence in (1, 2):
            if await request.is_disconnected():
                return
            payload = {
                "sequence": sequence,
                "server_time": datetime.now(UTC).isoformat(),
            }
            yield f"event: smoke\ndata: {json.dumps(payload)}\n\n"
            await asyncio.sleep(0.05)

    return StreamingResponse(
        frames(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
    )
