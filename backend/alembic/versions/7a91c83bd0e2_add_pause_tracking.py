"""persist session pause tracking

Revision ID: 7a91c83bd0e2
Revises: 6ccd28eb2e9f
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "7a91c83bd0e2"
down_revision: Union[str, Sequence[str], None] = "6ccd28eb2e9f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("session_segments", sa.Column("paused_at", sa.DateTime(), nullable=True))
    op.add_column(
        "session_segments",
        sa.Column("total_paused_seconds", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_check_constraint(
        "ck_session_segments_total_paused_nonnegative",
        "session_segments",
        "total_paused_seconds >= 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_session_segments_total_paused_nonnegative",
        "session_segments",
        type_="check",
    )
    op.drop_column("session_segments", "total_paused_seconds")
    op.drop_column("session_segments", "paused_at")
