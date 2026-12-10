from copy import deepcopy

import pytest
from pydantic import ValidationError

from app.evaluators.deep_dive_content import validate_banks


def banks(set_id):
    public, private = [], []
    for n in range(1, 5):
        question_id = f"{set_id}{n}"
        public.append(
            {
                "question_id": question_id,
                "title": "Synthetic question",
                "prompt": "Synthetic prompt",
                "scope": "Synthetic scope",
                "eligibility_cutoff": None,
                "cutoff_rule": None,
                "response_window_seconds": 20,
                "response_limit": 1,
            }
        )
        answers = [
            {
                "canonical_id": f"id-{tier}-{j}",
                "canonical_name": f"Example {tier} {j}",
                "raw_tier": tier,
                "aliases": [],
            }
            for tier in (1, 3, 6, 10, 15)
            for j in range(5)
        ]
        private.append({"question_id": question_id, "canonical_answers": answers})
    return {"questions": public}, {"questions": private}


@pytest.mark.parametrize("set_id", ["A", "B", "C"])
def test_all_twelve_question_ids_and_tiers(set_id):
    public, private = banks(set_id)
    validate_banks(public, private, set_id)


def test_wrong_set_and_duplicate_tier_rejected():
    public, private = banks("A")
    with pytest.raises(ValueError):
        validate_banks(public, private, "B")
    broken = deepcopy(private)
    broken["questions"][0]["canonical_answers"][0]["raw_tier"] = 3
    with pytest.raises(ValidationError):
        validate_banks(public, broken, "A")


@pytest.mark.parametrize(
    ("action", "tier", "depth"),
    [("reject_review", None, 0), ("approve_review", "3", 3)],
)
def test_real_evaluator_progression_and_review(
    client, login, provision, command_body, game_event, action, tier, depth
):
    from datetime import timedelta
    from uuid import UUID

    from operations.test_operations import apply, ok
    from sqlalchemy.orm import Session

    from app.evaluators.deep_dive import DeepDive
    from app.models import Progress
    from app.services.sessions import now_utc

    team_id, credentials = provision()
    team = login(credentials)
    admin = login(provision(role="organiser")[1], "organiser")
    apply(
        client,
        admin,
        command_body,
        "unlock_round",
        team_id,
        round_id="r2",
        choice="original",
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
    pack = client.app.app.app.app.state.pack
    pack.evaluators["deep-dive"] = DeepDive()
    public, private = banks("A")
    pack.sets["A"].public["deep-dive"] = public
    pack.sets["A"].private["deep-dive"] = private
    state = ok(client.get("/api/v1/state", headers=team))
    route = "/api/v1/puzzles/deep-dive"
    started = ok(
        client.post(
            f"{route}/start", headers=team, json=command_body(state["revision"])
        )
    )
    refreshed = ok(client.get("/api/v1/state", headers=team))
    assert started["question"]["timer"] == refreshed["question"]["timer"]
    assert "canonical_answers" not in str(refreshed["question"])
    body = command_body(
        refreshed["revision"],
        step_id="question-1",
        answer={"answer": "Unlisted synthetic"},
    )
    result = ok(client.post(f"{route}/submissions", headers=team, json=body))
    assert result["points_delta"] == 1
    assert ok(client.post(f"{route}/submissions", headers=team, json=body)) == result
    queue = ok(client.get("/api/v1/organiser/reviews", headers=admin))
    assert len(queue) == 1
    apply(
        client,
        admin,
        command_body,
        action,
        team_id,
        review_id=queue[0]["id"],
        tier=tier,
    )
    current = ok(client.get("/api/v1/state", headers=team))
    assert current["question"]["payload"]["depth"] == depth
    assert current["score"]["total"] == (1 if depth else 0)
    with Session(game_event[1]) as db, db.begin():
        db.get(Progress, (UUID(team_id), "deep-dive")).step_deadline = (
            now_utc() - timedelta(seconds=1)
        )
    current = ok(client.get("/api/v1/state", headers=team))
    assert current["question"]["step_id"] == "question-3"
    for step in (3, 4):
        current = ok(
            client.post(
                f"{route}/submissions",
                headers=team,
                json=command_body(
                    current["revision"],
                    step_id=f"question-{step}",
                    answer={"answer": "Example 15 0"},
                ),
            )
        )["state"]
    assert current["score"]["total"] == (8 if depth else 7)
