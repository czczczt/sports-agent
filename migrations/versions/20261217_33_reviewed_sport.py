"""Keep confirmed race sports through source refreshes."""
from alembic import op

revision = "20261217_33"
down_revision = "20261216_32"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE race ADD COLUMN sport_reviewed boolean NOT NULL DEFAULT false;
        UPDATE race r SET sport_reviewed=true, sport_type=r.sport
        WHERE r.sport IS NOT NULL AND EXISTS (
            SELECT 1 FROM audit_log a WHERE a.entity='race' AND a.entity_id=r.id
            AND a.action='update_race' AND a.diff->'updates'->>'sport'=r.sport
        )
    """)


def downgrade():
    op.execute("ALTER TABLE race DROP COLUMN sport_reviewed")
