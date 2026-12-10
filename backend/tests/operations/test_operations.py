import csv
from datetime import timedelta
from io import StringIO
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine.evaluator import Evaluation, ReviewReferral
from app.models import AuditEvent, Event, OrganiserRequest, Progress, Team
from app.schemas.operations import Tier
from app.services.sessions import now_utc, token_hash

API = "/api/v1"


def ok(response):
    assert response.status_code == 200, response.text
    return response.json()


def snapshot(client, headers):
    return ok(client.get(f"{API}/organiser/state", headers=headers))


def action_body(client, headers, command_body, action, team_id=None, **parameters):
    state = snapshot(client, headers)
    fields = {}
    if team_id:
        row = next(item for item in state["teams"] if item["team_id"] == team_id)
        fields = {"team_id": team_id, "expected_team_revision": row["revision"]}
    return command_body(
        state["revision"],
        action=action,
        confirmed=True,
        reason="Synthetic rehearsal",
        parameters=parameters,
        **fields,
    )


def apply(client, headers, command_body, action, team_id=None, **parameters):
    body = action_body(client, headers, command_body, action, team_id, **parameters)
    return ok(client.post(f"{API}/organiser/actions", headers=headers, json=body))


def test_roles_and_create_credentials_once(
    client, login, provision, command_body, game_event
):
    _, organiser = provision(role="organiser")
    _, projector = provision(role="projector")
    _, team = provision()
    organiser = login(organiser, "organiser")
    projector = login(projector, "organiser")
    team = login(team)
    for path in ("state", "reviews", "results.csv"):
        url = f"{API}/organiser/{path}"
        assert client.get(url).status_code == 401
        assert client.get(url, headers=team).status_code == 403
        assert client.get(url, headers=projector).status_code == 403
    body = action_body(
        client,
        organiser,
        command_body,
        "create_teams",
        teams=[
            {"display_name": "   Meridian  "},
            {"display_name": "Parallax", "set_id": "B"},
        ],
    )
    result = ok(client.post(f"{API}/organiser/actions", headers=organiser, json=body))
    first, second = result["credentials"]
    assert first["display_name"] == "Meridian"
    assert (first["set_id"], second["set_id"]) == ("C", "B")
    assert first["code"] != second["code"]
    assert (
        client.post(f"{API}/organiser/actions", headers=team, json=body).status_code
        == 403
    )
    replay = ok(client.post(f"{API}/organiser/actions", headers=organiser, json=body))
    assert replay["audit_id"] == result["audit_id"]
    assert replay["credentials"] is None and replay["delivery_already_consumed"]
    assert (
        client.post(
            f"{API}/organiser/actions",
            headers=organiser,
            json={
                **body,
                "reason": "Changed",
            },
        ).json()["error"]["code"]
        == "idempotency_conflict"
    )
    unauthorized = {**body, "confirmed": False}
    assert (
        client.post(
            f"{API}/organiser/actions", headers=organiser, json=unauthorized
        ).status_code
        == 422
    )
    changed = apply(
        client, organiser, command_body, "reassign_set", first["team_id"], set_id="A"
    )
    assert changed["revision"] == 2
    headers = login({"code": first["code"]})
    state = ok(client.get(f"{API}/state", headers=headers))
    assert state["display_name"] == "Meridian"
    admin = snapshot(client, organiser)
    assert admin["registered"] == 3 and admin["active"] == 0
    assert first["code"] not in str(admin)
    row = next(row for row in admin["teams"] if row["team_id"] == first["team_id"])
    assert row["session_active"] and row["set_id"] == "A"
    with Session(game_event[1]) as db:
        assert db.get(Team, UUID(first["team_id"])).code_hash == token_hash(
            first["code"]
        )
        record = db.scalar(
            select(OrganiserRequest).where(
                OrganiserRequest.request_id == UUID(body["request_id"])
            )
        )
        assert first["code"] not in str(record.result)
        audit = db.get(AuditEvent, UUID(result["audit_id"]))
        assert audit.details["reason"] == "Synthetic rehearsal"
        assert first["code"] not in str(audit.details)


