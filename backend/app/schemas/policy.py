"""Private event configuration accepted by the core engine."""

from typing import Annotated, Literal

from pydantic import Field

from app.schemas.game import Input, PuzzleId, RoundId

PolicyPoints = Annotated[int, Field(strict=True, ge=0, le=100)]
PositiveInt = Annotated[int, Field(strict=True, gt=0, le=604800)]


class PuzzlePolicy(Input):
    attempt_limit: PositiveInt | None
    hint_costs: Annotated[list[PolicyPoints], Field(max_length=30)]
    assistance_penalty: PolicyPoints
    timeout_credit_cap: PolicyPoints
    timeout_action: Literal["complete", "offer_assistance"]


class DeepDiveScoring(Input):
    rounding: Literal["half_up", "half_even"] = "half_up"
    unlisted: Literal["reconcile", "exclude_from_score"] = "reconcile"


class EventPolicy(Input):
    deep_dive_scoring: DeepDiveScoring = Field(default_factory=DeepDiveScoring)
    version: PositiveInt
    leaderboard_visibility: Literal["hidden", "visible", "final_only"]
    round_duration_seconds: dict[RoundId, PositiveInt | None]
    puzzles: dict[PuzzleId, PuzzlePolicy]


def validate_policy(policy: EventPolicy, pack):
    from app.engine.catalog import PUZZLES, ROUNDS

    if (
        policy.round_duration_seconds.keys() != ROUNDS.keys()
        or policy.puzzles.keys() != PUZZLES.keys()
    ):
        raise ValueError("Every round and puzzle requires an explicit policy")
    for puzzle_id, rule in policy.puzzles.items():
        cap = PUZZLES[puzzle_id].cap
        if (
            any(cost > cap for cost in rule.hint_costs)
            or max(rule.assistance_penalty, rule.timeout_credit_cap) > cap
        ):
            raise ValueError(f"{puzzle_id} policy exceeds its v3 cap")
        if any(
            len(content.manifest.puzzles[puzzle_id].hints) < len(rule.hint_costs)
            for content in pack.sets.values()
        ):
            raise ValueError(f"{puzzle_id} policy references missing hints")
    return policy
