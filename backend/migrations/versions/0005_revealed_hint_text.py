"""Persist hint text as revealed at purchase time."""

import sqlalchemy as sa
from alembic import op

revision = "0005_revealed_hint_text"
down_revision = "0004_individual_participation"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("hint_uses", sa.Column("revealed_text", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("hint_uses", "revealed_text")
