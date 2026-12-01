from alembic import op

revision = "20261201_27"
down_revision = "20261201_26"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE EXTENSION IF NOT EXISTS pg_trgm;
        CREATE INDEX athlete_name_key_trgm ON athlete USING gin (name_key gin_trgm_ops);
        CREATE INDEX result_full_name_trgm ON result USING gin (lower(full_name_raw) gin_trgm_ops);
        CREATE INDEX relay_member_full_name_trgm ON relay_member USING gin (lower(full_name_raw) gin_trgm_ops);
        CREATE TABLE athlete_alias (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            athlete_id bigint NOT NULL REFERENCES athlete(id) ON DELETE CASCADE,
            name_key text NOT NULL,
            full_name text NOT NULL,
            created_by integer REFERENCES app_user(id) ON DELETE SET NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (athlete_id, name_key)
        );
        CREATE INDEX athlete_alias_name_key_trgm ON athlete_alias USING gin (name_key gin_trgm_ops);
        ALTER TABLE result_athlete
            ADD COLUMN status text NOT NULL DEFAULT 'auto' CONSTRAINT result_athlete_status_check
                CHECK (status IN ('auto', 'confirmed')),
            ADD COLUMN score real,
            ADD COLUMN decided_by integer REFERENCES app_user(id) ON DELETE SET NULL,
            ADD COLUMN decided_at timestamptz;
        CREATE TABLE link_proposal (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            result_id bigint NOT NULL UNIQUE REFERENCES result(id) ON DELETE CASCADE,
            status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'rejected', 'resolved')),
            sport text NOT NULL DEFAULT 'run',
            candidates jsonb NOT NULL DEFAULT '[]'::jsonb,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            decided_by integer REFERENCES app_user(id) ON DELETE SET NULL,
            decided_at timestamptz,
            decision text
        );
        CREATE INDEX link_proposal_pending_idx ON link_proposal (sport, id) WHERE status = 'pending';
    """)


def downgrade():
    op.execute("""
        DROP TABLE link_proposal;
        ALTER TABLE result_athlete
            DROP COLUMN decided_at, DROP COLUMN decided_by, DROP COLUMN score, DROP COLUMN status;
        DROP TABLE athlete_alias;
        DROP INDEX athlete_name_key_trgm;
        DROP INDEX result_full_name_trgm;
        DROP INDEX relay_member_full_name_trgm;
    """)
