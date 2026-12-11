from copy import deepcopy
from dataclasses import replace

import pytest
from pydantic import ValidationError

from app.engine.evaluator import Context
from app.evaluators.connections import Selection
from app.evaluators.connections import evaluator as connections
from app.evaluators.metadata_trail import Finding
from app.evaluators.metadata_trail import evaluator as metadata


def connection_context(set_id):
    tiles = [f"Token {set_id}-{index:02}" for index in range(16)]
    groups = [
        {
            "id": f"sector-{index}",
            "title": f"Theme {index}",
            "tiles": tiles[index * 4 : index * 4 + 4],
        }
        for index in range(4)
    ]
    return Context(
        "connections",
        set_id,
        {"tiles": tiles},
        {"groups": groups},
        (),
        {},
        frozenset(),
        {},
    )


def metadata_context(set_id, history=("original",)):
    hour = {"A": 3, "B": 7, "C": 11}[set_id]
    files = [
        {
            "filename": f"fixture-{index}.txt",
            "modified_utc": f"2031-03-04T{hour:02}:{minute:02}:00Z",
            "modified_by": f"TEST-{index}",
            "hash_before": f"000{index}",
            "hash_after": "1234" if index == 6 else f"000{index}",
            "history": ["Synthetic write" if index == 6 else "Synthetic record"],
        }
        for index, minute in enumerate((1, 2, 3, 4, 5, 35, 40))
    ]
    return Context(
        "metadata-trail",
        set_id,
        {"files": files, "lock_time_utc": "private sentinel"},
        {},
        history,
        {},
        frozenset({"archive-sectors"}),
        {
            "topological-sort": {
                "timestamps_utc": {
                    "later": f"2031-03-04T{hour + 1:02}:10:00+01:00",
                    "earlier": f"2031-03-04T{hour:02}:05:00Z",
                }
            }
        },
    )


@pytest.mark.parametrize("set_id", ["A", "B", "C"])
@pytest.mark.parametrize("mistakes", [0, 1, 2, 3])
def test_connections_score_reload_and_hints(set_id, mistakes):
    context = connection_context(set_id)
    connections.validate_content(context.public, context.private)
    groups = context.private["groups"]
    step = connections.start(context)
    context = replace(context, step_state=step.state)
    initial = connections.project(context, step.id).payload
    assert set(initial["tiles"]) == set(context.public["tiles"])
    assert initial["solved_groups"] == []
    assert "Theme" not in repr(initial)
    assert (
        len({tuple(connections.start(context).state["tile_order"]) for _ in range(5)})
        > 1
    )

    for index in range(mistakes):
        attempt = Selection(tiles=[*groups[0]["tiles"][:3], groups[1]["tiles"][index]])
        miss = connections.evaluate(context, step.id, attempt)
        assert miss.feedback["one_away"]
        context = replace(context, step_state=miss.state)
        repeat = connections.evaluate(context, step.id, attempt)
        assert repeat.state is None and not repeat.components

    credit = {}
    for index, group in enumerate(groups):
        answer = Selection(tiles=group["tiles"])
        result = connections.evaluate(context, step.id, answer)
        credit.update(result.components)
        context = replace(context, step_state=result.state)
        if result.solved:
            break
        reload_context = replace(context, step_state=deepcopy(result.state))
        projection = connections.project(reload_context, step.id).payload
        assert projection["tiles"] == [
            tile
            for tile in initial["tiles"]
            if tile
            not in {
                member for solved in groups[: index + 1] for member in solved["tiles"]
            }
        ]
        assert projection["solved_groups"][-1]["title"] == group["title"]
        assert connections.reveal_hint(context, 0).endswith(groups[index + 1]["title"])
        assert (
            connections.reveal_hint(context, 1).split(": ", 1)[1] in projection["tiles"]
        )
        assert not connections.evaluate(context, step.id, answer).components

    assert result.solved and sum(credit.values()) == 16 - mistakes
    assert result.state == {"sector_ids": [group["id"] for group in groups]}


def test_connections_exhausted_and_invalid():
    context = connection_context("A")
    groups = context.private["groups"]
    context = replace(context, step_state=connections.start(context).state)
    with pytest.raises(ValidationError):
        Selection(tiles=["duplicate"] * 4)
    unknown = Selection(tiles=[str(index) for index in range(4)])
    assert connections.evaluate(context, "group", unknown).state is None
    for index in range(4):
        miss = Selection(tiles=[*groups[0]["tiles"][:3], groups[1]["tiles"][index]])
        result = connections.evaluate(context, "group", miss)
        context = replace(context, step_state=result.state)
    assert connections.is_exhausted(context)
    assert connections.project(context, "group").payload["mistakes_remaining"] == 0
    correct = Selection(tiles=groups[0]["tiles"])
    assert not connections.evaluate(context, "group", correct).components


