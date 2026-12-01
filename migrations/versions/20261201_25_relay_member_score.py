from alembic import op

revision = "20261201_25"
down_revision = "20261201_24"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE relay_member_score (
            member_id integer NOT NULL REFERENCES relay_member(id) ON DELETE CASCADE,
            formula_version text NOT NULL,
            points double precision,
            reason text,
            breakdown_json text NOT NULL,
            PRIMARY KEY (member_id, formula_version),
            CHECK ((points IS NOT NULL AND reason IS NULL) OR (points IS NULL AND reason IS NOT NULL))
        )
    """)


def downgrade():
    op.execute("DROP TABLE relay_member_score")
