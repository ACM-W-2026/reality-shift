from app.engine.evaluator import Context
from app.evaluators.access_network import Reconstruction, evaluator


def edge(a, b, weight):
    return {"from": a, "to": b, "weight": weight}


CANDIDATES = [
    edge(a, b, i + 1)
    for i, (a, b) in enumerate(
        [
            ("A", "B"),
            ("A", "C"),
            ("A", "D"),
            ("A", "E"),
            ("B", "C"),
            ("B", "D"),
            ("B", "E"),
            ("B", "F"),
            ("C", "D"),
            ("C", "E"),
            ("C", "F"),
            ("D", "E"),
        ]
    )
]
PUBLIC = {"candidates": CANDIDATES}
PRIVATE = {"genuine": CANDIDATES[:9], "source": "A"}


def context():
    return Context("access-network", "A", PUBLIC, PRIVATE, (), {}, frozenset(), {})


def test_weighted_undirected_validation_and_scoring():
    evaluator.validate_content(PUBLIC, PRIVATE)
    reversed_edges = [edge(e["to"], e["from"], e["weight"]) for e in CANDIDATES[:9]]
    answer = Reconstruction(genuine=reversed_edges, rejected=CANDIDATES[9:], source="A")
    result = evaluator.evaluate(context(), "reconstruction", answer)
    assert result.solved and sum(result.components.values()) == 3
    reversed_edges[0]["weight"] += 1
    wrong = evaluator.evaluate(
        context(),
        "reconstruction",
        Reconstruction(genuine=reversed_edges, rejected=CANDIDATES[9:], source="A"),
    )
    assert "genuine-edges" not in wrong.components


def test_duplicate_cannot_replace_distinct_connection():
    duplicate = CANDIDATES[:8] + [CANDIDATES[0]]
    result = evaluator.evaluate(
        context(),
        "reconstruction",
        Reconstruction(genuine=duplicate, rejected=CANDIDATES[9:], source="A"),
    )
    assert "genuine-edges" not in result.components
