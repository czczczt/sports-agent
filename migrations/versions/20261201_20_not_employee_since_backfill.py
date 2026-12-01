"""Backfill athlete.not_employee_since for not_employee rows left without a grace clock."""

from alembic import op

revision = "20261201_20"
down_revision = "20261201_19"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "UPDATE athlete SET not_employee_since = now() "
        "WHERE employee_status = 'not_employee' AND not_employee_since IS NULL"
    )


def downgrade():
    pass
