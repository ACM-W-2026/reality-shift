from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.api.game import Bearer
from app.engine.errors import missing
from app.engine.gameplay import Investigation
from app.models import Recovery, Team
from app.schemas.operations import (
    OrganiserCommand,
    OrganiserResult,
    OrganiserState,
    ReviewStatus,
    ReviewView,
)
from app.services.limits import client_ip, limit
from app.services.organiser import execute, read_reviews, read_snapshot
from app.services.sessions import current_event, identity, now_utc, open_db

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


@router.get("/participants/{team_id}/final-report")
def final_report(request: Request, response: Response, bearer: Bearer, team_id: UUID):
    limit(request, "organiser_read_ip", client_ip(request), 600, 600)
    response.headers["Cache-Control"] = "no-store"
    with open_db(request) as db:
        snapshot_connection(db)
        event = current_event(db, request)
        identity(db, event, bearer, role="organiser")
        team = db.scalar(
            select(Team).where(Team.id == team_id, Team.event_id == event.id)
        )
        if team is None or team.completed_at is None:
            raise missing()
        pack = request.app.state.pack
        investigation = Investigation(db, team, event, pack, now_utc())
        snapshot = investigation.snapshot()
        return {
            "participant_id": team.id,
            "participant": team.display_name,
            "report": snapshot.final_report,
            "decisions": snapshot.decisions,
            "score": snapshot.score,
            "progress": snapshot.progress,
            "components": dict(investigation.components),
            "dijkstra_mistakes": investigation.progress["dijkstra"].step_state.get(
                "mistakes", 0
            ),
            "recoveries": [
                {
                    "puzzle_id": row.puzzle_id,
                    "kind": row.kind,
                    "points_delta": row.points_delta,
                    "occurred_at": row.occurred_at,
                }
                for row in investigation.rows(Recovery)
            ],
        }
