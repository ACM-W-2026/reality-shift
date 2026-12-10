from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class PolicyVersion(Base):
    __tablename__ = "policy_versions"

    event_id: Mapped[UUID] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    definition: Mapped[dict] = mapped_column(JSONB)


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["id", "policy_version"],
            ["policy_versions.event_id", "policy_versions.version"],
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    policy_version: Mapped[int]
    pack_fingerprint: Mapped[str] = mapped_column(String(64))
    synthetic: Mapped[bool]
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submissions_frozen: Mapped[bool] = mapped_column(default=False)
    organiser_revision: Mapped[int] = mapped_column(server_default=text("0"))
    board_visibility: Mapped[str | None] = mapped_column(String(12))
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Team(Base):
    __tablename__ = "teams"
    __table_args__ = (
        CheckConstraint("set_id in ('A', 'B', 'C')", name="team_set"),
        CheckConstraint("round_number between 1 and 4", name="team_round"),
        UniqueConstraint("event_id", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    event_id: Mapped[UUID] = mapped_column(ForeignKey("events.id"), index=True)
    display_name: Mapped[str] = mapped_column(String(100))
    set_id: Mapped[str] = mapped_column(String(1))
    assignment_locked: Mapped[bool] = mapped_column(server_default=text("false"))
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    generation: Mapped[int] = mapped_column(default=0)
    revision: Mapped[int] = mapped_column(default=0)
    round_number: Mapped[int] = mapped_column(default=1)
    round_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paused_remaining_ms: Mapped[int | None]
    paused_step_ms: Mapped[int | None]


class Organiser(Base):
    __tablename__ = "organisers"
    __table_args__ = (
        UniqueConstraint("event_id", "username"),
        UniqueConstraint("event_id", "id"),
        CheckConstraint("role in ('organiser', 'projector')", name="organiser_role"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    event_id: Mapped[UUID] = mapped_column(ForeignKey("events.id"))
    username: Mapped[str] = mapped_column(String(128))
    password_hash: Mapped[str] = mapped_column(String(128))
    generation: Mapped[int] = mapped_column(default=0)
    role: Mapped[str] = mapped_column(String(16), default="organiser")


class BearerSession(Base):
    __tablename__ = "bearer_sessions"
    __table_args__ = (
        ForeignKeyConstraint(["event_id", "team_id"], ["teams.event_id", "teams.id"]),
        ForeignKeyConstraint(
            ["event_id", "organiser_id"], ["organisers.event_id", "organisers.id"]
        ),
        CheckConstraint(
            "(team_id is null) <> (organiser_id is null)", name="session_one_actor"
        ),
        CheckConstraint(
            "not board_only or team_id is not null", name="board_session_team"
        ),
        Index(
            "one_live_board_session",
            "team_id",
            unique=True,
            postgresql_where=text(
                "revoked_at IS NULL AND team_id IS NOT NULL AND board_only"
            ),
        ),
        Index(
            "one_live_team_session",
            "team_id",
            unique=True,
            postgresql_where=text(
                "revoked_at IS NULL AND team_id IS NOT NULL AND NOT board_only"
            ),
        ),
        Index(
            "one_live_organiser_session",
            "organiser_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL AND organiser_id IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    event_id: Mapped[UUID] = mapped_column(ForeignKey("events.id"))
    team_id: Mapped[UUID | None]
    organiser_id: Mapped[UUID | None]
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    board_only: Mapped[bool] = mapped_column(server_default=text("false"))
    generation: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Progress(Base):
    __tablename__ = "puzzle_progress"
    __table_args__ = (
        CheckConstraint(
            "status in ('locked','available','active','exhausted','solved','assisted','timed_out')",
            name="puzzle_status",
        ),
        CheckConstraint("points between 0 and 18", name="puzzle_points"),
        CheckConstraint("attempts >= 0", name="puzzle_attempt_count"),
    )

    team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id"), primary_key=True)
    puzzle_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    status: Mapped[str] = mapped_column(String(12))
    attempts: Mapped[int] = mapped_column(default=0)
    points: Mapped[int] = mapped_column(default=0)
    step_id: Mapped[str | None] = mapped_column(String(100))
    step_state: Mapped[dict] = mapped_column(JSONB, default=dict)
    step_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Attempt(Base):
    __tablename__ = "attempts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["team_id", "puzzle_id"],
            ["puzzle_progress.team_id", "puzzle_progress.puzzle_id"],
        ),
        UniqueConstraint("team_id", "request_id"),
    )

    team_id: Mapped[UUID] = mapped_column(primary_key=True)
    puzzle_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[UUID]
    step_id: Mapped[str] = mapped_column(String(100))
    answer: Mapped[dict] = mapped_column(JSONB)
    verdict: Mapped[str] = mapped_column(String(10))
    points_delta: Mapped[int]
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ComponentAward(Base):
    __tablename__ = "component_awards"
    __table_args__ = (
        ForeignKeyConstraint(
            ["team_id", "puzzle_id"],
            ["puzzle_progress.team_id", "puzzle_progress.puzzle_id"],
        ),
        CheckConstraint("points between 1 and 18", name="component_points"),
    )

    team_id: Mapped[UUID] = mapped_column(primary_key=True)
    puzzle_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    component_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    points: Mapped[int]


class HintUse(Base):
    __tablename__ = "hint_uses"
    __table_args__ = (
        ForeignKeyConstraint(
            ["team_id", "puzzle_id"],
            ["puzzle_progress.team_id", "puzzle_progress.puzzle_id"],
        ),
        CheckConstraint("cost between 0 and 18", name="hint_cost"),
    )

    team_id: Mapped[UUID] = mapped_column(primary_key=True)
    puzzle_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)
    cost: Mapped[int]
    revealed_text: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Recovery(Base):
    __tablename__ = "recoveries"
    __table_args__ = (
        ForeignKeyConstraint(
            ["team_id", "puzzle_id"],
            ["puzzle_progress.team_id", "puzzle_progress.puzzle_id"],
        ),
        CheckConstraint("kind in ('assisted', 'timed_out')", name="recovery_kind"),
    )

    team_id: Mapped[UUID] = mapped_column(primary_key=True)
    puzzle_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    kind: Mapped[str] = mapped_column(String(12))
    points_delta: Mapped[int]
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EvidenceUnlock(Base):
    __tablename__ = "evidence_unlocks"

    team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id"), primary_key=True)
    evidence_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    recovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AssetUnlock(Base):
    __tablename__ = "asset_unlocks"

    team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id"), primary_key=True)
    asset_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    recovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AssetCapability(Base):
    __tablename__ = "asset_capabilities"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("bearer_sessions.id"), index=True
    )
    asset_id: Mapped[str] = mapped_column(String(80))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class NarrativeDecision(Base):
    __tablename__ = "narrative_decisions"
    __table_args__ = (
        CheckConstraint(
            "(round_number = 1 and choice in ('original', 'divergent')) or "
            "(round_number = 2 and choice in ('isolate', 'retain')) or "
            "(round_number = 3 and choice in ('source', 'content'))",
            name="decision_round_choice",
        ),
    )

    team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id"), primary_key=True)
    round_number: Mapped[int] = mapped_column(primary_key=True)
    choice: Mapped[str] = mapped_column(String(12))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"
    __table_args__ = (
        ForeignKeyConstraint(["event_id", "team_id"], ["teams.event_id", "teams.id"]),
    )

    event_id: Mapped[UUID] = mapped_column(primary_key=True)
    team_id: Mapped[UUID] = mapped_column(primary_key=True)
    request_id: Mapped[UUID] = mapped_column(primary_key=True)
    digest: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSONB)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        ForeignKeyConstraint(["event_id", "team_id"], ["teams.event_id", "teams.id"]),
        Index("audit_event_time", "event_id", "occurred_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    event_id: Mapped[UUID] = mapped_column(ForeignKey("events.id"))
    team_id: Mapped[UUID | None]
    actor_id: Mapped[UUID | None]
    revision: Mapped[int | None]
    kind: Mapped[str] = mapped_column(String(48))
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class OrganiserRequest(Base):
    __tablename__ = "organiser_requests"

    event_id: Mapped[UUID] = mapped_column(ForeignKey("events.id"), primary_key=True)
    actor_id: Mapped[UUID] = mapped_column(primary_key=True)
    request_id: Mapped[UUID] = mapped_column(primary_key=True)
    digest: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSONB)


class DeepDiveReview(Base):
    __tablename__ = "deep_dive_reviews"
    __table_args__ = (
        ForeignKeyConstraint(["event_id", "team_id"], ["teams.event_id", "teams.id"]),
        Index("deep_dive_review_queue", "event_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    event_id: Mapped[UUID]
    team_id: Mapped[UUID]
    step_id: Mapped[str] = mapped_column(String(100))
    component_id: Mapped[str] = mapped_column(String(80))
    answer: Mapped[dict] = mapped_column(JSONB)
    question: Mapped[dict] = mapped_column(JSONB)
    tiers: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(12), default="pending")
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewer_id: Mapped[UUID | None]
    selected_tier: Mapped[str | None] = mapped_column(String(48))
    points_delta: Mapped[int] = mapped_column(default=0)
    depth_delta: Mapped[int] = mapped_column(default=0)
    current_run: Mapped[bool] = mapped_column(default=True)
