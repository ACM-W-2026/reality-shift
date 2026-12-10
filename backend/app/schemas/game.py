"""Phase 2 wire models. Public projections must be constructed explicitly."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue

RoundId = Literal["r1", "r2", "r3", "r4"]
PuzzleId = Literal[
    "wordle",
    "topological-sort",
    "connections",
    "metadata-trail",
    "deep-dive",
    "image-forensics",
    "access-network",
    "dijkstra",
    "evidence-seal",
]
PuzzleStatus = Literal[
    "locked", "available", "active", "exhausted", "solved", "assisted", "timed_out"
]
Points = Annotated[int, Field(ge=0, le=100)]
Revision = Annotated[int, Field(strict=True, ge=0)]
DecisionChoice = Literal[
    "original", "divergent", "isolate", "retain", "source", "content"
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TeamLogin(Input):
    code: Annotated[str, Field(min_length=10, max_length=128)]
    board_only: bool = False


class OrganiserLogin(Input):
    username: Annotated[str, Field(min_length=1, max_length=128)]
    password: Annotated[str, Field(min_length=1, max_length=256)]


class Session(BaseModel):
    access_token: str
    token_type: Literal["Bearer"]
    role: Literal["team", "board_team", "organiser", "projector"]
    expires_at: AwareDatetime


class Mutation(Input):
    request_id: UUID
    expected_revision: Revision


class Timer(BaseModel):
    status: Literal["idle", "running", "paused", "expired"]
    deadline_at: AwareDatetime | None
    paused_remaining_ms: Annotated[int, Field(ge=0)] | None


class PuzzleProgress(BaseModel):
    puzzle_id: PuzzleId
    status: PuzzleStatus
    attempts_used: Annotated[int, Field(ge=0)]
    attempts_remaining: Annotated[int, Field(ge=0)] | None
    hint_available: bool
    assistance_available: bool
    points: Points
    max_points: Points


class QuestionView(BaseModel):
    puzzle_id: PuzzleId
    step_id: str
    view_version: Literal[1]
    instructions: str
    payload: dict[str, JsonValue]
    timer: Timer | None
    revealed_hints: list[str] = Field(default_factory=list)


class Evidence(BaseModel):
    evidence_id: str
    title: str
    summary: str
    recovered_at: AwareDatetime
    asset_ids: list[str]


class Decision(BaseModel):
    round_id: Literal["r1", "r2", "r3"]
    choice: DecisionChoice
    recorded_at: AwareDatetime


class DecisionMenu(BaseModel):
    round_id: Literal["r1", "r2", "r3"]
    choices: list[DecisionChoice]


class Score(BaseModel):
    marvel: Points
    computer_science: Points
    total: Points


class FinalReport(BaseModel):
    accusation_outcome: Literal["confirmed", "incorrect", "unrecorded"]
    deep_dive_depth: Annotated[int, Field(strict=True, ge=0)] | None
    assigned_set: Literal["A", "B", "C"] | None = None
    round_points: dict[RoundId, Points] = Field(default_factory=dict)
    selected_source: str | None = None
    route: list[str] | None = None
    route_cost: int | None = None
    selected_card_ids: list[str] = Field(default_factory=list)
    accusation: str | None = None
    codeword_correct: bool | None = None


SetId = Literal["A", "B", "C"]


class TeamState(BaseModel):
    # Previously committed idempotent replies predate the opening gate.
    can_start: bool = True
    team_id: UUID
    display_name: str
    revision: Revision
    server_time: AwareDatetime
    phase: Literal["lobby", "investigating", "completed"]
    round_id: RoundId | None
    round_timer: Timer | None
    question: QuestionView | None
    pending_decision: DecisionMenu | None
    progress: list[PuzzleProgress]
    evidence: list[Evidence]
    decisions: list[Decision]
    score: Score
    final_report: FinalReport | None = None


class Submission(Mutation):
    step_id: Annotated[str, Field(min_length=1, max_length=100)]
    answer: dict[str, JsonValue]


class SubmissionResult(BaseModel):
    verdict: Literal["pass", "fail", "partial"]
    feedback: dict[str, JsonValue]
    points_delta: int
    unlocked_evidence_ids: list[str]
    state: TeamState


class AssistanceResult(BaseModel):
    text: str
    points_delta: int
    state: TeamState


class DecisionRequest(Mutation):
    round_id: Literal["r1", "r2", "r3"]
    choice: DecisionChoice


class AssetGrant(BaseModel):
    url: str
    expires_at: AwareDatetime


BoardVisibility = Literal["hidden", "visible", "final_only"]


class LeaderboardEntry(BaseModel):
    rank: Annotated[int, Field(ge=1)]
    team_handle: str
    total: Points
    depth: int
    elapsed_ms: int
    hints_used: int
    completed: bool


class Leaderboard(BaseModel):
    revision: Revision
    server_time: AwareDatetime
    visibility: BoardVisibility
    accessible: bool
    finalized: bool
    entries: list[LeaderboardEntry]


class StreamEvent(BaseModel):
    version: Literal[1]
    event_id: UUID
    stream: Literal["team", "board", "admin"]
    kind: Literal[
        "sync",
        "state_changed",
        "leaderboard_changed",
        "organiser_changed",
        "announcement",
        "session_revoked",
    ]
    server_time: AwareDatetime
    revision: Revision | None
    deadline_at: AwareDatetime | None = None