def test_timers_freeze_recovery_reset_and_session_revocation(
    client, provision, login, command_body, monkeypatch
):
    from app.engine.evaluator import Step
    from app.engine.synthetic import SyntheticEvaluator

    monkeypatch.setattr(
        SyntheticEvaluator,
        "start",
        lambda _self, _context: Step("sum", duration_seconds=30),
    )
    team_id, team = provision()
    headers = login(team)
    admin = login(provision(role="organiser")[1], "organiser")
    path = f"{API}/puzzles/wordle"
    started = ok(client.post(f"{path}/start", headers=headers, json=command_body(0)))
    apply(client, admin, command_body, "pause_timer", team_id)
    paused = ok(client.get(f"{API}/state", headers=headers))
    assert paused["round_timer"]["status"] == "paused"
    assert paused["question"]["timer"]["status"] == "paused"
    assert (
        client.post(
            f"{path}/hints", headers=headers, json=command_body(paused["revision"])
        ).json()["error"]["code"]
        == "timer_paused"
    )
    apply(client, admin, command_body, "extend_timer", team_id, extension_seconds=60)
    extended = ok(client.get(f"{API}/state", headers=headers))
    assert (
        extended["round_timer"]["paused_remaining_ms"]
        == paused["round_timer"]["paused_remaining_ms"] + 60000
    )
    assert (
        extended["question"]["timer"]["paused_remaining_ms"]
        == paused["question"]["timer"]["paused_remaining_ms"] + 60000
    )
    apply(client, admin, command_body, "resume_timer", team_id)
    state = ok(client.get(f"{API}/state", headers=headers))
    assert state["round_timer"]["deadline_at"] > started["round_timer"]["deadline_at"]
    assert (
        state["question"]["timer"]["deadline_at"]
        > started["question"]["timer"]["deadline_at"]
    )
    apply(client, admin, command_body, "freeze")
    payload = command_body(state["revision"])
    assert (
        client.post(f"{path}/hints", headers=headers, json=payload).json()["error"][
            "code"
        ]
        == "event_frozen"
    )
    apply(client, admin, command_body, "unfreeze")
    ok(client.post(f"{path}/hints", headers=headers, json=payload))
    stale = action_body(client, admin, command_body, "revoke_session", team_id)
    apply(
        client,
        admin,
        command_body,
        "unlock_round",
        team_id,
        round_id="r2",
        choice="original",
    )
    state = ok(client.get(f"{API}/state", headers=headers))
    assert state["round_id"] == "r2" and len(state["evidence"]) >= 2
    assert [decision["choice"] for decision in state["decisions"]] == ["original"]
    row = snapshot(client, admin)["teams"][0]
    assert (
        row["puzzle_id"] == "connections"
        and row["hints"] == 1
        and row["assistance"] == 2
    )
    assert (
        client.post(f"{API}/organiser/actions", headers=admin, json=stale).json()[
            "error"
        ]["code"]
        == "stale_revision"
    )
    apply(client, admin, command_body, "revoke_session", team_id)
    assert client.get(f"{API}/state", headers=headers).status_code == 401
    headers = login(team)
    apply(client, admin, command_body, "reset_team", team_id)
    assert client.get(f"{API}/state", headers=headers).status_code == 401
    state = ok(client.get(f"{API}/state", headers=login(team)))
    assert (
        state["phase"] == "lobby" and not state["evidence"] and not state["decisions"]
    )
    assert state["score"]["total"] == 0 and state["progress"][0]["attempts_used"] == 0


