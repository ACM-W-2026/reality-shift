"""Private event configuration accepted by the future core engine."""

from typing import Annotated, Literal

from pydantic import Field

from app.schemas.game import Input, Points, PuzzleId, RoundId

PositiveInt = Annotated[int, Field(gt=0)]


class PuzzlePolicy(Input):
    attempt_limit: PositiveInt | None
    hint_costs: list[Points]
    assistance_penalty: Points
    timeout_credit_cap: Points
    timeout_action: Literal["complete", "offer_assistance"]


class EventPolicy(Input):
    version: PositiveInt
    leaderboard_visibility: Literal["hidden", "visible", "final_only"]
    round_duration_seconds: dict[RoundId, PositiveInt | None]
    puzzles: dict[PuzzleId, PuzzlePolicy]
