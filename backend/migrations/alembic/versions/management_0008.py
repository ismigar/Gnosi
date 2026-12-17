"""Add cross-platform notification routing and deduplication columns.

Revision ID: mgmt_0008
Revises: mgmt_0007
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "mgmt_0008"
down_revision = "mgmt_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "notifications",
        sa.Column("category", sa.String(), nullable=False, server_default="system"),
    )
    op.add_column(
        "notifications",
        sa.Column("deliver_os", sa.Boolean(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "notifications",
        sa.Column("only_when_unfocused", sa.Boolean(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "notifications",
        sa.Column("action_target", sa.Text(), nullable=True),
    )
    op.add_column(
        "notifications",
        sa.Column("dedup_key", sa.String(), nullable=True),
    )
    op.create_index("ix_notifications_category", "notifications", ["category"])


def downgrade() -> None:
    raise RuntimeError("Restore the verified backup to roll back Gnosi data.")