def test_referral_reconciles_through_engine_and_survives_reset(
    client, login, provision, command_body, monkeypatch
):
    from app.engine.synthetic import SyntheticEvaluator

    evaluate = SyntheticEvaluator.evaluate

    def evaluate_review(self, context, step_id, answer):
        if context.puzzle_id != "deep-dive":
            return evaluate(self, context, step_id, answer)
        return Evaluation(
            "pass",
            components={"listed-answer": 15},
            solved=True,
            state={"depth": 2},
            review=ReviewReferral("review:sum", {"rare": Tier(points=6, depth=3)}),
        )

    monkeypatch.setattr(SyntheticEvaluator, "evaluate", evaluate_review)
    team_id, team = provision()
    team = login(team)
    admin = login(provision(role="organiser")[1], "organiser")
    apply(
        client,
        admin,
        command_body,
        "unlock_round",
        team_id,
        round_id="r2",
        choice="divergent",
    )
    apply(
        client,
        admin,
        command_body,
        "unlock_round",
        team_id,
        round_id="r3",
        choice="retain",
    )
    state = ok(client.get(f"{API}/state", headers=team))
    start = ok(
        client.post(
            f"{API}/puzzles/deep-dive/start",
            headers=team,
            json=command_body(state["revision"]),
        )
    )
    submitted = ok(
        client.post(
            f"{API}/puzzles/deep-dive/submissions",
            headers=team,
            json=command_body(
                start["revision"], step_id="sum", answer={"answer": 9001}
            ),
        )
    )
    queue = ok(client.get(f"{API}/organiser/reviews", headers=admin))
    assert submitted["state"]["score"]["total"] == 15 and len(queue) == 1
    assert queue[0]["answer"] == {"answer": 9001}
    assert "operands" in queue[0]["question"]["payload"]
    before = ok(client.get(f"{API}/leaderboard", headers=admin))
    assert before["entries"][0]["depth"] == 2
    invalid = action_body(
        client,
        admin,
        command_body,
        "approve_review",
        team_id,
        review_id=queue[0]["id"],
        tier="invented",
    )
    assert (
        client.post(f"{API}/organiser/actions", headers=admin, json=invalid).json()[
            "error"
        ]["code"]
        == "invalid_tier"
    )
    body = action_body(
        client,
        admin,
        command_body,
        "approve_review",
        team_id,
        review_id=queue[0]["id"],
        tier="rare",
    )
    result = ok(client.post(f"{API}/organiser/actions", headers=admin, json=body))
    assert (
        ok(client.post(f"{API}/organiser/actions", headers=admin, json=body)) == result
    )
    board = ok(client.get(f"{API}/leaderboard", headers=admin))
    assert board["entries"][0]["total"] == 18 and board["entries"][0]["depth"] == 5
    duplicate = action_body(
        client,
        admin,
        command_body,
        "approve_review",
        team_id,
        review_id=queue[0]["id"],
        tier="rare",
    )
    assert (
        client.post(f"{API}/organiser/actions", headers=admin, json=duplicate).json()[
            "error"
        ]["code"]
        == "review_closed"
    )
    apply(client, admin, command_body, "reset_team", team_id)
    approved = ok(client.get(f"{API}/organiser/reviews?status=approved", headers=admin))
    assert approved[0]["answer"] == {"answer": 9001}
    assert approved[0]["points_delta"] == 3 and not approved[0]["current_run"]


