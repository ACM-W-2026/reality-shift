"""Core stream routes and shared board/admin audience authentication."""

import asyncio
from datetime import datetime
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Request
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from starlette.responses import StreamingResponse

from app.api.game import Bearer, team_snapshot
from app.engine.errors import GameError, forbidden
from app.models import Progress
from app.schemas.game import StreamEvent
from app.services.limits import client_ip, limit
from app.services.rankings import board_allowed, visibility
from app.services.sessions import current_event, identity, now_utc, open_db

router = APIRouter(prefix="/api/v1/stream", tags=["streams"])
Audience = Literal["team", "board", "admin"]


class SlowStreamWrite(Exception):
    pass


class LiveResponse(StreamingResponse):
    def __init__(self, frames, hub, sub, write_timeout):
        super().__init__(
            frames,
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-store, no-transform",
                "X-Accel-Buffering": "no",
            },
        )
        self.hub = hub
        self.sub = sub
        self.write_timeout = write_timeout

    async def __call__(self, scope, receive, send):
        async def bounded_send(message):
            try:
                await asyncio.wait_for(send(message), timeout=self.write_timeout)
            except TimeoutError:
                raise SlowStreamWrite() from None

        try:
            await super().__call__(scope, receive, bounded_send)
        except (SlowStreamWrite, ClientDisconnect):
            pass
        finally:
            self.hub.release(self.sub)
            await self.body_iterator.aclose()


def authorize(request, bearer, audience):
    with open_db(request) as db:
        event = current_event(db, request)
        active = identity(db, event, bearer)
        if audience == "team" and active.role != "team":
            raise forbidden()
        if audience == "admin" and active.role != "organiser":
            raise forbidden()
        if audience == "board" and not board_allowed(
            active.role,
            visibility(db, event),
            event.finalized_at is not None,
        ):
            raise forbidden()
        return (
            active,
            active.actor.id if audience == "team" else None,
            event.organiser_revision,
        )


def sync_state(request, bearer, audience):
    with open_db(request) as db:
        event = current_event(db, request)
        active = identity(db, event, bearer)
        if audience == "team":
            if active.role != "team":
                raise forbidden()
            team = active.actor
            step_deadline = db.scalar(
                select(func.min(Progress.step_deadline)).where(
                    Progress.team_id == team.id,
                    Progress.step_deadline.is_not(None),
                )
            )
            deadlines = [
                deadline
                for deadline in (team.round_deadline, step_deadline)
                if deadline is not None
            ]
            revision = team.revision
            deadline = min(deadlines, default=None)
        else:
            if audience == "admin" and active.role != "organiser":
                raise forbidden()
            if audience == "board" and not board_allowed(
                active.role,
                visibility(db, event),
                event.finalized_at is not None,
            ):
                raise forbidden()
            revision, deadline = event.organiser_revision, None

    # Timer transitions remain authoritative and transactional. Full team state
    # is projected only when a server-controlled deadline actually expires.
    if audience == "team" and deadline is not None and deadline <= now_utc():
        _, state = team_snapshot(request, bearer)
        running = (
            timer.deadline_at
            for timer in (
                state.round_timer,
                state.question.timer if state.question else None,
            )
            if timer is not None and timer.status == "running"
        )
        return state.revision, min(running, default=None)
    return revision, deadline


def frame(audience, kind, revision, deadline_at: datetime | None):
    event = StreamEvent(
        version=1,
        event_id=uuid4(),
        stream=audience,
        kind=kind,
        server_time=now_utc(),
        revision=revision,
        deadline_at=deadline_at,
    )
    return f"id: {event.event_id}\nevent: {kind}\ndata: {event.model_dump_json()}\n\n"


async def stream_frames(request, bearer, sub, revision, deadline, expires_at):
    audience = sub.audience
    heartbeat = request.app.state.settings.stream_heartbeat_seconds
    changed = {
        "team": "state_changed",
        "board": "leaderboard_changed",
        "admin": "organiser_changed",
    }
    if not sub.revoked:
        yield frame(audience, "sync", revision, deadline)
    loop = asyncio.get_running_loop()
    next_heartbeat = loop.time() + heartbeat
    while not sub.revoked:
        now = now_utc()
        delay = min(next_heartbeat - loop.time(), (expires_at - now).total_seconds())
        if deadline is not None:
            delay = min(delay, (deadline - now).total_seconds())
        if delay > 0:
            try:
                notice = await asyncio.wait_for(sub.notices.get(), timeout=delay)
            except TimeoutError:
                pass
            else:
                if sub.revoked:
                    break
                if audience != "team":
                    # Non-team notices invalidate snapshots; team revisions are
                    # never reused as cross-team cursor values.
                    yield frame(audience, changed[audience], None, None)
                elif notice.revision is not None and notice.revision > revision:
                    revision, deadline = notice.revision, notice.deadline_at
                    yield frame(audience, changed[audience], revision, deadline)
                if notice.refresh_gate:
                    yield frame(audience, changed[audience], None, None)
                continue
        if now_utc() >= expires_at:
            break
        heartbeat_due = loop.time() >= next_heartbeat
        deadline_due = (
            audience == "team" and deadline is not None and now_utc() >= deadline
        )
        if (audience == "board" and heartbeat_due) or deadline_due:
            # Updates arrive through the bounded event hub. The board alone is
            # re-authorized on heartbeats so a visibility change cannot leave
            # a protected leaderboard stream alive indefinitely. Participant
            # timer deadlines trigger a single reconciliation query below.
            previous = revision
            try:
                revision, deadline = await run_in_threadpool(
                    sync_state, request, bearer, audience
                )
            except GameError as exc:
                if exc.status not in {401, 403}:
                    return
                break
            if sub.revoked:
                break
            if previous != revision:
                yield frame(audience, changed[audience], revision, deadline)
        if heartbeat_due or deadline_due:
            yield ": heartbeat\n\n"
            yield frame(audience, "sync", revision, deadline)
            next_heartbeat = loop.time() + heartbeat
    yield frame(audience, "session_revoked", revision, None)


@router.get("/{audience}", response_class=StreamingResponse)
async def stream(audience: Audience, request: Request, bearer: Bearer):
    ip = client_ip(request)
    limit(request, "stream_ip", ip, 300, 300)
    active, team_id, _ = await run_in_threadpool(authorize, request, bearer, audience)
    hub = request.app.state.broadcast
    sub = hub.subscribe(active.event_id, audience, team_id, active.id, ip)
    try:
        revision, deadline = await run_in_threadpool(
            sync_state, request, bearer, audience
        )
    except BaseException:
        hub.release(sub)
        raise
    return LiveResponse(
        stream_frames(request, bearer, sub, revision, deadline, active.expires_at),
        hub,
        sub,
        request.app.state.settings.stream_write_timeout_seconds,
    )
