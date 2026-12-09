"""track purchased gaming seconds

Revision ID: 9b2f15c4d631
Revises: 7a91c83bd0e2
"""
from alembic import op
import sqlalchemy as sa

revision = "9b2f15c4d631"
down_revision = "7a91c83bd0e2"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "sessions",
        sa.Column("purchased_seconds", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_check_constraint(
        "ck_sessions_purchased_seconds_nonnegative", "sessions", "purchased_seconds >= 0"
    )


def downgrade():
    op.drop_constraint(
        "ck_sessions_purchased_seconds_nonnegative", "sessions", type_="check"
    )
    op.drop_column("sessions", "purchased_seconds")