def test_ranking_visibility_finalization_and_csv(
    client, login, provision, command_body, game_event
):
    admin = login(provision(role="organiser")[1], "organiser")
    projector = login(provision(role="projector")[1], "organiser")
    teams = [provision() for _ in range(6)]
    team = login(teams[0][1])
    assert not ok(client.get(f"{API}/leaderboard", headers=team))["entries"]
    assert client.get(f"{API}/leaderboard").status_code == 401
    apply(client, admin, command_body, "set_visibility", visibility="visible")
    assert ok(client.get(f"{API}/leaderboard", headers=projector))["accessible"]
    apply(client, admin, command_body, "set_visibility", visibility="final_only")
    assert not ok(client.get(f"{API}/leaderboard", headers=projector))["accessible"]
    assert client.get(f"{API}/organiser/results.csv", headers=admin).status_code == 409
    now = now_utc()
    with Session(game_event[1]) as db, db.begin():
        event = db.scalar(select(Event).where(Event.slug == game_event[0].event_slug))
        assert event.policy_version == 1
        for index, (team_id, _) in enumerate(teams):
            row = db.get(Team, UUID(team_id))
            row.display_name = [
                "=Formula",
                "Lower depth",
                "Slower",
                "UUID tie",
                "UUID tie two",
                "More hints",
            ][index]
            row.started_at = now - timedelta(seconds=100 if index == 2 else 60)
            row.completed_at = now
            db.get(Progress, (row.id, "wordle")).points = 12 if index == 0 else 10
            db.get(Progress, (row.id, "deep-dive")).step_state = {
                "depth": 1 if index == 1 else 9
            }
            if index == 5:
                from app.models import HintUse

                db.add(
                    HintUse(
                        team_id=row.id,
                        puzzle_id="wordle",
                        number=1,
                        cost=1,
                        occurred_at=now,
                    )
                )
    apply(client, admin, command_body, "finalize")
    rankings = ok(client.get(f"{API}/leaderboard", headers=team))
    assert rankings["finalized"] and rankings["accessible"]
    entries = rankings["entries"]
    assert [row["team_handle"] for row in entries[:1]] == ["=Formula"]
    assert [row["team_handle"] for row in entries[1:3]] == [
        name
        for _, name in sorted(
            [(teams[3][0], "UUID tie"), (teams[4][0], "UUID tie two")]
        )
    ]
    assert [row["team_handle"] for row in entries[3:]] == [
        "More hints",
        "Slower",
        "Lower depth",
    ]
    assert set(entries[0]) == {
        "rank",
        "team_handle",
        "total",
        "depth",
        "elapsed_ms",
        "hints_used",
        "completed",
    }
    response = client.get(f"{API}/organiser/results.csv", headers=admin)
    assert response.status_code == 200 and response.headers["content-type"].startswith(
        "text/csv"
    )
    assert next(csv.DictReader(StringIO(response.text)))["team"] == "'=Formula"
    body = action_body(client, admin, command_body, "reset_team", teams[0][0])
    assert (
        client.post(f"{API}/organiser/actions", headers=admin, json=body).json()[
            "error"
        ]["code"]
        == "event_finalized"
    )
    apply(client, admin, command_body, "set_visibility", visibility="hidden")
    assert ok(client.get(f"{API}/leaderboard", headers=team))["entries"] == []
    assert len(ok(client.get(f"{API}/leaderboard", headers=admin))["entries"]) == 6


def test_review_rejection_and_reset_keep_original_answers(
    client, login, provision, command_body, game_event
):
    from uuid import uuid4

    from app.models import DeepDiveReview

    admin = login(provision(role="organiser")[1], "organiser")
    team_id, _ = provision()
    review_ids = [uuid4(), uuid4()]
    with Session(game_event[1]) as db, db.begin():
        team = db.get(Team, UUID(team_id))
        for index, review_id in enumerate(review_ids):
            db.add(
                DeepDiveReview(
                    id=review_id,
                    event_id=team.event_id,
                    team_id=team.id,
                    component_id=f"review:q{index}",
                    step_id=f"q{index}",
                    answer={"response": f"synthetic-{index}"},
                    question={"instructions": "Synthetic question"},
                    tiers={"rare": {"points": 3, "depth": 2}},
                    submitted_at=now_utc(),
                )
            )
    apply(
        client,
        admin,
        command_body,
        "reject_review",
        team_id,
        review_id=str(review_ids[0]),
    )
    assert snapshot(client, admin)["pending_reviews"] == 1
    assert snapshot(client, admin)["teams"][0]["score"] == 0
    apply(client, admin, command_body, "reset_team", team_id)
    assert snapshot(client, admin)["pending_reviews"] == 0
    for index, status in enumerate(("rejected", "voided")):
        history = ok(
            client.get(f"{API}/organiser/reviews?status={status}", headers=admin)
        )
        assert history[0]["id"] == str(review_ids[index])
        assert history[0]["answer"] == {"response": f"synthetic-{index}"}
        assert history[0]["points_delta"] == history[0]["depth_delta"] == 0


