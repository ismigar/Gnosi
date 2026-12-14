"""Scoped local command receipts. Values never contain page bodies or user prompts."""
from alembic import op

revision = "turns_0002"
down_revision = "turns_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE agent_steps (
        owner TEXT NOT NULL, slot TEXT NOT NULL, payload TEXT NOT NULL,
        expires REAL NOT NULL, PRIMARY KEY (owner, slot))""")
    op.execute("CREATE INDEX agent_steps_expiry ON agent_steps(expires)")


def downgrade() -> None:
    raise RuntimeError("Restore the verified backup to roll back Gnosi data.")
