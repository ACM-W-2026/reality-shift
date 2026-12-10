"""Individual participation, event opening and three sets."""

import sqlalchemy as sa
from alembic import op

revision = "0004_individual_participation"
down_revision = "0003_operations"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("team_set", "teams", type_="check")
    op.create_check_constraint("team_set", "teams", "set_id in ('A', 'B', 'C')")
    op.add_column("events", sa.Column("opened_at", sa.DateTime(timezone=True)))
    op.execute("UPDATE events SET opened_at = started_at")
    op.add_column(
        "teams",
        sa.Column(
            "assignment_locked", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
    )
    op.execute("""
        UPDATE teams SET assignment_locked = true
        WHERE started_at IS NOT NULL OR EXISTS (
            SELECT 1 FROM audit_events WHERE audit_events.team_id = teams.id
            AND kind IN ('puzzle_started', 'ops_recover_puzzle', 'ops_unlock_round')
        )
    """)


def downgrade():
    op.drop_constraint("team_set", "teams", type_="check")
    op.create_check_constraint("team_set", "teams", "set_id in ('A', 'B')")
    op.drop_column("teams", "assignment_locked")
    op.drop_column("events", "opened_at")
