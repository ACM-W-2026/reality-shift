from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, JsonValue, StringConstraints

from app.schemas.game import (
    BoardVisibility,
    DecisionChoice,
    Input,
    Mutation,
    Points,
    PuzzleId,
    PuzzleStatus,
    Revision,
    RoundId,
    SetId,
    Timer,
)
from app.schemas.policy import EventPolicy

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
TeamPhase = Literal["registered", "active", "completed"]
ReviewStatus = Literal["pending", "approved", "rejected", "voided"]


class TeamDefinition(Input):
    display_name: Name
    set_id: SetId | None = None


class CreateTeams(Input):
    teams: Annotated[list[TeamDefinition], Field(min_length=1, max_length=100)]


class SetParameters(Input):
    set_id: SetId


class UnlockParameters(Input):
    round_id: RoundId
    choice: DecisionChoice


class ExtendParameters(Input):
    extension_seconds: Annotated[int, Field(strict=True, gt=0, le=86400)]


class VisibilityParameters(Input):
    visibility: BoardVisibility


class ReviewParameters(Input):
    review_id: UUID
    tier: Annotated[str, Field(min_length=1, max_length=48)] | None = None


class Command(Mutation):
    reason: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
    ]
    confirmed: Literal[True]


class CreateCommand(Command):
    action: Literal["create_teams"]
    parameters: CreateTeams


class EventCommand(Command):
    action: Literal["freeze", "unfreeze", "finalize", "open_event"]
    parameters: Input


class VisibilityCommand(Command):
    action: Literal["set_visibility"]
    parameters: VisibilityParameters


class TeamCommand(Command):
    team_id: UUID
    expected_team_revision: Revision


class TeamControl(TeamCommand):
    action: Literal[
        "reset_team",
        "pause_timer",
        "resume_timer",
        "revoke_session",
        "recover_puzzle",
        "rotate_access_code",
    ]
    parameters: Input


class ReassignCommand(TeamCommand):
    action: Literal["reassign_set"]
    parameters: SetParameters


class ExtendCommand(TeamCommand):
    action: Literal["extend_timer"]
    parameters: ExtendParameters


class UnlockCommand(TeamCommand):
    action: Literal["unlock_round"]
    parameters: UnlockParameters


class ReviewCommand(TeamCommand):
    action: Literal["approve_review", "reject_review"]
    parameters: ReviewParameters


OrganiserCommand = Annotated[
    CreateCommand
    | EventCommand
    | VisibilityCommand
    | TeamControl
    | ReassignCommand
    | ExtendCommand
    | UnlockCommand
    | ReviewCommand,
    Field(discriminator="action"),
]


class Credential(BaseModel):
    team_id: UUID
    display_name: str
    set_id: SetId
    code: str


class OrganiserResult(BaseModel):
    revision: Revision
    audit_id: UUID
    credentials: list[Credential] | None = None
    delivery_already_consumed: bool = False


class TeamMonitor(BaseModel):
    team_id: UUID
    revision: Revision
    display_name: str
    set_id: SetId
    phase: TeamPhase
    round_id: RoundId | None
    puzzle_id: PuzzleId | None
    puzzle_status: PuzzleStatus | None
    score: Points
    attempts: int
    hints: int
    assistance: int
    timer: Timer | None
    last_activity: AwareDatetime | None
    assignment_locked: bool
    session_active: bool
    stream_connected: bool = False
    recent_failed_attempts: int


class Activity(BaseModel):
    kind: str
    team_id: UUID | None
    at: AwareDatetime


class OrganiserState(BaseModel):
    revision: Revision
    server_time: AwareDatetime
    opened_at: AwareDatetime | None
    submissions_frozen: bool
    finalized_at: AwareDatetime | None
    visibility: BoardVisibility
    policy: EventPolicy
    teams: list[TeamMonitor]
    registered: int
    ready: int
    signed_in: int
    active: int
    completed: int
    pending_reviews: int
    activity: list[Activity]
    errors: list[Activity]


class Tier(BaseModel):
    points: Annotated[int, Field(strict=True, ge=1, le=18)]
    depth: Annotated[int, Field(strict=True, ge=0, le=100)]


class ReviewView(BaseModel):
    id: UUID
    team_id: UUID
    display_name: str
    step_id: str
    question: dict[str, JsonValue]
    answer: dict[str, JsonValue]
    tiers: dict[str, Tier]
    status: ReviewStatus
    submitted_at: AwareDatetime
    reviewed_at: AwareDatetime | None
    reviewer_id: UUID | None
    selected_tier: str | None
    points_delta: int
    depth_delta: int
    current_run: bool
