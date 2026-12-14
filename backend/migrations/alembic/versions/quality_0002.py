"""Store a bounded set of technical signals alongside each quality event."""
from alembic import op

revision = "quality_0002"
down_revision = "quality_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE agent_quality_events ADD COLUMN diagnostics_json TEXT NOT NULL DEFAULT '{}'")


def downgrade() -> None:
    raise RuntimeError("Restore the verified backup to roll back Gnosi data.")
