from typing import Annotated

from fastapi import APIRouter, Query, Request
from starlette.concurrency import run_in_threadpool

from app.api.game import Bearer
from app.schemas.operations import (
    OrganiserCommand,
    OrganiserResult,
    OrganiserState,
    ReviewStatus,
    ReviewView,
)
from app.services.limits import client_ip, limit
from app.services.organiser import execute, read_reviews, read_snapshot
from app.services.sessions import current_event, identity, open_db

router = APIRouter(prefix="/api/v1/organiser", tags=["organiser"])


def snapshot_connection(db):
    db.connection(execution_options={"isolation_level": "REPEATABLE READ"})


def read_state(request: Request, bearer: str | None):
    with open_db(request) as db:
        snapshot_connection(db)
        event = current_event(db, request)
        identity(db, event, bearer, role="organiser")
        return event.id, read_snapshot(
            db, event, list(request.app.state.operation_errors)[-20:][::-1]
        )


@router.get("/state", response_model=OrganiserState)
async def state(request: Request, bearer: Bearer):
    limit(request, "organiser_read_ip", client_ip(request), 600, 600)
    event_id, snapshot = await run_in_threadpool(read_state, request, bearer)
    hub = request.app.state.broadcast
    for team in snapshot.teams:
        team.stream_connected = team.session_active and hub.team_connected(
            event_id, team.team_id
        )
    return snapshot


@router.get("/reviews", response_model=list[ReviewView])
def reviews(
    request: Request,
    bearer: Bearer,
    status: ReviewStatus | None = "pending",
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
):
    limit(request, "organiser_read_ip", client_ip(request), 600, 600)
    with open_db(request) as db:
        snapshot_connection(db)
        event = current_event(db, request)
        identity(db, event, bearer, role="organiser")
        return read_reviews(db, event, status, offset)


@router.post("/actions", response_model=OrganiserResult)
def actions(request: Request, bearer: Bearer, body: OrganiserCommand):
    limit(request, "organiser_mutation_ip", client_ip(request), 60, 60)
    return execute(request, bearer, body)
