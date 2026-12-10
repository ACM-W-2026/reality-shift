from app.engine.evaluator import Context
from app.evaluators.dijkstra import (
    Dijkstra,
    Relaxation,
    Selection,
    Table,
    shortest,
)
from app.evaluators.evidence_seal import (
    Accusation,
    Codeword,
    EvidenceSeal,
)
from app.evaluators.evidence_seal import (
    Selection as Cards,
)


def edge(a, b, w):
    return {"from": a, "to": b, "weight": w}


EDGES = [
    edge(*e)
    for e in [
        ("A", "B", 1),
        ("A", "C", 1),
        ("B", "C", 2),
        ("B", "D", 1),
        ("C", "D", 1),
        ("C", "E", 4),
        ("D", "E", 1),
        ("D", "F", 5),
        ("E", "F", 1),
    ]
]


def ctx(puzzle, public, private, state, prior):
    return Context(puzzle, "A", public, private, (), state, frozenset(), prior)


def test_dijkstra_initial_settlement_and_equal_predecessor():
    evaluator = Dijkstra()
    public = {"nodes": list("ABCDEF")}
    private = {
        "source": "A",
        "destination": "F",
        "graph": EDGES,
        "designated_relaxation_checkpoints": [
            {"settled_node": "B"},
            {"settled_node": "D"},
        ],
    }
    prior = {"access-network": {"edges": EDGES, "selected_source": "A"}}
    evaluator.validate_content(public, private)
    start = evaluator.start(ctx("dijkstra", public, private, {}, prior))
    initial = Table(
        distances={n: 0 if n == "A" else None for n in "ABCDEF"},
        predecessors=dict.fromkeys("ABCDEF"),
        settled=[],
    )
    first = evaluator.evaluate(
        ctx("dijkstra", public, private, start.state, prior), start.id, initial
    )
    assert first.next_step.state["settled"] == ["A"]
    assert first.next_step.state["distances"]["B"] == 1
    step = first.next_step
    wrong = evaluator.evaluate(
        ctx("dijkstra", public, private, step.state, prior),
        step.id,
        Selection(node="C"),
    )
    assert wrong.state["mistakes"] == 1
    result = evaluator.evaluate(
        ctx("dijkstra", public, private, step.state, prior),
        step.id,
        Selection(node="B"),
    )
    step = result.next_step
    projection = evaluator.project(
        ctx("dijkstra", public, private, step.state, prior), step.id
    ).payload
    assert "pending_distances" not in projection
    answer = Relaxation(
        distances=step.state["pending_distances"],
        predecessors=step.state["pending_predecessors"],
    )
    step = evaluator.evaluate(
        ctx("dijkstra", public, private, step.state, prior), step.id, answer
    ).next_step
    step = evaluator.evaluate(
        ctx("dijkstra", public, private, step.state, prior),
        step.id,
        Selection(node="C"),
    ).next_step
    assert step.state["predecessors"]["D"] == "B"
    route, cost, pred = shortest(
        [
            __import__(
                "app.evaluators.access_network", fromlist=["Edge"]
            ).Edge.model_validate(e)
            for e in EDGES
        ],
        "A",
    )
    assert (route, cost, pred["D"]) == (["A", "B", "D", "E", "F"], 4, "B")


def test_seal_requires_exact_five_and_original_codeword():
    evaluator = EvidenceSeal()
    public = {
        "cards": [
            {"card_id": str(i), "title": str(i), "content": {"description": "record"}}
            for i in range(8)
        ],
        "suspects": ["one", "two"],
        "registry_extract": {
            "account_id": "acct",
            "organisation": "Example",
            "clue": "Synthetic record",
        },
    }
    private = {"required_valid_card_ids": list("01234"), "culprit": "one"}
    prior = {"wordle": {"codeword": "SYNTH"}}
    evaluator.validate_content(public, private)
    c = ctx("evidence-seal", public, private, {}, prior)
    first = evaluator.evaluate(c, "evidence-selection", Cards(card_ids=list("0123")))
    assert not first.components
    second = evaluator.evaluate(
        ctx("evidence-seal", public, private, first.next_step.state, prior),
        "accusation",
        Accusation(culprit="one"),
    )
    assert second.components == {"accusation": 3}
    last = evaluator.evaluate(
        ctx("evidence-seal", public, private, second.next_step.state, prior),
        "original-codeword",
        Codeword(codeword="synth"),
    )
    assert last.solved and last.components == {"original-codeword": 1}


def test_three_incorrect_submissions_exhaust_only_after_three():
    evaluator = Dijkstra()
    public = {"nodes": list("ABCDEF")}
    private = {
        "source": "A",
        "destination": "F",
        "graph": EDGES,
        "designated_relaxation_checkpoints": [
            {"settled_node": "B"},
            {"settled_node": "D"},
        ],
    }
    prior = {"access-network": {"edges": EDGES, "selected_source": "A"}}
    state = evaluator.start(ctx("dijkstra", public, private, {}, prior)).state
    wrong = Table(
        distances=dict.fromkeys("ABCDEF"),
        predecessors=dict.fromkeys("ABCDEF"),
        settled=[],
    )
    for count in range(1, 4):
        result = evaluator.evaluate(
            ctx("dijkstra", public, private, state, prior), "initialize", wrong
        )
        state = result.state
        assert state["mistakes"] == count
        assert evaluator.is_exhausted(
            ctx("dijkstra", public, private, state, prior)
        ) == (count == 3)


def test_seal_decoy_and_incorrect_answer_get_no_credit():
    evaluator = EvidenceSeal()
    public = {
        "cards": [
            {"card_id": str(i), "title": str(i), "content": {"description": "record"}}
            for i in range(8)
        ],
        "suspects": ["one", "two"],
        "registry_extract": {
            "account_id": "acct",
            "organisation": "Example",
            "clue": "Synthetic record",
        },
    }
    private = {"required_valid_card_ids": list("01234"), "culprit": "one"}
    prior = {"wordle": {"codeword": "SYNTH"}}
    first = evaluator.evaluate(
        ctx("evidence-seal", public, private, {}, prior),
        "evidence-selection",
        Cards(card_ids=list("012345")),
    )
    assert not first.components
    second = evaluator.evaluate(
        ctx("evidence-seal", public, private, first.next_step.state, prior),
        "accusation",
        Accusation(culprit="two"),
    )
    assert not second.components
    last = evaluator.evaluate(
        ctx("evidence-seal", public, private, second.next_step.state, prior),
        "original-codeword",
        Codeword(codeword="wrong"),
    )
    assert last.solved and not last.components