@pytest.mark.parametrize("set_id,hour", [("A", 3), ("B", 7), ("C", 11)])
def test_metadata_score_provenance_and_branch(set_id, hour):
    context = metadata_context(set_id)
    metadata.validate_content(context.public, context.private)
    assert metadata.start(context).id == "findings"
    projected = metadata.project(context, "findings").payload
    divergent = metadata.project(
        replace(context, history=("divergent",)), "findings"
    ).payload
    assert divergent == projected | {"presentation": "divergent"}
    assert "lock_time_utc" not in projected and "private sentinel" not in repr(
        projected
    )
    answer = Finding(
        lock_time_utc=f"{hour:02}:30",
        suspect_file="fixture-6.txt",
        backup_file="fixture-5.txt",
        account_id="TEST-6",
    )
    result = metadata.evaluate(context, "findings", answer)
    assert result.solved and sum(result.components.values()) == 6
    assert result.state == {
        "file_id": "fixture-6.txt",
        "account_id": "TEST-6",
        "current_hash": "1234",
        "modified_utc": f"2031-03-04T{hour:02}:40:00+00:00",
    }
    moved = replace(
        context,
        prior_states={
            "topological-sort": {
                "timestamps_utc": {"latest": f"2031-03-04T{hour:02}:11:00Z"},
            }
        },
    )
    assert metadata.evaluate(moved, "findings", answer).components == {
        "suspicious-write": 2,
        "backup-touch": 1,
        "modifying-account": 1,
    }


def test_metadata_partial_credit_and_distinct_single_report():
    context = metadata_context("A")
    answer = {
        "lock_time_utc": "03:29",
        "suspect_file": "fixture-6.txt",
        "backup_file": "fixture-5.txt",
        "account_id": "TEST-1",
    }
    with pytest.raises(ValidationError):
        Finding.model_validate(answer | {"backup_file": answer["suspect_file"]})
    with pytest.raises(ValidationError):
        Finding.model_validate(answer | {"lock_time_utc": "25:00"})
    unknown = Finding.model_validate(answer | {"suspect_file": "unknown"})
    assert metadata.evaluate(context, "findings", unknown).state is None
    result = metadata.evaluate(context, "findings", Finding.model_validate(answer))
    assert result.components == {"suspicious-write": 2, "backup-touch": 1}
    context = replace(context, step_state=result.state)
    assert metadata.is_exhausted(context)
    corrected = Finding.model_validate(
        answer | {"lock_time_utc": "03:30", "account_id": "TEST-6"}
    )
    assert not metadata.evaluate(context, "findings", corrected).components


def rehearsal_pack():
    from pathlib import Path

    from app.engine.policies import REHEARSAL_POLICY
    from app.services.content import EvidenceSpec, Handoff, load_pack

    original = load_pack(Path("private"), synthetic=True)
    for set_id, content in original.sets.items():
        for context, evaluator in (
            (connection_context(set_id), connections),
            (metadata_context(set_id), metadata),
        ):
            puzzle = context.puzzle_id
            evaluator.validate_content(context.public, context.private)
            content.public[puzzle] = context.public
            content.private[puzzle] = context.private
            if puzzle == "connections":
                ids = ["archive-sectors"]
                state = {
                    "sector_ids": [group["id"] for group in context.private["groups"]]
                }
            else:
                ids = ["file-provenance", "lab-access"]
                _, fixture, _ = metadata.targets(context)
                state = {
                    "file_id": fixture.filename,
                    "account_id": fixture.modified_by,
                    "current_hash": fixture.hash_after,
                    "modified_utc": fixture.modified_utc.isoformat(),
                }
            content.manifest.puzzles[puzzle] = Handoff(
                solved_evidence=ids,
                recovery_evidence=ids,
                recovery_text="Synthetic recovery.",
                recovery_state=state,
                hints=["Category", "Tile"] if puzzle == "connections" else [],
            )
            for evidence_id in ids:
                content.manifest.evidence[evidence_id] = EvidenceSpec(
                    title=evidence_id,
                    summary="Synthetic Round 2 evidence.",
                    asset_ids=[],
                )
    pack = replace(
        original,
        evaluators={
            **original.evaluators,
            "connections": connections,
            "metadata-trail": metadata,
        },
    )
    policy = REHEARSAL_POLICY.model_copy(deep=True)
    for puzzle in ("connections", "metadata-trail"):
        policy.puzzles[puzzle] = policy.puzzles[puzzle].model_copy(
            update={
                "attempt_limit": 4 if puzzle == "connections" else None,
                "hint_costs": [1, 1] if puzzle == "connections" else [],
                "assistance_penalty": 0,
            },
        )
    return pack, policy


def provision_round_two(db, event, set_id="A"):
    from app.engine.provision import provision_team
    from app.models import NarrativeDecision, Progress
    from app.services.sessions import now_utc

    team, code = provision_team(db, event, "Synthetic investigator", set_id)
    team.round_number = 2
    team.started_at = now_utc()
    db.add(
        NarrativeDecision(
            team_id=team.id, round_number=1, choice="divergent", recorded_at=now_utc()
        )
    )
    for puzzle in ("wordle", "topological-sort"):
        row = db.get(Progress, (team.id, puzzle))
        row.status = "solved"
        row.step_state = (
            metadata_context(set_id).prior_states["topological-sort"]
            if puzzle == "topological-sort"
            else {}
        )
    db.get(Progress, (team.id, "connections")).status = "available"
    return team, code


