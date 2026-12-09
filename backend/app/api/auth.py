from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select

from app.engine.errors import GameError, unauthorized
from app.models import Organiser, Team
from app.schemas.game import OrganiserLogin, Session, TeamLogin
from app.services.limits import client_ip, limit
from app.services.sessions import (
    TOKEN,
    audit_session,
    bearer,
    current_event,
    identity,
    issue,
    now_utc,
    open_db,
    revoke_actor,
    revoke_board,
    token_hash,
    verify_password,
)

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


def token(credentials: Credentials):
    return credentials.credentials if credentials else None


@router.post("/team", response_model=Session)
def team_login(request: Request, body: TeamLogin):
    code_hash = token_hash(body.code)
    limit(request, "team_login_ip", client_ip(request), 250, 250)
    limit(request, "team_login_code", code_hash, 10, 10)
    if not TOKEN.fullmatch(body.code):
        raise unauthorized()
    with open_db(request) as db, db.begin():
        event = current_event(db, request, lock=True)
        team = db.scalar(
            select(Team)
            .where(Team.event_id == event.id, Team.code_hash == code_hash)
            .with_for_update()
        )
        if team is None:
            raise unauthorized()
        response, revoked = issue(
            db,
            event,
            team,
            request.app.state.settings.session_ttl_seconds,
            board_only=body.board_only,
        )
    request.app.state.broadcast.revoke(revoked)
    request.app.state.broadcast.changed(event.id, None, None, None)
    return response


@router.post("/organiser", response_model=Session)
def organiser_login(request: Request, body: OrganiserLogin):
    limit(request, "organiser_login_ip", client_ip(request), 20, 20)
    limit(request, "organiser_login_user", body.username, 8, 8)
    with open_db(request) as db:
        event = current_event(db, request)
        account = db.scalar(
            select(Organiser).where(
                Organiser.event_id == event.id, Organiser.username == body.username
            )
        )
        account_id, stored = (
            (account.id, account.password_hash) if account else (None, None)
        )
    slots = request.app.state.limits.password_checks
    if not slots.acquire(blocking=False):
        raise GameError(429, "rate_limited", "Too many requests.", {"Retry-After": "2"})
    try:
        if not verify_password(body.password, stored):
            raise unauthorized()
    finally:
        slots.release()
    with open_db(request) as db, db.begin():
        event = current_event(db, request, lock=True)
        account = db.get(Organiser, account_id, with_for_update=True)
        if (
            account is None
            or account.event_id != event.id
            or account.password_hash != stored
        ):
            raise unauthorized()
        response, revoked = issue(
            db, event, account, request.app.state.settings.session_ttl_seconds
        )
    request.app.state.broadcast.revoke(revoked)
    return response


@router.delete("/session", status_code=204)
def logout(request: Request, credentials: Credentials):
    with open_db(request) as db, db.begin():
        event = current_event(db, request, lock=True)
        active = identity(db, event, token(credentials), lock=True)
        now = now_utc()
        if active.role == "board_team":
            revoked = revoke_board(db, active.actor.id, now)
        else:
            revoked = revoke_actor(db, active.actor, now, preserve_board=True)
            audit_session(db, active.actor, event, "session_revoked", now)
    request.app.state.broadcast.revoke(revoked)
    request.app.state.broadcast.changed(event.id, None, None, None)
    return Response(status_code=204)
