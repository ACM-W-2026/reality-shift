from dataclasses import dataclass, field
from typing import Literal, Protocol

from pydantic import BaseModel, JsonValue

from app.schemas.game import DecisionChoice, PuzzleId
from app.schemas.operations import Tier

JSONObject = dict[str, JsonValue]


@dataclass(frozen=True)
class Context:
    puzzle_id: PuzzleId
    set_id: str
    public: JSONObject
    private: JSONObject
    history: tuple[DecisionChoice, ...]
    step_state: JSONObject
    evidence_ids: frozenset[str]
    prior_states: dict[PuzzleId, JSONObject]
    review_depth: int = 0
    verified_links: JSONObject = field(default_factory=dict)


@dataclass(frozen=True)
class Step:
    id: str
    state: JSONObject = field(default_factory=dict)
    duration_seconds: int | None = None
    keep_deadline: bool = False


@dataclass(frozen=True)
class Projection:
    instructions: str
    payload: JSONObject


@dataclass(frozen=True)
class ReviewReferral:
    """Server-defined alternative credit for one unlisted Deep Dive response."""

    component_id: str
    tiers: dict[str, Tier]


@dataclass(frozen=True)
class Evaluation:
    verdict: Literal["pass", "fail", "partial"]
    feedback: JSONObject = field(default_factory=dict)
    components: dict[str, int] = field(default_factory=dict)
    solved: bool = False
    next_step: Step | None = None
    evidence_ids: tuple[str, ...] = ()
    state: JSONObject | None = None
    review: ReviewReferral | None = None


class Evaluator(Protocol):
    def validate_content(self, public: JSONObject, private: JSONObject) -> None: ...

    def start(self, context: Context) -> Step: ...

    def project(self, context: Context, step_id: str) -> Projection: ...

    def answer_model(self, step_id: str) -> type[BaseModel]: ...

    def evaluate(
        self, context: Context, step_id: str, answer: BaseModel
    ) -> Evaluation: ...
