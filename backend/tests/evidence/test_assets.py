from datetime import timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import AssetCapability
from app.services.sessions import now_utc, token_hash

API = "/api/v1"
ASSETS = f"{API}/evidence/assets"


def test_asset_gate_session_binding_expiry_and_takeover(
    client, provision, login, command_body, game_event
):
    _, credentials = provision()
    _, other = provision("B")
    headers = login(credentials)
    other_headers = login(other)
    path = f"{ASSETS}/synthetic-briefing/grant"
    assert client.get(path, headers=headers).status_code == 404
    assert client.get(f"{ASSETS}/unknown/grant", headers=headers).json() == (
        client.get(path, headers=headers).json()
    )
    start = client.post(
        f"{API}/puzzles/wordle/start", headers=headers, json=command_body(0)
    )
    assert start.status_code == 200
    solve = client.post(
        f"{API}/puzzles/wordle/submissions",
        headers=headers,
        json=command_body(1, step_id="sum", answer={"answer": 5}),
    )
    assert solve.status_code == 200
    grant = client.get(path, headers=headers).json()
    assert client.get(grant["url"]).status_code == 401
    assert client.get(grant["url"], headers=other_headers).status_code == 404
    delivered = client.get(grant["url"], headers=headers)
    assert delivered.status_code == 200
    assert delivered.headers["cache-control"] == "private, no-store"
    assert "Synthetic" in delivered.text

    with Session(game_event[1]) as db, db.begin():
        db.execute(
            update(AssetCapability)
            .where(
                AssetCapability.token_hash == token_hash(grant["url"].split("/")[-1])
            )
            .values(expires_at=now_utc() - timedelta(seconds=1))
        )
    assert client.get(grant["url"], headers=headers).status_code == 404

    fresh = client.get(path, headers=headers).json()
    new_headers = login(credentials)
    assert client.get(fresh["url"], headers=headers).status_code == 401
    assert client.get(fresh["url"], headers=new_headers).status_code == 404
    new = client.get(path, headers=new_headers).json()
    assert client.get(new["url"], headers=new_headers).status_code == 200