def test_closed_lobby_isolation_code_replacement_and_set_lock(
    event_factory,
    command_body,
):
    from fastapi.testclient import TestClient

    from app.engine.provision import provision_organiser
    from app.main import create_app

    settings, engine = event_factory(opened=False)
    with Session(engine) as db, db.begin():
        event = db.scalar(select(Event).where(Event.slug == settings.event_slug))
        actor, password = provision_organiser(db, event, "ops", "organiser")
        account = {"username": actor.username, "password": password}

    def sign_in(client, credential):
        response = client.post(f"{API}/auth/team", json={"code": credential["code"]})
        return {"Authorization": "Bearer " + ok(response)["access_token"]}

    with TestClient(create_app(settings)) as client:
        token = ok(client.post(f"{API}/auth/organiser", json=account))["access_token"]
        organiser = {"Authorization": "Bearer " + token}
        roster = apply(
            client,
            organiser,
            command_body,
            "create_teams",
            teams=[{"display_name": f"Investigator {i}"} for i in range(6)],
        )["credentials"]
        assert [item["set_id"] for item in roster] == list("ABCABC")
        assert len({item["code"] for item in roster}) == 6
        first, other = roster[2], roster[1]
        headers = sign_in(client, first)
        other_headers = sign_in(client, other)

        def state(headers):
            return ok(client.get(f"{API}/state", headers=headers))

        assert state(headers)["phase"] == "lobby"
        assert not state(headers)["can_start"]
        assert state(headers)["round_timer"]["status"] == "idle"
        assert snapshot(client, organiser)["ready"] == 2
        start = f"{API}/puzzles/wordle/start"
        request = command_body(state(headers)["revision"])
        blocked = client.post(start, headers=headers, json=request)
        assert blocked.status_code == 409
        assert blocked.json()["error"]["code"] == "event_closed"
        assert state(headers)["revision"] == request["expected_revision"]

        apply(client, organiser, command_body, "open_event")
        assert state(headers)["can_start"]
        assert state(headers)["round_timer"]["status"] == "idle"
        started = ok(client.post(start, headers=headers, json=request))
        assert started["round_timer"]["status"] == "running"
        data = started["question"]["payload"]["operands"]
        solved = ok(
            client.post(
                f"{API}/puzzles/wordle/submissions",
                headers=headers,
                json=command_body(
                    started["revision"], step_id="sum", answer={"answer": sum(data)}
                ),
            )
        )["state"]
        assert solved["score"]["total"] == 16 and solved["evidence"]
        waiting = state(other_headers)
        assert waiting["phase"] == "lobby"
        assert waiting["score"]["total"] == 0 and waiting["evidence"] == []
        assert waiting["decisions"] == [] and waiting["round_timer"]["status"] == "idle"

        rotate = action_body(
            client, organiser, command_body, "rotate_access_code", first["team_id"]
        )
        replacement = ok(
            client.post(f"{API}/organiser/actions", headers=organiser, json=rotate)
        )
        (new_code,) = replacement["credentials"]
        assert new_code["set_id"] == "C" and new_code["code"] != first["code"]
        replay = ok(
            client.post(f"{API}/organiser/actions", headers=organiser, json=rotate)
        )
        assert replay["delivery_already_consumed"] and replay["credentials"] is None
        assert client.get(f"{API}/state", headers=headers).status_code == 401
        assert (
            client.post(f"{API}/auth/team", json={"code": first["code"]}).status_code
            == 401
        )
        recovered = state(sign_in(client, new_code))
        assert recovered["phase"] == "investigating"
        for field in ("team_id", "score", "evidence", "decisions", "round_timer"):
            assert recovered[field] == solved[field]

        apply(client, organiser, command_body, "reset_team", first["team_id"])
        change = action_body(
            client,
            organiser,
            command_body,
            "reassign_set",
            first["team_id"],
            set_id="A",
        )
        denied = client.post(f"{API}/organiser/actions", headers=organiser, json=change)
        assert (
            denied.status_code == 409
            and denied.json()["error"]["code"] == "team_started"
        )
        assert state(other_headers)["revision"] == waiting["revision"]
