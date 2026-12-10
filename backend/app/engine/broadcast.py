"""Single-worker fan-out. Synchronous producers schedule notifications after commit."""

import asyncio
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from app.engine.errors import GameError


@dataclass(frozen=True)
class Notice:
    revision: int | None
    deadline_at: datetime | None = None
    refresh_gate: bool = False


@dataclass(eq=False)
class Subscriber:
    event_id: UUID
    audience: str
    team_id: UUID | None
    session_id: UUID
    ip: str
    notices: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=1))
    revoked: bool = False

    @property
    def channel(self):
        return self.event_id, self.audience, self.team_id

    def notify(self, notice):
        refresh_gate = notice.refresh_gate
        if self.notices.full():
            pending = self.notices.get_nowait()
            refresh_gate |= pending.refresh_gate
            if pending.revision is not None and (
                notice.revision is None or pending.revision > notice.revision
            ):
                notice = pending
        self.notices.put_nowait(
            Notice(notice.revision, notice.deadline_at, refresh_gate)
        )


class Broadcast:
    def __init__(self, loop, settings):
        self.loop = loop
        self.settings = settings
        self.channels = defaultdict(set)
        self.sessions = defaultdict(set)
        self.ip_counts = Counter()
        self.session_counts = Counter()
        self.total = 0

    def subscribe(self, event_id, audience, team_id, session_id, ip):
        key = session_id, audience
        if (
            self.total >= self.settings.stream_total_cap
            or self.ip_counts[ip] >= self.settings.stream_ip_cap
            or self.session_counts[key] >= self.settings.stream_session_cap
        ):
            raise GameError(
                429, "stream_limit", "Too many active streams.", {"Retry-After": "5"}
            )
        sub = Subscriber(event_id, audience, team_id, session_id, ip)
        self.channels[sub.channel].add(sub)
        self.sessions[session_id].add(sub)
        self.ip_counts[ip] += 1
        self.session_counts[key] += 1
        self.total += 1
        return sub

    def team_connected(self, event_id, team_id):
        # Called on the same event loop as subscribe and release.
        return any(
            not sub.revoked
            for sub in self.channels.get((event_id, "team", team_id), ())
        )

    def release(self, sub):
        for index, key in (
            (self.channels, sub.channel),
            (self.sessions, sub.session_id),
        ):
            index[key].remove(sub)
            if not index[key]:
                del index[key]
        for index, key in (
            (self.ip_counts, sub.ip),
            (self.session_counts, (sub.session_id, sub.audience)),
        ):
            index[key] -= 1
            if not index[key]:
                del index[key]
        self.total -= 1

    def changed(self, event_id, team_id, revision, deadline_at):
        self.loop.call_soon_threadsafe(
            self._changed, event_id, team_id, revision, deadline_at
        )

    def _changed(self, event_id, team_id, revision, deadline_at):
        for audience in ("team", "board", "admin"):
            is_team = audience == "team"
            channel = event_id, audience, team_id if is_team else None
            for sub in self.channels.get(channel, ()):
                sub.notify(Notice(revision, deadline_at) if is_team else Notice(None))

    def event_gate_changed(self, event_id):
        self.loop.call_soon_threadsafe(self._event_gate_changed, event_id)

    def _event_gate_changed(self, event_id):
        for (channel_event, audience, _), subscribers in self.channels.items():
            if channel_event == event_id and audience == "team":
                for sub in subscribers:
                    sub.notify(Notice(None, refresh_gate=True))

    def revoke(self, session_ids):
        if session_ids:
            self.loop.call_soon_threadsafe(self._revoke, tuple(session_ids))

    def _revoke(self, session_ids):
        for session_id in session_ids:
            for sub in self.sessions.get(session_id, ()):
                sub.revoked = True
                sub.notify(Notice(None))
