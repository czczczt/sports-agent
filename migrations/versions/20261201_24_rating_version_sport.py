from alembic import op

revision = "20261201_24"
down_revision = "20261201_23"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE rating_version ADD COLUMN sport text NOT NULL DEFAULT 'run';
        UPDATE rating_version SET sport = CASE formula_version
            WHEN 'ski-v1' THEN 'ski' WHEN 'trail-v1' THEN 'trail' WHEN 'triathlon-v1' THEN 'triathlon' ELSE 'run' END;
        ALTER TABLE rating_version DROP CONSTRAINT rating_version_run_id_key;
        ALTER TABLE rating_version ADD CONSTRAINT rating_version_run_sport_key UNIQUE (run_id, sport);
        ALTER TABLE rating_publication DROP CONSTRAINT rating_publication_pkey;
        ALTER TABLE rating_publication DROP COLUMN singleton;
        ALTER TABLE rating_publication ADD COLUMN sport text NOT NULL DEFAULT 'run';
        UPDATE rating_publication p SET sport = v.sport FROM rating_version v WHERE v.id = p.version_id;
        ALTER TABLE rating_publication ADD PRIMARY KEY (sport);
    """)


def downgrade():
    op.execute("""
        DELETE FROM rating_publication WHERE sport <> 'run';
        DELETE FROM rating_version_row WHERE version_id IN (SELECT id FROM rating_version WHERE sport <> 'run');
        UPDATE pilot_run SET rating_version_id = NULL
            WHERE rating_version_id IN (SELECT id FROM rating_version WHERE sport <> 'run');
        DELETE FROM rating_version WHERE sport <> 'run';
        ALTER TABLE rating_publication DROP CONSTRAINT rating_publication_pkey;
        ALTER TABLE rating_publication DROP COLUMN sport;
        ALTER TABLE rating_publication ADD COLUMN singleton boolean NOT NULL DEFAULT true CHECK (singleton);
        ALTER TABLE rating_publication ADD PRIMARY KEY (singleton);
        ALTER TABLE rating_version DROP CONSTRAINT rating_version_run_sport_key;
        ALTER TABLE rating_version ADD CONSTRAINT rating_version_run_id_key UNIQUE (run_id);
        ALTER TABLE rating_version DROP COLUMN sport;
    """)
