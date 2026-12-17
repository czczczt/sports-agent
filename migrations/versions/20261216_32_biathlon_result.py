"""Retain shooting and ski times separately from the official finish time."""
from alembic import op

revision = "20261216_32"
down_revision = "20261216_31"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE result ADD COLUMN shooting integer[],
            ADD COLUMN misses_total integer,
            ADD COLUMN ski_time_s double precision
    """)


def downgrade():
    op.execute("ALTER TABLE result DROP COLUMN shooting, DROP COLUMN misses_total, DROP COLUMN ski_time_s")
