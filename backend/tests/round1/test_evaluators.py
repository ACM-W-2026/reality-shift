from dataclasses import replace

import pytest

from app.engine.evaluator import Context
from app.evaluators.topological_sort import utc_timestamp
from app.evaluators.wordle import Guess, codeword, tiles

from .fixtures import (
    CHRONOLOGY,
    EDGES,
    ORDERS,
    PROPERTIES,
    TIMELINE_HANDOFF,
    TIMES,
    rehearsal,
)


def context(puzzle):
    pack, _ = rehearsal()
    fixture = pack.sets["A"]
    return pack.evaluators[puzzle], Context(
        puzzle,
        "A",
        fixture.public[puzzle],
        fixture.private[puzzle],
        (),
        {},
        frozenset(),
        {},
    )


@pytest.mark.parametrize("attempt,score", list(enumerate((16, 16, 15, 14, 13, 12), 1)))
def test_speed_scores_and_hint_schedule(attempt, score):
    wordle, ctx = context("wordle")
    ctx = replace(ctx, step_state=wordle.start(ctx).state)
    for guesses in range(attempt):
        projection = wordle.project(ctx, "guess").payload
        assert len(projection["guesses"]) == guesses
        assert not {"answer", "codeword", "hints"} & projection.keys()
        assert wordle.hint_unlocked(ctx, 0) == (guesses >= 3)
        assert wordle.hint_unlocked(ctx, 1) == (guesses >= 5)
        result = wordle.evaluate(
            ctx, "guess", Guess(guess="apple" if guesses == attempt - 1 else "allee")
        )
        ctx = replace(ctx, step_state=result.state)
    assert sum(result.components.values()) == score
    assert (result.solved, result.state["codeword"]) == (True, "APPLE")


def test_duplicate_letters_and_punctuation():
    assert tiles("ALLEY", "APPLE") == [
        "correct",
        "present",
        "absent",
        "present",
        "absent",
    ]
    assert tiles("PIPER", "APPLE") == [
        "present",
        "absent",
        "correct",
        "present",
        "absent",
    ]
    assert codeword(" O’Neal ") == "ONEAL"


@pytest.mark.parametrize("order", ORDERS)
def test_topological_stages(order):
    evaluator, ctx = context("topological-sort")
    payload = evaluator.project(ctx, "timeline").payload
    assert set(payload) == {"records"}
    timeline = evaluator.answer_model("timeline")(
        timestamps_utc=TIMES,
        order=CHRONOLOGY,
        latest_timestamp_utc=TIMES[CHRONOLOGY[-1]],
    )
    assert utc_timestamp("2040-02-04T02:00:00+05:30") == "2040-02-03T20:30:00Z"
    original_offset = dict(TIMES)
    original_offset[CHRONOLOGY[0]] = "2040-02-04T14:30+05:30"
    unconverted = timeline.model_copy(update={"timestamps_utc": original_offset})
    assert evaluator.evaluate(ctx, "timeline", unconverted).verdict == "fail"
    wrong_latest = timeline.model_copy(
        update={"latest_timestamp_utc": TIMES[CHRONOLOGY[0]]}
    )
    assert evaluator.evaluate(ctx, "timeline", wrong_latest).verdict == "fail"
    result = evaluator.evaluate(ctx, "timeline", timeline)
    assert result.components == {"timeline": 2}
    ctx = replace(ctx, step_state=result.next_step.state)
    assert "edges" not in evaluator.project(ctx, "dependencies").payload
    model = evaluator.answer_model("dependencies")
    for invalid_edges, invalid_order in [(EDGES, CHRONOLOGY), ([EDGES[0]] * 6, order)]:
        result = evaluator.evaluate(
            ctx, "dependencies", model(edges=invalid_edges, order=invalid_order)
        )
        assert result.verdict == "fail" and not result.components
    result = evaluator.evaluate(
        ctx, "dependencies", model(edges=EDGES[::-1], order=order)
    )
    assert result.components == {"dependencies": 5}
    ctx = replace(ctx, step_state=result.next_step.state)
    assert len(evaluator.project(ctx, "properties").payload["edges"]) == 6
    result = evaluator.evaluate(
        ctx, "properties", evaluator.answer_model("properties")(**PROPERTIES)
    )
    assert result.components == {"properties": 3}
    assert result.solved and result.state == TIMELINE_HANDOFF
