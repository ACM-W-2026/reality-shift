from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from itertools import product
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.engine.catalog import CHOICES, PUZZLES, ROUNDS
from app.engine.policies import REHEARSAL_POLICY
from app.engine.provision import provision_team, start_event
from app.main import create_app
from app.models import Attempt, AuditEvent, ComponentAward, Event, PolicyVersion, Team
from app.services.content import load_pack
from app.services.sessions import now_utc

API = "/api/v1"


def command(client, headers, path, body, status=200):
    response = client.post(f"{API}/{path}", json=body, headers=headers)
    assert response.status_code == status, response.text
    return response.json()


@pytest.mark.parametrize(
    "set_id,history", list(product(("A", "B"), product(*CHOICES.values())))
)
def test_all_histories(client, provision, login, command_body, set_id, history):
    _, credentials = provision(set_id)
    headers = login(credentials)
    state = client.get(f"{API}/state", headers=headers).json()
    assert state["phase"] == "lobby" and state["round_timer"]["status"] == "idle"
    expected_history = []
    for index, (round_id, puzzles) in enumerate(ROUNDS.items()):
        for puzzle in puzzles:
            path = f"puzzles/{puzzle.id}"
            state = command(
                client, headers, path + "/start", command_body(state["revision"])
            )
            assert state["round_timer"]["status"] == "running"
            question = state["question"]
            assert question["payload"]["history"] == expected_history
            assert "answer" not in question["payload"]
            assert (
                question["payload"]["operands"][0] >= 23
                if set_id == "B"
                else (question["payload"]["operands"][0] < 23)
            )
            result = command(
                client,
                headers,
                path + "/submissions",
                command_body(
                    state["revision"],
                    step_id=question["step_id"],
                    answer={"answer": sum(question["payload"]["operands"])},
                ),
            )
            assert result["points_delta"] == puzzle.cap
            assert result["unlocked_evidence_ids"] == [puzzle.id]
            state = result["state"]
        if round_id in CHOICES:
            assert state["pending_decision"]["choices"] == list(CHOICES[round_id])
            choice = history[index]
            state = command(
                client,
                headers,
                "decisions",
                command_body(state["revision"], round_id=round_id, choice=choice),
            )
            expected_history.append(choice)
    assert state["phase"] == "completed"
    assert len(state["evidence"]) == len(PUZZLES)
    assert state["score"] == {"marvel": 50, "computer_science": 50, "total": 100}
    assert [row["choice"] for row in state["decisions"]] == list(history)


def test_partial_hint_exhaustion_replay_and_restart(
    client, provision, login, command_body, game_event
):
    _, credentials = provision()
    headers = login(credentials)
    path = "puzzles/wordle"
    command(client, headers, "puzzles/dijkstra/start", command_body(0), 409)
    state = command(client, headers, path + "/start", command_body(0))
    command(
        client,
        headers,
        path + "/submissions",
        command_body(state["revision"], step_id="sum", answer={"answer": "5"}),
        422,
    )
    body = command_body(state["revision"], step_id="sum", answer={"answer": 4})
    first = command(client, headers, path + "/submissions", body)
    assert first["verdict"] == "partial" and first["points_delta"] == 8
    revision = first["state"]["revision"]
    second = command(
        client,
        headers,
        path + "/submissions",
        command_body(revision, step_id="sum", answer={"answer": 6}),
    )
    assert second["points_delta"] == 0
    assert command(client, headers, path + "/submissions", body) == first
    error = command(
        client, headers, path + "/submissions", body | {"answer": {"answer": 6}}, 409
    )
    assert error["error"]["code"] == "idempotency_conflict"
    error = command(client, headers, path + "/hints", command_body(revision), 409)
    assert error["error"]["code"] == "stale_revision"
    hint = command(
        client, headers, path + "/hints", command_body(second["state"]["revision"])
    )
    assert hint["points_delta"] == -1
    assert hint["state"]["question"]["revealed_hints"] == [hint["text"]]
    third = command(
        client,
        headers,
        path + "/submissions",
        command_body(hint["state"]["revision"], step_id="sum", answer={"answer": 0}),
    )
    assert third["state"]["progress"][0]["status"] == "exhausted"
    with TestClient(create_app(game_event[0])) as fresh:
        new = fresh.post(f"{API}/auth/team", json=credentials).json()["access_token"]
        new_headers = {"Authorization": f"Bearer {new}"}
        recovered = fresh.get(f"{API}/state", headers=new_headers).json()
        assert recovered["question"]["revealed_hints"] == [hint["text"]]
        assert recovered["score"]["total"] == 7
        assistance = command(
            fresh,
            new_headers,
            path + "/assistance",
            command_body(recovered["revision"]),
        )
        assert assistance["points_delta"] == -2
        state = assistance["state"]
        assert state["progress"][1]["status"] == "available"
        assert state["evidence"][0]["evidence_id"] == "wordle"


