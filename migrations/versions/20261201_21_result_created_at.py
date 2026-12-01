from alembic import op

revision = "20261201_21"
down_revision = "20261201_20"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE result ADD COLUMN created_at timestamptz NOT NULL DEFAULT now()")


def downgrade():
    op.execute("ALTER TABLE result DROP COLUMN created_at")
