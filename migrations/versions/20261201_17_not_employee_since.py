"""Deferred anonymization: athlete.not_employee_since starts the grace period of a not_employee verdict."""

from alembic import op

revision = "20261201_17"
down_revision = "20261126_16"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE athlete ADD COLUMN not_employee_since timestamptz")
    op.execute("UPDATE athlete SET not_employee_since = now() WHERE employee_status = 'not_employee'")
    op.execute(
        "CREATE INDEX idx_athlete_not_employee_since ON athlete(not_employee_since) "
        "WHERE employee_status = 'not_employee'"
    )


def downgrade():
    op.execute("DROP INDEX idx_athlete_not_employee_since")
    op.execute("ALTER TABLE athlete DROP COLUMN not_employee_since")