def test_concurrent_duplicates_and_stale_rivals(
    client, provision, login, command_body, game_event
):
    team_id, data = provision()
    headers = login(data)
    command(client, headers, "puzzles/wordle/start", command_body(0))
    body = command_body(1, step_id="sum", answer={"answer": 5})
    other = command_body(1)
    path = f"{API}/puzzles/wordle"
    with ThreadPoolExecutor(max_workers=9) as pool:
        futures = [
            pool.submit(client.post, path + "/submissions", json=body, headers=headers)
            for _ in range(8)
        ]
        rival = pool.submit(
            client.post, path + "/assistance", json=other, headers=headers
        )
    results = [future.result() for future in futures]
    if rival.result().status_code == 200:
        assert all(resp.status_code == 409 for resp in results)
        expected_points, attempts = 0, 0
    else:
        assert rival.result().json()["error"]["code"] == "stale_revision"
        assert all(resp.status_code == 200 for resp in results)
        assert all(resp.json() == results[0].json() for resp in results)
        expected_points, attempts = 16, 1
    with Session(game_event[1]) as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(Attempt)
                .where(Attempt.team_id == UUID(team_id))
            )
            == attempts
        )
        assert (
            db.scalar(
                select(func.coalesce(func.sum(ComponentAward.points), 0)).where(
                    ComponentAward.team_id == UUID(team_id)
                )
            )
            == expected_points
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.team_id == UUID(team_id), AuditEvent.revision == 2)
            )
            == 1
        )
    state = client.get(f"{API}/state", headers=headers).json()
    assert state["score"]["total"] == expected_points
    assert len(state["evidence"]) == 1


def test_deadline_wins_under_lock(client, provision, login, command_body, game_event):
    team_id, data = provision()
    headers = login(data)
    state = command(client, headers, "puzzles/wordle/start", command_body(0))
    with Session(game_event[1]) as db, db.begin():
        db.get(Team, UUID(team_id), with_for_update=True).round_deadline = (
            now_utc() - timedelta(seconds=1)
        )
    error = command(
        client,
        headers,
        "puzzles/wordle/submissions",
        command_body(state["revision"], step_id="sum", answer={"answer": 5}),
        409,
    )
    assert error["error"]["code"] == "deadline_expired"
    state = client.get(f"{API}/state", headers=headers).json()
    assert state["revision"] == 2 and state["pending_decision"]["round_id"] == "r1"
    assert all(row["status"] == "timed_out" for row in state["progress"][:2])
    assert len(state["evidence"]) == 2


def test_offer_assistance_keeps_next_gate_reachable(event_factory, command_body):
    policy = REHEARSAL_POLICY.model_copy(deep=True)
    policy.puzzles["wordle"].timeout_action = "offer_assistance"
    policy.puzzles["topological-sort"].timeout_action = "offer_assistance"
    settings, engine = event_factory(policy)
    with Session(engine) as db, db.begin():
        event = db.scalar(select(Event).where(Event.slug == settings.event_slug))
        team, code = provision_team(db, event, "Timeout team", "A")
        team_id = team.id
    with TestClient(create_app(settings)) as client:
        token = client.post(f"{API}/auth/team", json={"code": code}).json()[
            "access_token"
        ]
        headers = {"Authorization": f"Bearer {token}"}
        command(client, headers, "puzzles/wordle/start", command_body(0))
        with Session(engine) as db, db.begin():
            db.get(Team, team_id).round_deadline = now_utc() - timedelta(seconds=1)
        state = client.get(f"{API}/state", headers=headers).json()
        assert state["progress"][0]["status"] == "exhausted"
        for puzzle in ROUNDS["r1"]:
            result = command(
                client,
                headers,
                f"puzzles/{puzzle.id}/assistance",
                command_body(state["revision"]),
            )
            state = result["state"]
        assert state["pending_decision"]["round_id"] == "r1"


def test_policy_completeness_and_immutability(game_event):
    settings, engine = game_event
    policy = REHEARSAL_POLICY.model_copy(deep=True)
    del policy.puzzles["wordle"]
    with pytest.raises(ValueError), Session(engine) as db, db.begin():
        start_event(
            db,
            "incomplete",
            policy,
            load_pack(settings.private_data_dir, synthetic=True),
        )
    with pytest.raises(DBAPIError), Session(engine) as db, db.begin():
        event = db.scalar(select(Event).where(Event.slug == settings.event_slug))
        db.execute(
            update(PolicyVersion)
            .where(PolicyVersion.event_id == event.id)
            .values(definition={})
        )


