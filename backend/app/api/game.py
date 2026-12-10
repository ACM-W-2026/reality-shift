import hashlib
import json
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.auth import token
from app.engine.errors import conflict, invalid_answer
from app.engine.gameplay import Investigation
from app.models import IdempotencyRecord
from app.schemas import game
from app.services.limits import client_ip, limit
from app.services.sessions import current_event, identity, now_utc, open_db

router = APIRouter(prefix="/api/v1", tags=["game"])
Bearer = Annotated[str | None, Depends(token)]


def load_game(db, request, bearer):
    event = current_event(db, request, lock=True)
    active = identity(db, event, bearer, role="team", lock=True)
    return active, Investigation(
        db, active.actor, event, request.app.state.pack, now_utc()
    )


def publish(request, investigation, state):
    deadlines = [
        timer.deadline_at
        for timer in (
            state.round_timer,
            state.question.timer if state.question else None,
        )
        if timer is not None and timer.status == "running"
    ]
    request.app.state.broadcast.changed(
        investigation.event.id,
        state.team_id,
        state.revision,
        min(deadlines, default=None),
    )


def team_snapshot(request, bearer):
    with open_db(request) as db, db.begin():
        active, investigation = load_game(db, request, bearer)
        investigation.reconcile_deadline()
        changed = bool(investigation.changes)
        if changed:
            investigation.reserve_revision(None)
        state = investigation.snapshot()
    if changed:
        publish(request, investigation, state)
    return active, state


@router.get("/state", response_model=game.TeamState)
def state(request: Request, bearer: Bearer):
    limit(request, "state_ip", client_ip(request), 1200, 1200)
    return team_snapshot(request, bearer)[1]


def digest_for(action, puzzle_id, body):
    encoded = json.dumps(
        ["POST", action, puzzle_id, body.model_dump(mode="json")],
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(encoded.encode()).hexdigest()


def mutate(request, bearer, action, body, puzzle_id=None):
    limit(request, "mutation_ip", client_ip(request), 1200, 1200)
    try:
        digest = digest_for(action, puzzle_id, body)
    except (ValueError, RecursionError):
        raise invalid_answer() from None
    with open_db(request) as db, db.begin():
        active, investigation = load_game(db, request, bearer)
        team = investigation.team
        limit(request, "mutation_team", team.id, 65, 90)
        key = (investigation.event.id, team.id, body.request_id)
        replay = db.get(IdempotencyRecord, key)
        if replay is not None:
            if replay.digest != digest:
                raise conflict(
                    "idempotency_conflict",
                    "Request ID already used for another command.",
                )
            return replay.result["payload"]

        investigation.reconcile_deadline()
        deadline_expired = bool(investigation.changes)
        if not deadline_expired:
            if body.expected_revision != team.revision:
                raise conflict(
                    "stale_revision",
                    "Your investigation changed. Refresh before retrying.",
                )
            if team.paused_remaining_ms is not None or team.paused_step_ms is not None:
                raise conflict(
                    "timer_paused", "An organiser paused your investigation."
                )
            if investigation.event.submissions_frozen:
                raise conflict(
                    "event_frozen", "Participant commands are currently suspended."
                )
            if action == "decide":
                result = investigation.decide(body)
            elif action == "submit":
                result = investigation.submit(puzzle_id, body)
            else:
                result = getattr(investigation, action)(puzzle_id)
            investigation.reconcile_deadline()

        investigation.reserve_revision(None if deadline_expired else active.actor.id)
        state = investigation.snapshot()
        if not deadline_expired:
            snapshot = state.model_dump(mode="json")
            payload = (
                snapshot
                if action in {"start", "decide"}
                else {**result, "state": snapshot}
            )
            # Validate before commit so malformed evaluator output cannot consume a command.
            model = RESPONSE_MODELS[action]
            model.model_validate(payload)
            db.add(
                IdempotencyRecord(
                    event_id=key[0],
                    team_id=key[1],
                    request_id=key[2],
                    digest=digest,
                    result={"payload": payload},
                )
            )
    publish(request, investigation, state)
    if deadline_expired:
        raise conflict("deadline_expired", "A deadline passed. Refresh to continue.")
    return payload


RESPONSE_MODELS = {
    "start": game.TeamState,
    "submit": game.SubmissionResult,
    "hint": game.AssistanceResult,
    "assist": game.AssistanceResult,
    "decide": game.TeamState,
}


@router.post("/puzzles/{puzzle_id}/start", response_model=game.TeamState)
def start(
    request: Request, bearer: Bearer, puzzle_id: game.PuzzleId, body: game.Mutation
):
    return mutate(request, bearer, "start", body, puzzle_id)


@router.post("/puzzles/{puzzle_id}/submissions", response_model=game.SubmissionResult)
def submit(
    request: Request, bearer: Bearer, puzzle_id: game.PuzzleId, body: game.Submission
):
    return mutate(request, bearer, "submit", body, puzzle_id)


@router.post("/puzzles/{puzzle_id}/hints", response_model=game.AssistanceResult)
def hint(
    request: Request, bearer: Bearer, puzzle_id: game.PuzzleId, body: game.Mutation
):
    return mutate(request, bearer, "hint", body, puzzle_id)


@router.post("/puzzles/{puzzle_id}/assistance", response_model=game.AssistanceResult)
def assist(
    request: Request, bearer: Bearer, puzzle_id: game.PuzzleId, body: game.Mutation
):
    return mutate(request, bearer, "assist", body, puzzle_id)


@router.post("/decisions", response_model=game.TeamState)
def decide(request: Request, bearer: Bearer, body: game.DecisionRequest):
    return mutate(request, bearer, "decide", body)
