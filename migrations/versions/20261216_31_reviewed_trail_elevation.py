"""Keep reviewed trail elevation when the timing provider updates a protocol."""

from alembic import op

revision = "20261216_31"
down_revision = "20261202_30"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE race ADD COLUMN elevation_reviewed boolean NOT NULL DEFAULT false;
        UPDATE race r SET elevation_reviewed=true
        WHERE sport='trail' AND elevation_gain_m IS NOT NULL AND EXISTS (
            SELECT 1 FROM audit_log a WHERE a.entity='race' AND a.entity_id=r.id
              AND a.action='update_race'
              AND a.diff->'updates'->'elevation_gain_m'=to_jsonb(r.elevation_gain_m)
        );
    """)


def downgrade():
    op.execute("ALTER TABLE race DROP COLUMN elevation_reviewed")
