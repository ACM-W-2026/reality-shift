"""Opt-in audit against assembled engine content. Failure output omits pack values."""

import json
import os
from dataclasses import replace
from datetime import datetime
from itertools import permutations
from pathlib import Path

import pytest

from app.engine.evaluator import Context
from app.evaluators.topological_sort import evaluator as topological
from app.evaluators.topological_sort import utc_timestamp
from app.evaluators.wordle import codeword
from app.evaluators.wordle import evaluator as wordle


def check(condition, message):
    if not condition:
        pytest.fail(message, pytrace=False)


@pytest.mark.parametrize("set_id", ["A", "B", "C"])
def test_private_round_one(set_id):
    pack_root = os.environ.get("REALITY_ROUND1_PRIVATE_PACK")
    if not pack_root:
        pytest.skip("Set REALITY_ROUND1_PRIVATE_PACK to an assembled backend pack")
    root = Path(pack_root) / "sets" / set_id
    try:
        public = json.loads((root / "public.json").read_text())["puzzles"]
        private = json.loads((root / "private.json").read_text())["puzzles"]
        manifest = json.loads((root / "manifest.json").read_text())["puzzles"]

        def ctx(puzzle):
            return Context(
                puzzle, set_id, public[puzzle], private[puzzle], (), {}, frozenset(), {}
            )

        word = ctx("wordle")
        wordle.validate_content(word.public, word.private)
        word = replace(word, step_state=wordle.start(word).state)
        target = codeword(word.private["answer"])
        solved = wordle.evaluate(
            word, "guess", wordle.answer_model("guess")(guess=target)
        )
        check(
            solved.solved and sum(solved.components.values()) == 16,
            "Private codeword did not solve",
        )
        word_handoff = manifest["wordle"]
        check(
            word_handoff["recovery_state"].get("codeword") == target,
            "Codeword recovery mismatch",
        )
        check(
            len(word_handoff["hints"]) == 2
            and all(
                isinstance(hint, str) and hint.strip() for hint in word_handoff["hints"]
            ),
            "Expected two paid hints",
        )

        timeline = ctx("topological-sort")
        topological.validate_content(timeline.public, timeline.private)
        expected = timeline.private
        times = {
            record["id"]: utc_timestamp(record["utc"]) for record in expected["records"]
        }
        chronology = sorted(times, key=lambda node: datetime.fromisoformat(times[node]))
        result = topological.evaluate(
            timeline,
            "timeline",
            topological.answer_model("timeline")(
                timestamps_utc=times,
                order=chronology,
                latest_timestamp_utc=times[chronology[-1]],
            ),
        )
        check(
            result.components == {"timeline": 2}, "Private UTC timeline did not solve"
        )
        timeline = replace(timeline, step_state=result.next_step.state)
        links = expected["edges"]
        ordering_count = 0
        for order in permutations(times):
            is_valid = all(
                order.index(link["from"]) < order.index(link["to"]) for link in links
            )
            result = topological.evaluate(
                timeline,
                "dependencies",
                topological.answer_model("dependencies")(
                    edges=links, order=list(order)
                ),
            )
            check(
                (result.verdict == "pass") == is_valid,
                "Private dependency order acceptance mismatch",
            )
            ordering_count += is_valid
        check(ordering_count > 0, "No valid dependency order found")
        props = {
            "source": expected["source"],
            "sink": expected["sink"],
            "in_degree_2_record": expected["in_degree_2_record"],
        }
        solved = topological.evaluate(
            timeline, "properties", topological.answer_model("properties")(**props)
        )
        check(
            solved.solved and solved.components == {"properties": 3},
            "Private graph properties did not solve",
        )
        recover = manifest["topological-sort"]["recovery_state"]
        check(
            solved.state
            == {key: recover.get(key) for key in ("timeline_key", "timestamps_utc")},
            "Timeline recovery mismatch",
        )
    except (OSError, KeyError, ValueError, AttributeError, TypeError, OverflowError):
        pytest.fail(
            f"Could not verify staged Set {set_id} Round 1 content", pytrace=False
        )
