from alembic import op

revision = "20261201_29"
down_revision = "20261201_28"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE athlete ADD COLUMN review_reason text
            CONSTRAINT athlete_review_reason_check CHECK (review_reason IN ('club_pattern_excluded'));
        CREATE INDEX athlete_review_reason_idx ON athlete(review_reason) WHERE review_reason IS NOT NULL;
    """)


def downgrade():
    op.execute("""
        DROP INDEX athlete_review_reason_idx;
        ALTER TABLE athlete DROP COLUMN review_reason;
    """)
