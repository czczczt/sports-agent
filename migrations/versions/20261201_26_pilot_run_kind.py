from alembic import op

revision = "20261201_26"
down_revision = "20261201_25"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE pilot_run ADD COLUMN kind text NOT NULL DEFAULT 'collect'
            CONSTRAINT pilot_run_kind_check CHECK (kind IN ('collect', 'nightly'));
        ALTER TABLE pilot_run ALTER COLUMN source_id DROP NOT NULL;
        ALTER TABLE pilot_run ADD CONSTRAINT pilot_run_collect_source_check
            CHECK (kind <> 'collect' OR source_id IS NOT NULL);
        UPDATE pilot_run SET kind = 'nightly', source_id = NULL WHERE event_code LIKE 'nightly:%';
        CREATE UNIQUE INDEX pilot_run_nightly_day ON pilot_run(event_code) WHERE kind = 'nightly';
    """)


def downgrade():
    op.execute("""
        DROP INDEX pilot_run_nightly_day;
        DELETE FROM rating_publication WHERE version_id IN (
            SELECT v.id FROM rating_version v JOIN pilot_run r ON r.id = v.run_id WHERE r.kind = 'nightly');
        DELETE FROM rating_version_row WHERE version_id IN (
            SELECT v.id FROM rating_version v JOIN pilot_run r ON r.id = v.run_id WHERE r.kind = 'nightly');
        UPDATE pilot_run SET rating_version_id = NULL WHERE kind = 'nightly';
        DELETE FROM rating_version WHERE run_id IN (SELECT id FROM pilot_run WHERE kind = 'nightly');
        DELETE FROM pilot_run WHERE kind = 'nightly';
        ALTER TABLE pilot_run DROP CONSTRAINT pilot_run_collect_source_check;
        ALTER TABLE pilot_run ALTER COLUMN source_id SET NOT NULL;
        ALTER TABLE pilot_run DROP COLUMN kind;
    """)
