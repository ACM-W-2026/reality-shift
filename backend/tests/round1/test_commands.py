from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.settings import Settings
from app.engine.provision import provision_team, start_event
from app.main import create_app
from app.models import Progress, Team
from app.services.sessions import now_utc

from .fixtures import (
    CHRONOLOGY,
    EDGES,
    ORDERS,
    PROPERTIES,
    TIMELINE_HANDOFF,
    TIMES,
    WORD,
    rehearsal,
)


@pytest.fixture
def round_one(database, monkeypatch):
    url, engine = database
    pack, policy = rehearsal()
    monkeypatch.setattr("app.main.load_pack", lambda *args, **options: pack)
    slug = f"round-one-{uuid4().hex}"
    with Session(engine) as db, db.begin():
        event = start_event(db, slug, policy, pack)
        event.opened_at = event.started_at
        actor, code = provision_team(db, event, "Round One Rehearsal", "A")
        actor_id = actor.id
    settings = Settings(
        _env_file=None, database_url=url, app_env="test", event_slug=slug
    )
    with TestClient(create_app(settings)) as client:
        yield client, code, actor_id, engine


class Commands:
    def __init__(self, client, code, body):
        self.client = client
        self.code = code
        self.body = body
        self.reload()

    def reload(self):
        response = self.client.post("/api/v1/auth/team", json={"code": self.code})
        assert response.is_success
        self.headers = {"Authorization": "Bearer " + response.json()["access_token"]}
        return self.snapshot()

    def snapshot(self):
        response = self.client.get("/api/v1/state", headers=self.headers)
        assert response.is_success
        self.state = response.json()
        return self.state

    def send(self, path, *, body=None, status=200, **fields):
        response = self.client.post(
            f"/api/v1/puzzles/{path}",
            json=body
            if body is not None
            else self.body(self.state["revision"], **fields),
            headers=self.headers,
        )
        assert response.status_code == status, response.text
        result = response.json()
        if status == 200:
            self.state = result.get("state", result)
        return result

    def answer(self, answer, *, status=200):
        question = self.state["question"]
        return self.send(
            f"{question['puzzle_id']}/submissions",
            status=status,
            step_id=question["step_id"],
            answer=answer,
        )


def final_progress(engine, actor_id):
    with Session(engine) as db:
        records = db.scalars(select(Progress).where(Progress.team_id == actor_id))
        return {row.puzzle_id: (row.status, row.step_state) for row in records}


def test_round_one_solve_replay_and_reload(round_one, command_body):
    client, code, actor_id, engine = round_one
    game = Commands(client, code, command_body)
    game.send("wordle/start")
    assert game.state["question"]["revealed_hints"] == []
    body = command_body(
        game.state["revision"], step_id="guess", answer={"guess": "ALLEY"}
    )
    first = game.send("wordle/submissions", body=body)
    assert first["verdict"] == "fail"
    assert game.send("wordle/submissions", body=body) == first
    assert len(game.reload()["question"]["payload"]["guesses"]) == 1
    for _ in range(2):
        game.answer({"guess": "ALLEY"})
    game.send("wordle/hints")
    assert len(game.reload()["question"]["revealed_hints"]) == 1
    assert game.answer({"guess": WORD})["points_delta"] == 13
    game.send("topological-sort/start")
    assert (
        game.answer(
            {
                "timestamps_utc": TIMES,
                "order": CHRONOLOGY,
                "latest_timestamp_utc": TIMES[CHRONOLOGY[-1]],
            }
        )["points_delta"]
        == 2
    )
    game.send("topological-sort/submissions", status=409, step_id="timeline", answer={})
    assert game.reload()["question"]["step_id"] == "dependencies"
    assert game.answer({"edges": EDGES, "order": ORDERS[1]})["points_delta"] == 5
    assert game.answer(PROPERTIES)["points_delta"] == 3
    assert game.state["pending_decision"]["round_id"] == "r1"
    assert game.state["score"]["total"] == 23
    progress = final_progress(engine, actor_id)
    assert progress["wordle"][0] == "solved"
    assert progress["wordle"][1]["codeword"] == WORD
    assert progress["topological-sort"] == ("solved", TIMELINE_HANDOFF)


@pytest.mark.parametrize("kind", ["assisted", "timed_out"])
def test_recovery_releases_both_handoffs(round_one, command_body, kind):
    client, code, actor_id, engine = round_one
    game = Commands(client, code, command_body)
    game.send("wordle/start")
    if kind == "assisted":
        for _ in range(6):
            game.answer({"guess": "ALLEY"})
        assert game.state["progress"][0]["status"] == "exhausted"
        game.answer({"guess": WORD}, status=409)
        game.send("wordle/assistance")
        game.send("topological-sort/start")
        game.send("topological-sort/assistance")
    else:
        with Session(engine) as db, db.begin():
            db.execute(
                update(Team)
                .where(Team.id == actor_id)
                .values(round_deadline=now_utc() - timedelta(seconds=1))
            )
        game.snapshot()
    assert game.state["pending_decision"]["round_id"] == "r1"
    progress = final_progress(engine, actor_id)
    assert progress["wordle"] == (kind, {"codeword": WORD})
    assert progress["topological-sort"] == (kind, TIMELINE_HANDOFF)


def test_wordle_paid_hints_follow_committed_guess_count(round_one, command_body):
    client, code, _, _ = round_one
    game = Commands(client, code, command_body)
    game.send("wordle/start")
    for guess_number in range(1, 6):
        progress = game.state["progress"][0]
        assert not progress["hint_available"]
        assert (
            game.send("wordle/hints", status=409)["error"]["code"] == "hint_unavailable"
        )
        game.answer({"guess": "ZZZZZ"})
        if guess_number in (3, 5):
            assert game.state["progress"][0]["hint_available"]
            body = command_body(game.state["revision"])
            purchased = game.send("wordle/hints", body=body)
            assert game.send("wordle/hints", body=body) == purchased
            assert not game.state["progress"][0]["hint_available"]
    assert len(game.reload()["question"]["revealed_hints"]) == 2
    assert game.answer({"guess": WORD})["points_delta"] == 10
