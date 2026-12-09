from app.engine.catalog import PUZZLES
from app.schemas.policy import EventPolicy, PuzzlePolicy

REHEARSAL_POLICY = EventPolicy(
    version=1,
    leaderboard_visibility="hidden",
    round_duration_seconds={"r1": 660, "r2": 660, "r3": 780, "r4": 720},
    puzzles={
        puzzle: PuzzlePolicy(
            attempt_limit=3,
            hint_costs=[1],
            assistance_penalty=min(2, definition.cap),
            timeout_credit_cap=0,
            timeout_action="complete",
        )
        for puzzle, definition in PUZZLES.items()
    },
)
