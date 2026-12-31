"""Track pending contact edits and deleted provider identities."""

import sqlalchemy as sa
from alembic import op

revision = "mgmt_0009"
down_revision = "mgmt_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "contact_changes",
        sa.Column("contact_id", sa.String(), primary_key=True),
        sa.Column("workspace_id", sa.String(), nullable=False),
        sa.Column("account", sa.String(), nullable=False),
        sa.Column("resource", sa.String(), nullable=True),
        sa.Column("operation", sa.String(), nullable=False),
        sa.Column("original", sa.Text(), nullable=False),
    )


def downgrade() -> None:
    raise RuntimeError("Restore the verified backup to roll back Gnosi data.")
