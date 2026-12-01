"""Drop the legacy score, norm and running_athlete_rating tables superseded by rating_score, rating_norm and rating_entry."""

from alembic import op

revision = "20261201_18"
down_revision = "20261201_17"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        INSERT INTO rating_norm (year, distance_class, gender, value, unit)
        SELECT year, distance_class, gender, value, unit FROM norm
        ON CONFLICT (year, distance_class, gender) DO NOTHING
    """)
    op.execute("""
        INSERT INTO rating_entry (sport, period_type, period_start, period_end, athlete_id,
                                  formula_version, points, best_points, starts_count, rank)
        SELECT 'run', 'rolling', period_start, period_end, athlete_id,
               formula_version, points, best_points, starts_count, rank
        FROM running_athlete_rating
        ON CONFLICT (sport, period_type, period_start, period_end, athlete_id) DO NOTHING
    """)
    op.execute("DROP VIEW web_athlete_rating")
    op.execute("DROP TABLE running_athlete_rating")
    op.execute("DROP TABLE score")
    op.execute("DROP TABLE norm")
    op.execute("""
        CREATE VIEW web_athlete_rating AS
        SELECT athlete_id, formula_version, period_start, period_end,
               points, best_points, starts_count, rank
        FROM rating_entry
        WHERE sport = 'run' AND period_type = 'rolling'
    """)


def downgrade():
    op.execute("DROP VIEW web_athlete_rating")
    op.execute("""
        CREATE TABLE norm (
            year integer NOT NULL CHECK (year BETWEEN 1 AND 9999),
            distance_class text NOT NULL,
            gender text NOT NULL CHECK (gender IN ('M', 'F')),
            value double precision NOT NULL CHECK (value > 0 AND value < 'Infinity'::float8),
            unit text NOT NULL CHECK (unit = CASE WHEN distance_class = '24h' THEN 'km' ELSE 's' END),
            PRIMARY KEY (year, distance_class, gender)
        )
    """)
    op.execute("""
        CREATE TABLE score (
            result_id bigint NOT NULL REFERENCES result(id) ON DELETE CASCADE,
            formula_version text NOT NULL,
            points double precision CHECK (points > 0 AND points < 'Infinity'::float8),
            reason text,
            breakdown jsonb NOT NULL,
            PRIMARY KEY (result_id, formula_version),
            CHECK ((points IS NOT NULL AND reason IS NULL) OR (points IS NULL AND reason IS NOT NULL))
        )
    """)
    op.execute("""
        CREATE TABLE running_athlete_rating (
            athlete_id INTEGER NOT NULL REFERENCES athlete(id) ON DELETE CASCADE,
            formula_version TEXT NOT NULL,
            period_start TEXT NOT NULL,
            period_end TEXT NOT NULL,
            points DOUBLE PRECISION NOT NULL,
            best_points DOUBLE PRECISION NOT NULL,
            starts_count INTEGER NOT NULL,
            rank INTEGER NOT NULL,
            PRIMARY KEY (athlete_id, formula_version, period_start, period_end)
        )
    """)
    op.execute("""
        CREATE INDEX ix_running_athlete_rating_rank
        ON running_athlete_rating(formula_version, period_start, period_end, rank)
    """)
    op.execute("CREATE VIEW web_athlete_rating AS SELECT * FROM running_athlete_rating")
