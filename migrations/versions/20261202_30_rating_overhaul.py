"""Rating overhaul: former employee status, soft exclusion, age and place columns in web_result."""

from alembic import op

revision = "20261202_30"
down_revision = "20261201_29"
branch_labels = None
depends_on = None

WEB_RESULT_V23 = """
    CREATE VIEW web_result AS
    SELECT r.id, r.id AS result_id, r.race_id, l.athlete_id, r.bib, r.full_name_raw,
           r.gender, r.age, r.birth_year, r.club_raw, r.position AS place_abs,
           r.position_gender AS place_gender, r.chip_time_s, r.gun_time_s,
           r.status, r.duplicate_of, r.is_anonymized, r.splits
    FROM result r LEFT JOIN result_athlete l ON l.result_id=r.id
    JOIN web_race ra ON ra.id=r.race_id
"""

WEB_RESULT_V30 = """
    CREATE OR REPLACE VIEW web_result AS
    SELECT r.id, r.id AS result_id, r.race_id, l.athlete_id, r.bib, r.full_name_raw,
           r.gender, r.age, r.birth_year, r.club_raw, r.position AS place_abs,
           r.position_gender AS place_gender, r.chip_time_s, r.gun_time_s,
           r.status, r.duplicate_of, r.is_anonymized, r.splits,
           r.age_group, r.position_age_group AS place_age_group
    FROM result r LEFT JOIN result_athlete l ON l.result_id=r.id
    JOIN web_race ra ON ra.id=r.race_id
"""


def upgrade():
    op.execute("""
        ALTER TABLE athlete
            ADD COLUMN excluded_at timestamptz,
            ADD COLUMN excluded_by integer REFERENCES app_user(id) ON DELETE SET NULL;
        CREATE INDEX athlete_excluded_at_idx ON athlete(excluded_at) WHERE excluded_at IS NOT NULL;
        UPDATE athlete
           SET employee_status = 'former',
               excluded_at = COALESCE(not_employee_since, now())
         WHERE employee_status = 'not_employee';
    """)
    op.execute(WEB_RESULT_V30)


def downgrade():
    op.execute("DROP VIEW web_result")
    op.execute(WEB_RESULT_V23)
    op.execute("""
        UPDATE athlete
           SET employee_status = 'not_employee',
               not_employee_since = COALESCE(not_employee_since, excluded_at, now())
         WHERE employee_status = 'former';
        DROP INDEX athlete_excluded_at_idx;
        ALTER TABLE athlete DROP COLUMN excluded_by, DROP COLUMN excluded_at;
    """)
