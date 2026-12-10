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
