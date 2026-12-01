from alembic import op

revision = "20261201_22"
down_revision = "20261201_21"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE manual_import_draft (
            token uuid PRIMARY KEY,
            race_id integer NOT NULL REFERENCES race(id) ON DELETE CASCADE,
            user_id integer,
            status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','confirmed')),
            payload jsonb,
            result jsonb,
            created_at timestamptz NOT NULL DEFAULT now(),
            expires_at timestamptz NOT NULL
        );
        CREATE INDEX manual_import_draft_expires_idx ON manual_import_draft (expires_at);
    """)


def downgrade():
    op.execute("DROP TABLE manual_import_draft")