def test_step_state_deadline_transition_and_score_cap(
    client, provision, login, command_body, game_event, monkeypatch
):
    from app.engine.evaluator import Evaluation, Step
    from app.engine.synthetic import SyntheticEvaluator
    from app.models import Progress

    original = SyntheticEvaluator.evaluate

    def evaluate(self, context, step_id, answer):
        if step_id == "sum":
            return Evaluation(
                "partial", state={"attempted": True}, components={"method": 500}
            )
        assert context.step_state == {"attempted": True}
        return original(self, context, step_id, answer)

    def on_timeout(self, context, step_id):
        assert step_id == "sum"
        return Evaluation("fail", next_step=Step("last", context.step_state))

    monkeypatch.setattr(
        SyntheticEvaluator,
        "start",
        lambda self, context: Step("sum", duration_seconds=30),
    )
    monkeypatch.setattr(SyntheticEvaluator, "evaluate", evaluate)
    monkeypatch.setattr(
        SyntheticEvaluator, "on_step_timeout", on_timeout, raising=False
    )
    team_id, data = provision()
    headers = login(data)
    command(client, headers, "puzzles/wordle/start", command_body(0))
    partial = command(
        client,
        headers,
        "puzzles/wordle/submissions",
        command_body(1, step_id="sum", answer={"answer": 4}),
    )
    assert partial["points_delta"] == 16
    with Session(game_event[1]) as db, db.begin():
        row = db.get(Progress, (UUID(team_id), "wordle"))
        assert row.step_state == {"attempted": True}
        row.step_deadline = now_utc() - timedelta(seconds=1)

    state = client.get(f"{API}/state", headers=headers).json()
    assert state["question"]["step_id"] == "last"
    error = command(
        client,
        headers,
        "puzzles/wordle/submissions",
        command_body(state["revision"], step_id="sum", answer={"answer": 5}),
        409,
    )
    assert error["error"]["code"] == "invalid_step"
    solved = command(
        client,
        headers,
        "puzzles/wordle/submissions",
        command_body(state["revision"], step_id="last", answer={"answer": 5}),
    )
    assert solved["points_delta"] == 0
    assert solved["state"]["score"]["total"] == 16


def test_takeover_serializes_behind_admitted_submission(
    client, provision, login, command_body, monkeypatch
):
    from threading import Event

    from app.engine.synthetic import SyntheticEvaluator

    _, data = provision()
    headers = login(data)
    command(client, headers, "puzzles/wordle/start", command_body(0))
    original = SyntheticEvaluator.evaluate
    entered, release = Event(), Event()

    def evaluate(self, context, step_id, answer):
        entered.set()
        assert release.wait(timeout=1)
        return original(self, context, step_id, answer)

    monkeypatch.setattr(SyntheticEvaluator, "evaluate", evaluate)
    path = f"{API}/puzzles/wordle/submissions"
    body = command_body(1, step_id="sum", answer={"answer": 5})
    with ThreadPoolExecutor(max_workers=2) as pool:
        submission = pool.submit(client.post, path, headers=headers, json=body)
        try:
            assert entered.wait(timeout=1)
            takeover = pool.submit(login, data)
            assert not takeover.done()
        finally:
            release.set()
    admitted = submission.result()
    new_headers = takeover.result()
    assert admitted.status_code == 200 and admitted.json()["points_delta"] == 16
    assert client.post(path, headers=headers, json=body).status_code == 401
    assert client.post(path, headers=new_headers, json=body).json() == admitted.json()


def test_invalid_evaluator_output_rolls_back_without_invalidation(
    client, provision, login, command_body, game_event, monkeypatch
):
    from app.engine.evaluator import Evaluation
    from app.engine.synthetic import SyntheticEvaluator

    team_id, data = provision()
    headers = login(data)
    command(client, headers, "puzzles/wordle/start", command_body(0))
    notices = []
    hub = client.app.app.app.app.state.broadcast
    monkeypatch.setattr(hub, "changed", lambda *args: notices.append(args))
    monkeypatch.setattr(
        SyntheticEvaluator,
        "evaluate",
        lambda *args: Evaluation(
            "pass",
            components={"method": 12},
            solved=True,
            feedback={"private": object()},
        ),
    )
    request = command_body(1, step_id="sum", answer={"answer": 5})
    response = command(client, headers, "puzzles/wordle/submissions", request, 500)
    assert response["error"]["code"] == "internal_error"
    state = client.get(f"{API}/state", headers=headers).json()
    assert (
        state["revision"] == 1
        and state["score"]["total"] == 0
        and state["evidence"] == []
    )
    assert notices == []
    with Session(game_event[1]) as db:
        assert (
            db.scalar(select(Attempt).where(Attempt.team_id == UUID(team_id))) is None
        )
