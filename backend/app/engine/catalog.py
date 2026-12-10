from dataclasses import dataclass

from app.schemas.game import PuzzleId, RoundId


@dataclass(frozen=True)
class Puzzle:
    id: PuzzleId
    cap: int
    marvel: bool = False


ROUNDS: dict[RoundId, tuple[Puzzle, ...]] = {
    "r1": (Puzzle("wordle", 16, True), Puzzle("topological-sort", 10)),
    "r2": (Puzzle("connections", 16, True), Puzzle("metadata-trail", 6)),
    "r3": (Puzzle("deep-dive", 18, True), Puzzle("image-forensics", 14)),
    "r4": (
        Puzzle("access-network", 3),
        Puzzle("dijkstra", 11),
        Puzzle("evidence-seal", 6),
    ),
}
SET_IDS = ("A", "B", "C")
ROUND_IDS = tuple(ROUNDS)
PUZZLES = {puzzle.id: puzzle for puzzles in ROUNDS.values() for puzzle in puzzles}
CHOICES = {
    "r1": ("original", "divergent"),
    "r2": ("isolate", "retain"),
    "r3": ("source", "content"),
}