@pytest.mark.parametrize("set_id,hour", [("A", 3), ("B", 7), ("C", 11)])
@pytest.mark.parametrize("recovery", ["assisted", "timed_out"])
def test_http_round_two_replay_and_recovery(
    database, command_body, monkeypatch, recovery, set_id, hour
):
    from datetime import timedelta
    from uuid import uuid4

    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session

    from app import main
    from app.core.settings import Settings
    from app.engine.provision import start_event
    from app.models import Progress, Team
    from app.services.sessions import now_utc

    url, engine = database
    pack, policy = rehearsal_pack()
    slug = f"round-two-{uuid4().hex}"
    with Session(engine) as db, db.begin():
        event = start_event(db, slug, policy, pack)
        event.opened_at = event.started_at
        team, code = provision_round_two(db, event, set_id)
        team_id = team.id

    monkeypatch.setattr(main, "load_pack", lambda *_args, **_kwargs: pack)
    settings = Settings(
        _env_file=None, database_url=url, app_env="test", event_slug=slug
    )
    with TestClient(main.create_app(settings)) as client:
        login = client.post("/api/v1/auth/team", json={"code": code})
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        def get():
            response = client.get("/api/v1/state", headers=headers)
            assert response.status_code == 200, response.text
            return response.json()

        def post(path, body):
            response = client.post(
                "/api/v1/puzzles/" + path, json=body, headers=headers
            )
            assert response.status_code == 200, response.text
            return response.json()

        state = post("connections/start", command_body(get()["revision"]))
        body = command_body(
            state["revision"],
            step_id="group",
            answer={"tiles": connection_context(set_id).private["groups"][0]["tiles"]},
        )
        result = post("connections/submissions", body)
        assert result["points_delta"] == 3
        assert post("connections/submissions", body) == result
        assert (
            get()["question"]["payload"]["solved_groups"]
            == result["state"]["question"]["payload"]["solved_groups"]
        )

        if recovery == "assisted":
            groups = connection_context(set_id).private["groups"]
            assert get()["question"]["payload"]["mistakes_remaining"] == 4
            hint_body = command_body(get()["revision"])
            hint = post("connections/hints", hint_body)
            assert hint["text"] == f"Unsolved category: {groups[1]['title']}"
            assert hint["points_delta"] == -1
            assert post("connections/hints", hint_body) == hint
            second = post("connections/hints", command_body(get()["revision"]))
            assert second["points_delta"] == -1
            assert second["text"].removeprefix("Tile in an unsolved category: ") in {
                tile for group in groups[1:] for tile in group["tiles"]
            }
            assert get()["question"]["revealed_hints"] == [hint["text"], second["text"]]
            for number in range(4):
                wrong = groups[1]["tiles"][:3] + [groups[2]["tiles"][number]]
                state = post(
                    "connections/submissions",
                    command_body(
                        get()["revision"], step_id="group", answer={"tiles": wrong}
                    ),
                )["state"]
                assert state["question"]["payload"]["mistakes_remaining"] == 3 - number
                assert state["progress"][2]["status"] == (
                    "exhausted" if number == 3 else "active"
                )
            result = post("connections/assistance", command_body(get()["revision"]))
            assert result["state"]["progress"][2]["status"] == recovery
            state = post("metadata-trail/start", command_body(get()["revision"]))
            assert state["question"]["payload"]["presentation"] == "divergent"
            answer = {
                "lock_time_utc": f"{hour:02}:30",
                "suspect_file": "fixture-6.txt",
                "backup_file": "fixture-5.txt",
                "account_id": "TEST-6",
            }
            result = post(
                "metadata-trail/submissions",
                command_body(state["revision"], step_id="findings", answer=answer),
            )
            assert result["points_delta"] == 6
            assert set(result["unlocked_evidence_ids"]) == {
                "file-provenance",
                "lab-access",
            }
        else:
            with Session(engine) as db, db.begin():
                db.get(Team, team_id).round_deadline = now_utc() - timedelta(seconds=1)
            state = get()
            assert state["pending_decision"]["round_id"] == "r2"
            assert {item["evidence_id"] for item in state["evidence"]} == {
                "archive-sectors",
                "file-provenance",
                "lab-access",
            }

    with Session(engine) as db:
        assert db.get(Progress, (team_id, "connections")).status == recovery
        assert (
            len(db.get(Progress, (team_id, "connections")).step_state["sector_ids"])
            == 4
        )
        provenance = db.get(Progress, (team_id, "metadata-trail"))
        assert provenance.status == ("solved" if recovery == "assisted" else recovery)
        assert provenance.step_state["current_hash"] == "1234"
        assert provenance.step_state["modified_utc"].startswith(f"2031-03-04T{hour:02}:40")
