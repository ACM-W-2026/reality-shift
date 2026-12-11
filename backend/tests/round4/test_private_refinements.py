"""Opt-in end-to-end regression against a private, locally assembled release."""

import os
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.settings import Settings
from app.engine.evaluator import Context
from app.engine.provision import provision_team, start_event
from app.evaluators.access_network import key, parse_edges
from app.evaluators.wordle import codeword
from app.main import create_app
from app.models import Team
from app.schemas.policy import EventPolicy
from app.services.content import load_pack
from app.services.sessions import now_utc
from tests.round1.test_commands import Commands


@pytest.fixture(scope="module")
def release():
    configured = os.environ.get("REALITY_REFINEMENTS_PRIVATE_PACK")
    if not configured:
        pytest.skip("Set REALITY_REFINEMENTS_PRIVATE_PACK to the refined local release")
    root = Path(configured)
    return (
        root,
        load_pack(root, synthetic=False),
        EventPolicy.model_validate_json((root / "event_policy.json").read_bytes()),
    )


def require(condition, message):
    if not condition:
        pytest.fail(message, pytrace=False)


def decide(game, choice):
    round_id = game.state["pending_decision"]["round_id"]
    response = game.client.post(
        "/api/v1/decisions",
        headers=game.headers,
        json=game.body(game.state["revision"], round_id=round_id, choice=choice),
    )
    require(response.is_success, "Could not commit rehearsal decision")
    game.snapshot()


def progress(game, puzzle):
    return next(item for item in game.state["progress"] if item["puzzle_id"] == puzzle)


def record(game, evidence_id):
    return next(
        (item for item in game.state["evidence"] if item["evidence_id"] == evidence_id),
        None,
    )


def recover(game, puzzle):
    game.send(f"{puzzle}/start")
    return game.send(f"{puzzle}/assistance")


def solve_digital(game, private):
    game.send("image-forensics/start")
    timer = game.state["question"]["timer"]
    require(timer is not None, "Digital Evidence has no investigation timer")
    deadline = datetime.fromisoformat(timer["deadline_at"])
    assert 118 < (deadline - now_utc()).total_seconds() <= 120
    answers = private["digital_evidence"]
    proof = private["provenance"]
    expected = [
        ("digital-asset", {"asset_id": answers["asset_id"]}, 2),
        (
            "digital-findings",
            {
                field: answers[field]
                for field in ("manipulation", "component", "observation")
            },
            7,
        ),
        (
            "digital-provenance",
            {
                "filename": proof["round2_file_name"],
                "account": proof["modifying_account_id"],
                "current_hash": proof["round2_current_game_hash_fragment"],
            },
            3,
        ),
        ("digital-origin", {"node": answers["origin"]}, 2),
    ]
    for step, answer, points in expected:
        assert game.state["question"]["step_id"] == step
        assert game.state["question"]["timer"] == timer
        require(
            game.answer(answer)["points_delta"] == points,
            "Digital Evidence score changed",
        )
    assert progress(game, "image-forensics")["points"] == 14
    assert record(game, "forensic-report") and record(game, "breach-origin")


def file_network(game, content, scenario):
    game.send("access-network/start")
    assert progress(game, "access-network")["attempts_remaining"] == 2
    private = content.private["access-network"]
    candidates = content.public["access-network"]["candidates"]
    genuine = {key(e) for e in parse_edges(private["genuine"])}
    answer = {
        "genuine": private["genuine"],
        "rejected": [
            edge for edge in candidates if key(parse_edges([edge])[0]) not in genuine
        ],
        "source": private["source"],
    }
    wrong = {**answer, "source": "F"}
    if scenario != "first":
        request = game.body(
            game.state["revision"], step_id="reconstruction", answer=wrong
        )
        result = game.send("access-network/submissions", body=request)
        assert result["points_delta"] == 0 and result["verdict"] == "fail"
        assert game.send("access-network/submissions", body=request) == result
        assert progress(game, "access-network")["status"] == "active"
        assert progress(game, "access-network")["attempts_remaining"] == 1
        game.reload()
        saved = game.state["question"]["payload"]["last_filing"]
        assert saved["source"] == "F" and saved["classifications"].count("genuine") == 9
    if scenario == "recovery":
        game.answer(wrong)
        assert progress(game, "access-network")["status"] == "exhausted"
        assert progress(game, "access-network")["attempts_remaining"] == 0
        game.send(
            "access-network/submissions",
            status=409,
            step_id="reconstruction",
            answer=answer,
        )
        game.send("access-network/assistance")
        assert progress(game, "access-network")["points"] == 2
    else:
        request = game.body(
            game.state["revision"], step_id="reconstruction", answer=answer
        )
        result = game.send("access-network/submissions", body=request)
        assert result["points_delta"] == 3
        assert game.send("access-network/submissions", body=request) == result
        game.send(
            "access-network/submissions",
            status=409,
            step_id="reconstruction",
            answer=answer,
        )
        game.reload()
        assert progress(game, "access-network")["points"] == 3


