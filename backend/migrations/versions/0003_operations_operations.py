"""operations"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003_operations"
down_revision = "0002_game_engine"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "organiser_requests",
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.id"],
        ),
        sa.PrimaryKeyConstraint("event_id", "actor_id", "request_id"),
    )
    op.create_table(
        "deep_dive_reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("step_id", sa.String(length=100), nullable=False),
        sa.Column("component_id", sa.String(length=80), nullable=False),
        sa.Column("answer", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("question", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("tiers", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewer_id", sa.Uuid(), nullable=True),
        sa.Column("selected_tier", sa.String(length=48), nullable=True),
        sa.Column("points_delta", sa.Integer(), nullable=False),
        sa.Column("depth_delta", sa.Integer(), nullable=False),
        sa.Column("current_run", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["event_id", "team_id"],
            ["teams.event_id", "teams.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "deep_dive_review_queue",
        "deep_dive_reviews",
        ["event_id", "status"],
        unique=False,
    )
    op.add_column(
        "events",
        sa.Column(
            "organiser_revision",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.add_column(
        "events", sa.Column("board_visibility", sa.String(length=12), nullable=True)
    )
    op.add_column(
        "events", sa.Column("finalized_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "teams", sa.Column("paused_remaining_ms", sa.Integer(), nullable=True)
    )
    op.add_column("teams", sa.Column("paused_step_ms", sa.Integer(), nullable=True))
    op.add_column(
        "bearer_sessions",
        sa.Column(
            "board_only", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
    )
    op.create_check_constraint(
        "board_session_team", "bearer_sessions", "not board_only or team_id is not null"
    )
    op.drop_index("one_live_team_session", table_name="bearer_sessions")
    for name, scope in (
        ("one_live_team_session", "NOT board_only"),
        ("one_live_board_session", "board_only"),
    ):
        op.create_index(
            name,
            "bearer_sessions",
            ["team_id"],
            unique=True,
            postgresql_where=sa.text(
                f"revoked_at IS NULL AND team_id IS NOT NULL AND {scope}"
            ),
        )


def downgrade():
    op.drop_index("one_live_team_session", table_name="bearer_sessions")
    op.drop_index("one_live_board_session", table_name="bearer_sessions")
    # Invalidate scoped bearers before the column carrying their permission is dropped.
    op.execute(
        "UPDATE bearer_sessions SET revoked_at = now() WHERE board_only AND revoked_at IS NULL"
    )
    op.drop_constraint("board_session_team", "bearer_sessions", type_="check")
    op.drop_column("bearer_sessions", "board_only")
    op.create_index(
        "one_live_team_session",
        "bearer_sessions",
        ["team_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL AND team_id IS NOT NULL"),
    )
    op.drop_column("teams", "paused_step_ms")
    op.drop_column("teams", "paused_remaining_ms")
    op.drop_column("events", "finalized_at")
    op.drop_column("events", "board_visibility")
    op.drop_column("events", "organiser_revision")
    op.drop_index("deep_dive_review_queue", table_name="deep_dive_reviews")
    op.drop_table("deep_dive_reviews")
    op.drop_table("organiser_requests")
