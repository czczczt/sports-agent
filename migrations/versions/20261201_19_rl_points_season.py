"""Bind rl_points to the ski season (1 July - 30 June, e.g. 2025/26) so archive ratings use the right season."""

from alembic import op

revision = "20261201_19"
down_revision = "20261201_18"
branch_labels = None
depends_on = None

SEASON_OF = """
    extract(year FROM ({day} AT TIME ZONE 'UTC') - interval '6 months')::int::text || '/' ||
    lpad(mod(extract(year FROM ({day} AT TIME ZONE 'UTC') - interval '6 months')::int + 1, 100)::text, 2, '0')
"""


def upgrade():
    op.execute("ALTER TABLE rl_points ADD COLUMN IF NOT EXISTS season text")
    op.execute(f"UPDATE rl_points SET season = {SEASON_OF.format(day='computed_at')} WHERE season IS NULL")
    op.execute(f"ALTER TABLE rl_points ALTER COLUMN season SET DEFAULT ({SEASON_OF.format(day='now()')})")
    op.execute("ALTER TABLE rl_points ALTER COLUMN season SET NOT NULL")
    op.execute("CREATE INDEX IF NOT EXISTS idx_rl_points_season_athlete ON rl_points(season, athlete_id)")


def downgrade():
    op.execute("DROP INDEX IF EXISTS idx_rl_points_season_athlete")
    op.execute("ALTER TABLE rl_points DROP COLUMN IF EXISTS season")
