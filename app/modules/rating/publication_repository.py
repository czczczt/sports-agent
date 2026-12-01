"""Synchronous PostgreSQL operations for transactional rating publication."""


class RatingPublicationRepository:
    def __init__(self, connection):
        self.connection = connection

    def existing_versions(self, run_id):
        with self.connection.cursor() as cursor:
            cursor.execute("SELECT sport, id FROM rating_version WHERE run_id = %s", (run_id,))
            return dict(cursor.fetchall())

    def previous_version(self, sport):
        with self.connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO rating_publication(sport) VALUES (%s) ON CONFLICT DO NOTHING", (sport,)
            )
            cursor.execute("SELECT version_id FROM rating_publication WHERE sport = %s FOR UPDATE", (sport,))
            return cursor.fetchone()[0]

    def legacy_entries(self, sport, formula_version):
        with self.connection.cursor() as cursor:
            cursor.execute(
                """SELECT period_start, period_end, COUNT(*) FROM rating_entry
                   WHERE sport = %s AND period_type = 'rolling' AND formula_version = %s
                   GROUP BY period_start, period_end
                   ORDER BY period_end DESC LIMIT 1""",
                (sport, formula_version),
            )
            return cursor.fetchone()

    def comparable_count(self, previous_id, formula_version):
        with self.connection.cursor() as cursor:
            cursor.execute(
                "SELECT athlete_count FROM rating_version WHERE id = %s AND formula_version = %s",
                (previous_id, formula_version),
            )
            row = cursor.fetchone()
            return row[0] if row else None

    def publish(self, run_id, sport, formula_version, summary, athletes_rated):
        with self.connection.cursor() as cursor:
            cursor.execute(
                """INSERT INTO rating_version (run_id, sport, formula_version, period_start, period_end, athlete_count)
                   VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
                (run_id, sport, formula_version, summary["period_start"], summary["period_end"], athletes_rated),
            )
            version_id = cursor.fetchone()[0]
            cursor.execute(
                """INSERT INTO rating_version_row
                   (version_id, athlete_id, display_name, birth_year, gender, name_key,
                    points, best_points, starts_count, rank)
                   SELECT %s, a.id, a.display_name, a.birth_year, a.gender, a.name_key,
                          ar.points, ar.best_points, ar.starts_count, ar.rank
                   FROM rating_entry ar JOIN athlete a ON a.id = ar.athlete_id
                   WHERE ar.sport = %s AND ar.period_type = 'rolling'
                     AND ar.formula_version = %s AND ar.period_start = %s AND ar.period_end = %s""",
                (version_id, sport, formula_version, summary["period_start"], summary["period_end"]),
            )
            cursor.execute("UPDATE rating_publication SET version_id = %s WHERE sport = %s", (version_id, sport))
            return version_id