def solve_dijkstra(game, private):
    game.send("dijkstra/start")
    assert game.state["question"]["payload"]["source"] == private["source"]
    trace = private["answer_key"]["trace"]
    table = {
        "distances": {n: 0 if n == private["source"] else None for n in "ABCDEF"},
        "predecessors": dict.fromkeys("ABCDEF"),
        "settled": [],
    }
    assert game.answer(table)["points_delta"] == 1
    assert game.state["question"]["payload"]["settled"] == [private["source"]]
    require(
        game.state["question"]["payload"]["distances"] == trace[0]["distances_after"],
        "Source neighbours did not update after initialization",
    )
    for row in trace[1:]:
        assert game.answer({"node": row["node"]})["points_delta"] == 1
        if game.state["question"]["step_id"].startswith("relaxation-"):
            assert (
                game.answer(
                    {
                        "distances": row["distances_after"],
                        "predecessors": row["predecessors_after"],
                    }
                )["points_delta"]
                == 1
            )
    final = {k: private["answer_key"][k] for k in ("route", "cost", "predecessors")}
    assert game.answer(final)["points_delta"] == 3
    assert progress(game, "dijkstra")["points"] == 11


@pytest.mark.parametrize("set_id", ["A", "B", "C"])
@pytest.mark.parametrize(
    ("wordle", "network"),
    [("solved", "first"), ("assisted", "retry"), ("timed_out", "recovery")],
)
def test_private_gameplay_refinements(
    database, release, command_body, set_id, wordle, network
):
    database_url, engine = database
    root, pack, policy = release
    slug = f"refinements-{uuid4().hex}"
    with Session(engine) as db, db.begin():
        event = start_event(db, slug, policy, pack)
        event.opened_at = event.started_at
        actor, code = provision_team(db, event, "Refinements rehearsal", set_id)
        actor_id = actor.id
    settings = Settings(
        _env_file=None,
        database_url=database_url,
        app_env="test",
        private_data_dir=root,
        event_slug=slug,
    )
    content = pack.sets[set_id]
    private = content.private
    secret = codeword(private["wordle"]["answer"])
    with TestClient(create_app(settings)) as client:
        game = Commands(client, code, command_body)
        assert record(game, "access-codeword") is None
        game.send("wordle/start")
        assert record(game, "access-codeword") is None
        if wordle == "solved":
            assert game.answer({"guess": secret})["points_delta"] == 16
        elif wordle == "assisted":
            guess = "ZZZZZ" if secret != "ZZZZZ" else "XXXXX"
            for _ in range(6):
                assert game.answer({"guess": guess})["points_delta"] == 0
            response = game.send("wordle/assistance")
            require(
                secret in response["text"],
                "Assistance did not confirm assigned codeword",
            )
            assert response["points_delta"] == 0
        else:
            with engine.begin() as conn:
                conn.execute(
                    update(Team)
                    .where(Team.id == actor_id)
                    .values(round_deadline=now_utc() - timedelta(seconds=1))
                )
        game.reload()
        entry = record(game, "access-codeword")
        require(
            entry is not None and secret in entry["summary"],
            "Assigned codeword missing after reauthentication",
        )
        assert progress(game, "wordle")["status"] == wordle
        assert progress(game, "wordle")["points"] == (16 if wordle == "solved" else 0)
        if wordle != "timed_out":
            recover(game, "topological-sort")
        decide(game, "original")
        recover(game, "connections")
        recover(game, "metadata-trail")
        decide(game, "retain")
        game.send("deep-dive/start")
        timer = game.state["question"]["timer"]
        assert (
            58
            < (datetime.fromisoformat(timer["deadline_at"]) - now_utc()).total_seconds()
            <= 60
        )
        game.send("deep-dive/assistance")
        solve_digital(game, private["image-forensics"])
        decide(game, "source")
        file_network(game, content, network)
        solve_dijkstra(game, private["dijkstra"])
        game.send("evidence-seal/start")
        seal = private["evidence-seal"]
        assert (
            game.answer({"card_ids": seal["required_valid_card_ids"]})["points_delta"]
            == 2
        )
        require(
            len(game.state["question"]["payload"]["suspects"]) >= 3,
            "Named suspects missing",
        )
        name = seal["culprit"]
        if wordle != "solved" and seal["culprit_aliases"]:
            name = seal["culprit_aliases"][0].upper()
        require(
            game.answer({"culprit": name})["points_delta"] == 3,
            "Approved accusation failed",
        )
        game.reload()
        require(
            record(game, "access-codeword") == entry, "Recovered journal entry changed"
        )
        request = game.body(
            game.state["revision"],
            step_id="original-codeword",
            answer={"codeword": secret},
        )
        result = game.send("evidence-seal/submissions", body=request)
        assert result["points_delta"] == 1
        assert game.send("evidence-seal/submissions", body=request) == result
        game.reload()
        assert progress(game, "evidence-seal")["points"] == 6
        report = game.state["final_report"]
        assert (
            report["accusation_outcome"] == "confirmed" and report["codeword_correct"]
        )
        assert report["selected_source"] == private["dijkstra"]["source"]
        assert len(report["selected_card_ids"]) == 5


@pytest.mark.parametrize("set_id", ["A", "B", "C"])
def test_seal_aliases_and_alternative_suspects(release, set_id):
    _, pack, _ = release
    puzzle = "evidence-seal"
    content = pack.sets[set_id]
    public, private = content.public[puzzle], content.private[puzzle]
    evaluator = pack.evaluators[puzzle]
    context = Context(puzzle, set_id, public, private, (), {}, frozenset(), {})
    answer = evaluator.answer_model("accusation")
    approved = [private["culprit"], *private["culprit_aliases"]]
    for name in approved:
        result = evaluator.evaluate(
            context, "accusation", answer(culprit=f"  {name.swapcase()}  ")
        )
        require(result.components == {"accusation": 3}, "Approved alias failed")
    alternatives = [
        name for name in evaluator.suspects(public) if name != private["culprit"]
    ]
    assert len(alternatives) == 2
    for name in alternatives:
        result = evaluator.evaluate(context, "accusation", answer(culprit=name))
        assert not result.components
