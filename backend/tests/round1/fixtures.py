"""Synthetic Round 1 bank for API and local browser rehearsal."""

from dataclasses import replace
from pathlib import Path

from app.engine.policies import REHEARSAL_POLICY
from app.evaluators.topological_sort import evaluator as topological
from app.evaluators.wordle import evaluator as wordle
from app.services.content import load_pack

WORD = "APPLE"
PAID_HINTS = ["It is a fruit.", "It grows on trees."]
CHRONOLOGY = ["EX2", "EX4", "EX1", "EX6", "EX3", "EX5"]
ORDERS = [
    ["EX1", "EX2", "EX3", "EX4", "EX5", "EX6"],
    ["EX1", "EX3", "EX5", "EX2", "EX4", "EX6"],
]
EDGES = [
    {"from": origin, "to": destination}
    for origin, destination in [
        ("EX1", "EX2"),
        ("EX1", "EX3"),
        ("EX2", "EX4"),
        ("EX3", "EX5"),
        ("EX4", "EX6"),
        ("EX5", "EX6"),
    ]
]
TIMES = {
    node: f"2040-02-04T09:{minute:02d}:00Z" for minute, node in enumerate(CHRONOLOGY)
}
PROPERTIES = {"source": "EX1", "sink": "EX6", "in_degree_2_record": "EX6"}
TIMELINE_HANDOFF = {"timeline_key": "SYNTHETIC-KEY", "timestamps_utc": TIMES}


def rehearsal():
    pack = load_pack(Path("private"), synthetic=True)
    for content in pack.sets.values():
        content.public["wordle"] = {"starting_clue": "A familiar orchard crop."}
        content.private["wordle"] = {"answer": WORD}
        content.public["topological-sort"] = {
            "records": [
                {
                    "record_id": node,
                    "name": f"Experiment {node}",
                    "raw_timestamp": instant,
                }
                for node, instant in TIMES.items()
            ],
            "dependency_clues": [
                {"text": f"{edge['to']} required the output of {edge['from']}."}
                for edge in EDGES
            ],
        }
        content.public["topological-sort"]["records"][0]["raw_timestamp"] = (
            "2040-02-04T14:30+05:30"
        )
        content.private["topological-sort"] = {
            "records": [
                {"id": node, "utc": instant} for node, instant in TIMES.items()
            ],
            "edges": EDGES,
            "timeline_key": TIMELINE_HANDOFF["timeline_key"],
        }
        word_manifest = content.manifest.puzzles["wordle"]
        word_manifest.recovery_state = {"codeword": WORD}
        word_manifest.hints = PAID_HINTS
        content.manifest.puzzles["topological-sort"].recovery_state = TIMELINE_HANDOFF
        wordle.validate_content(content.public["wordle"], content.private["wordle"])
        topological.validate_content(
            content.public["topological-sort"], content.private["topological-sort"]
        )
    pack.evaluators.update({"wordle": wordle, "topological-sort": topological})
    pack = replace(pack, fingerprint="round-one-rehearsal".ljust(64, "0"))
    puzzles = REHEARSAL_POLICY.puzzles | {
        "wordle": REHEARSAL_POLICY.puzzles["wordle"].model_copy(
            update={"attempt_limit": 6, "hint_costs": [1, 1]}
        ),
        "topological-sort": REHEARSAL_POLICY.puzzles["topological-sort"].model_copy(
            update={"attempt_limit": None, "hint_costs": []}
        ),
    }
    return pack, REHEARSAL_POLICY.model_copy(update={"puzzles": puzzles})
