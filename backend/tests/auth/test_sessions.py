from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditEvent, BearerSession, Team
from app.services.sessions import now_utc, token_hash

API = "/api/v1"


def test_credential_hash_takeover_logout_and_expiry(
    client, provision, login, game_event
):
    team_id, data = provision()
    first = login(data)
    before = client.get(f"{API}/state", headers=first).json()
    next_session = login(data)
    assert client.get(f"{API}/state", headers=first).status_code == 401
    afterward = client.get(f"{API}/state", headers=next_session).json()
    assert before["team_id"] == afterward["team_id"] == team_id
    assert before["revision"] == afterward["revision"]

    with Session(game_event[1]) as db, db.begin():
        team = db.get(Team, UUID(team_id))
        assert (
            team.code_hash == token_hash(data["code"])
            and team.code_hash != data["code"]
        )
        sessions = list(
            db.scalars(select(BearerSession).where(BearerSession.team_id == team.id))
        )
        (active,) = [session for session in sessions if session.revoked_at is None]
        assert active.token_hash == token_hash(next_session["Authorization"].split()[1])
        active.expires_at = now_utc() - timedelta(seconds=1)
    assert client.get(f"{API}/state", headers=next_session).status_code == 401

    latest = login(data)
    assert client.delete(f"{API}/auth/session", headers=latest).status_code == 204
    assert client.delete(f"{API}/auth/session", headers=latest).status_code == 401
    with Session(game_event[1]) as db:
        assert "session_revoked" in set(
            db.scalars(
                select(AuditEvent.kind).where(AuditEvent.team_id == UUID(team_id))
            )
        )


def test_simultaneous_takeovers(client, provision, login):
    _, data = provision()
    with ThreadPoolExecutor(max_workers=3) as pool:
        headers = list(pool.map(lambda _: login(data), range(3)))
    assert sorted(
        client.get(f"{API}/state", headers=h).status_code for h in headers
    ) == [200, 401, 401]


def test_role_denials_and_input_limits(client, provision, login):
    _, data = provision(role="organiser")
    headers = login(data, "organiser")
    assert client.get(f"{API}/state", headers=headers).status_code == 403
    assert client.get(f"{API}/state").status_code == 401
    assert client.post(f"{API}/auth/team", json={"code": "bad" * 15}).status_code == 401
    assert (
        client.post(
            f"{API}/auth/team", json={"code": "A" * 43, "set_id": "A"}
        ).status_code
        == 422
    )
    assert (
        client.post(f"{API}/auth/team", json={"code": "a" * 33000}).status_code == 413
    )
    assert (
        client.post(
            f"{API}/auth/team", content=iter([b"x" * 17000, b"x" * 17000])
        ).status_code
        == 413
    )
    invalid = {"username": data["username"], "password": "incorrect"}
    assert client.post(f"{API}/auth/organiser", json=invalid).status_code == 401
    for _ in range(6):
        response = client.post(f"{API}/auth/organiser", json=invalid)
        assert response.status_code == 401
    response = client.post(f"{API}/auth/organiser", json=invalid)
    assert response.status_code == 429 and response.headers["retry-after"]
