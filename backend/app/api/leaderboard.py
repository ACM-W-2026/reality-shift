from fastapi import APIRouter, Request, Response

from app.api.game import Bearer
from app.api.organiser import snapshot_connection
from app.engine.errors import conflict
from app.schemas.game import Leaderboard
from app.services.limits import client_ip, limit
from app.services.rankings import csv_text, leaderboard
from app.services.sessions import current_event, identity, open_db

router = APIRouter(prefix="/api/v1", tags=["leaderboard"])


@router.get("/leaderboard", response_model=Leaderboard)
def board(request: Request, bearer: Bearer):
    # Many viewers can share the venue NAT. Keep an independent per-viewer cap.
    limit(request, "leaderboard_ip", client_ip(request), 3200, 3200)
    with open_db(request) as db:
        snapshot_connection(db)
        event = current_event(db, request)
        actor = identity(db, event, bearer)
        limit(request, "leaderboard_session", actor.id, 75, 75)
        return leaderboard(db, event, actor.role)


@router.get(
    "/organiser/results.csv",
    response_class=Response,
    responses={200: {"content": {"text/csv": {"schema": {"type": "string"}}}}},
)
def results(request: Request, bearer: Bearer):
    limit(request, "organiser_read_ip", client_ip(request), 600, 600)
    with open_db(request) as db:
        snapshot_connection(db)
        event = current_event(db, request)
        identity(db, event, bearer, role="organiser")
        if not event.finalized_at:
            raise conflict(
                "results_provisional", "Finalize the event before exporting results."
            )
        rows = leaderboard(db, event, "organiser").entries
    return Response(
        csv_text(
            (
                "rank",
                "team",
                "total_score",
                "deep_dive_depth",
                "elapsed_ms",
                "hints_used",
            ),
            (
                (
                    row.rank,
                    row.team_handle,
                    row.total,
                    row.depth,
                    row.elapsed_ms,
                    row.hints_used,
                )
                for row in rows
            ),
        ),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="reality-shift-results.csv"'
        },
    )
