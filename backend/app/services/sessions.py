import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import Request
from fastapi.security import HTTPBearer
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.engine.errors import forbidden, unauthorized, unavailable
from app.models import AuditEvent, BearerSession, Event, Organiser, Team
from app.schemas.game import Session as SessionView

bearer = HTTPBearer(auto_error=False, scheme_name="Bearer")
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


def now_utc():
    return datetime.now(UTC)


def token_hash(token: str):
    return hashlib.sha256(token.encode()).hexdigest()


def password_hash(password: str, salt: bytes | None = None):
    salt = secrets.token_bytes(16) if salt is None else salt
    key = hashlib.scrypt(
        password.encode(),
        salt=salt,
        n=2**15,
        r=8,
        p=1,
        maxmem=64 * 1024 * 1024,
        dklen=32,
    )
    return f"{salt.hex()}:{key.hex()}"


def verify_password(password: str, stored: str | None):
    salt = bytes.fromhex(stored.split(":")[0]) if stored else bytes(16)
    return hmac.compare_digest(password_hash(password, salt), stored or "invalid")


def open_db(request: Request):
    engine = request.app.state.engine
    if engine is None:
        raise unavailable()
    return Session(engine, expire_on_commit=False)


def current_event(db: Session, request: Request, *, lock: bool = False):
    settings = request.app.state.settings
    pack = request.app.state.pack
    if not settings.event_slug or pack is None:
        raise unavailable()
    query = select(Event).where(Event.slug == settings.event_slug)
    if lock:
        query = query.with_for_update(read=True)
    event = db.scalar(query)
    if (
        event is None
        or event.pack_fingerprint != pack.fingerprint
        or event.synthetic != pack.synthetic
    ):
        raise unavailable()
    return event


@dataclass(frozen=True)
class Identity:
    id: UUID
    role: str
    event_id: UUID
    actor: Team | Organiser
    expires_at: datetime


def identity(
    db: Session, event: Event, token: str | None, *, role: str | None = None, lock=False
):
    if token is None or not TOKEN.fullmatch(token):
        raise unauthorized()
    session = db.scalar(
        select(BearerSession).where(
            BearerSession.event_id == event.id,
            BearerSession.token_hash == token_hash(token),
        )
    )
    if (
        session is None
        or session.revoked_at is not None
        or session.expires_at <= now_utc()
    ):
        raise unauthorized()
    if session.team_id is not None:
        model, actor_id = Team, session.team_id
    else:
        model, actor_id = Organiser, session.organiser_id
    actor = db.get(model, actor_id, with_for_update=lock)
    if actor is None:
        raise unauthorized()
    if lock:
        db.refresh(session)
    if (
        session.generation != actor.generation
        or session.revoked_at is not None
        or session.expires_at <= now_utc()
    ):
        raise unauthorized()
    actor_role = (
        "board_team"
        if session.board_only
        else "team"
        if isinstance(actor, Team)
        else actor.role
    )
    if role and actor_role != role:
        raise forbidden()
    return Identity(session.id, actor_role, event.id, actor, session.expires_at)


def revoke_actor(
    db: Session, actor: Team | Organiser, now: datetime, *, preserve_board=False
):
    team = isinstance(actor, Team)
    fk = BearerSession.team_id if team else BearerSession.organiser_id
    query = update(BearerSession).where(
        fk == actor.id, BearerSession.revoked_at.is_(None)
    )
    if team and preserve_board:
        query = query.where(BearerSession.board_only.is_(False))
    revoked = list(db.scalars(query.values(revoked_at=now).returning(BearerSession.id)))
    actor.generation += 1
    if team and preserve_board:
        db.execute(
            update(BearerSession)
            .where(
                fk == actor.id,
                BearerSession.board_only.is_(True),
                BearerSession.revoked_at.is_(None),
            )
            .values(generation=actor.generation)
        )
    return revoked


def revoke_board(db, team_id, now):
    return list(
        db.scalars(
            update(BearerSession)
            .where(
                BearerSession.team_id == team_id,
                BearerSession.board_only.is_(True),
                BearerSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
            .returning(BearerSession.id)
        )
    )


def audit_session(db, actor, event, action, now):
    db.add(
        AuditEvent(
            event_id=event.id,
            team_id=actor.id if isinstance(actor, Team) else None,
            actor_id=actor.id,
            kind=action,
            occurred_at=now,
        )
    )


def issue(
    db: Session, event: Event, actor: Team | Organiser, ttl: int, *, board_only=False
):
    now = now_utc()
    revoked = (
        revoke_board(db, actor.id, now)
        if board_only
        else revoke_actor(db, actor, now, preserve_board=True)
    )
    token = secrets.token_urlsafe(32)
    team = isinstance(actor, Team)
    session = BearerSession(
        event_id=event.id,
        team_id=actor.id if team else None,
        organiser_id=None if team else actor.id,
        token_hash=token_hash(token),
        board_only=board_only,
        generation=actor.generation,
        expires_at=now + timedelta(seconds=ttl),
    )
    db.add(session)
    if not board_only:
        audit_session(
            db,
            actor,
            event,
            "session_taken_over" if revoked else "session_created",
            now,
        )
    return SessionView(
        access_token=token,
        token_type="Bearer",
        role="board_team" if board_only else "team" if team else actor.role,
        expires_at=session.expires_at,
    ), revoked
