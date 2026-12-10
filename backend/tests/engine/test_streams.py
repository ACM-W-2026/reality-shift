import json
import socket
import threading
from contextlib import contextmanager
from datetime import timedelta
from time import monotonic, sleep
from uuid import UUID

import httpx2 as httpx
import uvicorn
from sqlalchemy.orm import Session

from app.main import create_app
from app.models import Team
from app.services.sessions import now_utc

API = "/api/v1"


def wait_for(condition, timeout=3):
    until = monotonic() + timeout
    while monotonic() < until:
        if condition():
            return
        sleep(0.01)
    raise AssertionError("Condition did not become true")


@contextmanager
def local_server(settings):
    app = create_app(settings)
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            access_log=False,
            log_level="error",
            timeout_graceful_shutdown=1,
        )
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        host, port = sock.getsockname()
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            wait_for(lambda: server.started)
            yield f"http://{host}:{port}", app
        finally:
            server.should_exit = True
            thread.join(4)
            assert not thread.is_alive()


def login(base, credentials, role="team"):
    response = httpx.post(base + f"{API}/auth/{role}", json=credentials)
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def event(lines):
    for line in lines:
        if line.startswith("data: "):
            return json.loads(line.removeprefix("data: "))
    raise AssertionError("SSE closed before the expected event")


def test_live_sse_auth_isolation_cap_revoke_disconnect_and_resync(
    game_event, provision, command_body
):
    settings = game_event[0].model_copy(
        update={
            "stream_heartbeat_seconds": 0.35,
            "stream_session_cap": 1,
        }
    )
    _, a = provision()
    _, b = provision("B")
    _, organiser = provision(role="organiser")
    _, projector = provision(role="projector")
    with local_server(settings) as (base, app):
        team = base + f"{API}/stream/team"
        board = base + f"{API}/stream/board"
        admin = base + f"{API}/stream/admin"
        assert httpx.get(team).status_code == 401
        a_headers, b_headers = login(base, a), login(base, b)
        admin_headers = login(base, organiser, "organiser")
        projector_headers = login(base, projector, "organiser")
        assert httpx.get(admin, headers=a_headers).status_code == 403
        assert httpx.get(admin, headers=projector_headers).status_code == 403
        assert httpx.get(team, headers=admin_headers).status_code == 403
        assert httpx.get(board, headers=b_headers).status_code == 403
        with (
            httpx.stream("GET", team, headers=a_headers) as a_stream,
            httpx.stream("GET", team, headers=b_headers) as b_stream,
            httpx.stream("GET", admin, headers=admin_headers) as admin_stream,
            httpx.stream("GET", board, headers=admin_headers) as board_stream,
        ):
            for response in (a_stream, b_stream, admin_stream, board_stream):
                assert response.status_code == 200
                assert response.headers["cache-control"] == "no-store, no-transform"
            a_lines, b_lines = a_stream.iter_lines(), b_stream.iter_lines()
            admin_lines, board_lines = (
                admin_stream.iter_lines(),
                board_stream.iter_lines(),
            )
            assert event(a_lines)["revision"] == event(b_lines)["revision"] == 0
            assert event(admin_lines)["kind"] == event(board_lines)["kind"] == "sync"
            assert httpx.get(team, headers=a_headers).status_code == 429

            response = httpx.post(
                base + f"{API}/puzzles/wordle/start",
                headers=a_headers,
                json=command_body(0),
            )
            assert response.status_code == 200, response.text
            changed = event(a_lines)
            assert changed["kind"] == "state_changed" and changed["revision"] == 1
            assert changed["deadline_at"] is not None and changed[
                "server_time"
            ].endswith("Z")
            assert event(b_lines)["kind"] == "sync"
            for lines, expected in (
                (admin_lines, "organiser_changed"),
                (board_lines, "leaderboard_changed"),
            ):
                notice = event(lines)
                while notice["kind"] == "sync":
                    notice = event(lines)
                assert notice["kind"] == expected and notice["revision"] is None
            a_new = login(base, a)
            notice = event(a_lines)
            while notice["kind"] == "sync":
                notice = event(a_lines)
            assert notice["kind"] == "session_revoked"
            assert not any(line.strip() for line in a_lines)
            with httpx.stream("GET", team, headers=a_new) as reconnected:
                sync = event(reconnected.iter_lines())
                assert sync["kind"] == "sync" and sync["revision"] == 1
                assert sync["deadline_at"] == changed["deadline_at"]
        wait_for(lambda: app.app.app.app.state.broadcast.total == 0)


def test_live_sse_reconciles_deadline_and_closes_on_logout(
    game_event, provision, command_body
):
    settings, engine = game_event
    settings = settings.model_copy(update={"stream_heartbeat_seconds": 0.2})
    team_id, credentials = provision()
    with local_server(settings) as (base, _):
        headers = login(base, credentials)
        assert (
            httpx.post(
                base + f"{API}/puzzles/wordle/start",
                headers=headers,
                json=command_body(0),
            ).status_code
            == 200
        )
        with Session(engine) as db, db.begin():
            db.get(Team, UUID(team_id)).round_deadline = now_utc() + timedelta(
                seconds=0.7
            )
        with httpx.stream(
            "GET", base + f"{API}/stream/team", headers=headers
        ) as response:
            lines = response.iter_lines()
            assert event(lines)["revision"] == 1
            timeout = event(lines)
            while timeout["kind"] == "sync":
                timeout = event(lines)
            assert timeout["revision"] == 2 and timeout["deadline_at"] is None
            assert (
                httpx.delete(base + f"{API}/auth/session", headers=headers).status_code
                == 204
            )
            notice = event(lines)
            while notice["kind"] == "sync":
                notice = event(lines)
            assert notice["kind"] == "session_revoked"


def test_live_sse_uses_event_updates_between_deadlines(
    game_event, provision, monkeypatch
):
    from app.engine import streams

    settings = game_event[0].model_copy(update={"stream_heartbeat_seconds": 0.1})
    _, credentials = provision()
    calls = 0
    original = streams.sync_state

    def count_sync(*args):
        nonlocal calls
        calls += 1
        return original(*args)

    monkeypatch.setattr(streams, "sync_state", count_sync)
    with local_server(settings) as (base, _):
        headers = login(base, credentials)
        with httpx.stream(
            "GET", base + f"{API}/stream/team", headers=headers
        ) as response:
            lines = response.iter_lines()
            assert event(lines)["kind"] == "sync"
            assert event(lines)["kind"] == "sync"
            assert event(lines)["kind"] == "sync"
            assert calls == 1


def test_slow_write_releases_reservation():
    import asyncio
    from uuid import uuid4

    from app.core.settings import Settings
    from app.engine.broadcast import Broadcast
    from app.engine.streams import LiveResponse

    async def scenario():
        settings = Settings(_env_file=None, stream_write_timeout_seconds=0.03)
        hub = Broadcast(asyncio.get_running_loop(), settings)
        sub = hub.subscribe(uuid4(), "team", uuid4(), uuid4(), "shared-ip")

        async def frames():
            yield b"event: sync\n\n"

        async def receive():
            await asyncio.Event().wait()

        async def blocked_send(message):
            if message["type"] == "http.response.body":
                await asyncio.Event().wait()

        response = LiveResponse(
            frames(), hub, sub, settings.stream_write_timeout_seconds
        )
        await asyncio.wait_for(
            response(
                {"type": "http", "asgi": {"spec_version": "2.4"}}, receive, blocked_send
            ),
            timeout=1,
        )
        assert hub.total == 0 and not hub.sessions and not hub.channels

    asyncio.run(scenario())
