import logging
from typing import Any

from sqlalchemy import text

from app.core.repository import ReadRepository
from app.modules.athletes.service import clean_club
from app.modules.rating.calculator import RATING_PERIOD_DAYS, SPORT_SQL
from app.modules.rating.periods import birth_year_range, matches_age, ski_season_label
from app.modules.relays.repository import member_scores_union_sql

logger = logging.getLogger(__name__)

FORMULA_VERSION = "run-v1"

VISIBLE_ATHLETE_SQL = "a.is_hidden = FALSE AND a.excluded_at IS NULL"
EMPLOYEE_FILTER_SQL = {
    "confirmed": "a.employee_status = 'confirmed'",
    "active": "COALESCE(a.employee_status, 'presumed') IN ('presumed', 'confirmed')",
    "former": "a.employee_status = 'former'",
}


def _with_clean_club(row: dict[str, Any]) -> dict[str, Any]:
    return {**row, "club": clean_club(row.get("club"))}


class RatingRepository(ReadRepository):
    async def _query(self, query, args):
        parts = query.split("?")
        if len(parts) - 1 != len(args):
            raise ValueError("SQL bind count mismatch")
        sql = "".join(
            part + (f":p{i}" if i < len(args) else "") for i, part in enumerate(parts)
        )
        return await self.session.execute(
            text(sql), {f"p{i}": v for i, v in enumerate(args)}
        )

    async def _rl_points_map(self, season_day: Any) -> dict[int, float]:
        if not await self.fetchval("SELECT to_regclass('rl_points') IS NOT NULL"):
            logger.warning("Таблица rl_points отсутствует, очки RL не учитываются")
            return {}
        rl_rows = await self.fetch(
            """SELECT DISTINCT ON (athlete_id) athlete_id, points FROM rl_points
               WHERE season = ? ORDER BY athlete_id, computed_at DESC""",
            ski_season_label(season_day),
        )
        return {r["athlete_id"]: float(r["points"]) for r in rl_rows}

    async def fetch(self, query, *args):
        return (await self._query(query, args)).mappings().all()

    async def fetchrow(self, query, *args):
        return (await self._query(query, args)).mappings().first()

    async def fetchval(self, query, *args):
        return (await self._query(query, args)).scalar()

    async def _published_version(self, sport: str = "run"):
        if not hasattr(self, "_versions"):
            self._versions = {}
        if sport not in self._versions:
            self._versions[sport] = await self.fetchrow(
                """SELECT v.id AS version_id, v.period_start, v.period_end, v.published_at
                   FROM rating_publication p JOIN rating_version v ON v.id = p.version_id
                   WHERE p.sport = ?""",
                sport,
            )
        return self._versions[sport]

    async def _published_rows(
        self, version, gender=None, search=None, athlete_id=None, limit=100, age_from=None, age_to=None,
        employee="all",
    ):
        conditions = [
            "v.version_id = ?",
            VISIBLE_ATHLETE_SQL,
        ]
        args = [version["version_id"]]
        if employee in EMPLOYEE_FILTER_SQL:
            conditions.append(EMPLOYEE_FILTER_SQL[employee])
        if gender:
            conditions.append("v.gender = ?")
            args.append(gender)
        year_min, year_max = birth_year_range(age_from, age_to, int(str(version["period_end"])[:4]))
        if year_min is not None:
            conditions.append("v.birth_year >= ?")
            args.append(year_min)
        if year_max is not None:
            conditions.append("v.birth_year <= ?")
            args.append(year_max)
        ranked = f"""SELECT ROW_NUMBER() OVER (ORDER BY v.points DESC, v.best_points DESC,
                     v.starts_count DESC, v.athlete_id) AS rank, v.athlete_id, v.display_name,
                     v.birth_year, v.gender, v.points, v.best_points, v.starts_count, v.name_key,
                     a.club, a.employee_status
                     FROM rating_version_row v JOIN athlete a ON a.id = v.athlete_id
                     WHERE {' AND '.join(conditions)}"""
        filters = []
        if search:
            filters.append("name_key LIKE ?")
            args.append(f"%{search.lower().replace('\u0451', '\u0435')}%")
        if athlete_id is not None:
            filters.append("athlete_id = ?")
            args.append(athlete_id)
        where = " WHERE " + " AND ".join(filters) if filters else ""
        query = f"WITH ranked AS ({ranked}) SELECT * FROM ranked{where}"
        rows = await self.fetch(query + " ORDER BY rank LIMIT ?", *args, limit)
        total = await self.fetchval(
            f"WITH ranked AS ({ranked}) SELECT COUNT(*) FROM ranked{where}", *args
        )
        return [
            _with_clean_club({key: value for key, value in row.items() if key != "name_key"})
            for row in rows
        ], total

    async def get_rating_page(
        self,
        *,
        sport: str = "run",
        as_of: Any = None,
        gender: str | None = None,
        search: str | None = None,
        limit: int = 100,
        age_from: int | None = None,
        age_to: int | None = None,
        employee: str = "all",
        window: tuple[Any, Any] | None = None,
    ) -> dict[str, Any]:
        """Возвращает сохранённый рейтинг, срез на дату или архивный период (SPEC v1.3 §9.6)."""
        from datetime import date, timedelta

        if as_of is not None or window is not None:
            if as_of is not None:
                end_date = as_of if isinstance(as_of, date) else date.fromisoformat(str(as_of)[:10])
                start_date = end_date - timedelta(days=RATING_PERIOD_DAYS)
            else:
                start_date, end_date = window
            start_str = start_date.isoformat()
            end_str = end_date.isoformat()

            sport_values = ("ski", "biathlon") if sport == "ski" else (sport,)
            sport_clause = f"{SPORT_SQL} IN ({', '.join('?' * len(sport_values))})"
            query_args: list[Any] = [start_date, end_date, *sport_values]
            employee_clause = f" AND {EMPLOYEE_FILTER_SQL[employee]}" if employee in EMPLOYEE_FILTER_SQL else ""

            cut_rows = await self.fetch(
                f"""
                SELECT a.id AS athlete_id, a.display_name, a.birth_year, a.gender, a.club, a.employee_status,
                       SUM(s.points) AS points, MAX(s.points) AS best_points,
                       COUNT(*) AS starts_count
                FROM athlete a
                JOIN (
                    {member_scores_union_sql()}
                ) s ON s.athlete_id = a.id
                JOIN result r ON r.id = s.result_id
                JOIN race ra ON ra.id = r.race_id
                JOIN competition c ON c.id = ra.competition_id
                WHERE s.points IS NOT NULL
                  AND ra.superseded_by_race_id IS NULL
                  AND c.date_begin BETWEEN ? AND ?
                  AND {sport_clause}
                  AND {VISIBLE_ATHLETE_SQL}{employee_clause}
                GROUP BY a.id, a.display_name, a.birth_year, a.gender, a.club, a.employee_status
                ORDER BY points DESC, best_points DESC, starts_count DESC, a.id ASC
                """,
                *query_args,
            )

            # Для лыж учитываем очки RL
            rl_map = await self._rl_points_map(end_date) if sport == "ski" else {}

            processed = []
            for r in cut_rows:
                aid = r["athlete_id"]
                pts = float(r["points"])
                if sport == "ski" and aid in rl_map:
                    pts += rl_map[aid] / 7.0
                processed.append({
                    "athlete_id": aid,
                    "display_name": r["display_name"],
                    "birth_year": r["birth_year"],
                    "gender": r["gender"],
                    "club": clean_club(r.get("club")),
                    "employee_status": r.get("employee_status"),
                    "points": pts,
                    "best_points": float(r["best_points"]),
                    "starts_count": int(r["starts_count"]),
                })

            processed.sort(
                key=lambda x: (x["points"], x["best_points"], x["starts_count"], -x["athlete_id"]),
                reverse=True,
            )

            # Фильтрация по полу, возрасту и поиску
            if gender in ("M", "F"):
                processed = [p for p in processed if p["gender"] == gender]
            if age_from is not None or age_to is not None:
                processed = [p for p in processed if matches_age(p["birth_year"], age_from, age_to, end_date.year)]
            if search:
                s_lower = search.lower().replace("ё", "е")
                processed = [p for p in processed if s_lower in p["display_name"].lower().replace("ё", "е")]

            snap_map: dict[int, int] = {}
            if window is None:
                target_snap_date = end_date - timedelta(days=30)
                prev_snaps = await self.fetch(
                    """
                    SELECT athlete_id, rank
                    FROM rating_snapshot
                    WHERE sport = ?
                      AND taken_on = (
                          SELECT MAX(taken_on) FROM rating_snapshot
                          WHERE sport = ? AND taken_on <= ?
                      )
                    """,
                    sport, sport, target_snap_date,
                )
                snap_map = {s["athlete_id"]: int(s["rank"]) for s in prev_snaps}

            total_count = len(processed)
            ranked_rows = []
            for idx, item in enumerate(processed[:limit], 1):
                prev_rank = snap_map.get(item["athlete_id"])
                delta = (prev_rank - idx) if prev_rank is not None else None
                ranked_rows.append({
                    "rank": idx,
                    "athlete_id": item["athlete_id"],
                    "display_name": item["display_name"],
                    "birth_year": item["birth_year"],
                    "gender": item["gender"],
                    "club": item["club"],
                    "employee_status": item["employee_status"],
                    "points": item["points"],
                    "best_points": item["best_points"],
                    "starts_count": item["starts_count"],
                    "rank_delta": delta,
                })

            return {
                "sport": sport,
                "as_of": end_str if as_of is not None else None,
                "period_start": start_str,
                "period_end": end_str,
                "rows": ranked_rows,
                "total": total_count,
            }

        # 2. Обычный режим (rolling 365 дней)
        version = await self._published_version(sport)
        if version:
            rows, total = await self._published_rows(
                version, gender, search, limit=limit, age_from=age_from, age_to=age_to, employee=employee
            )
            return {**dict(version), "sport": sport, "rows": rows, "total": total}

        period = await self.fetchrow(
            """
            SELECT period_start, period_end
            FROM rating_entry
            WHERE sport = ? AND period_type = 'rolling'
            ORDER BY period_end DESC
            LIMIT 1
            """,
            sport,
        )

        if not period:
            return {"sport": sport, "period_start": None, "period_end": None, "rows": [], "total": 0}

        conditions = [
            "re.sport = ?",
            "re.period_type = 'rolling'",
            "re.period_start = ?",
            "re.period_end = ?",
            VISIBLE_ATHLETE_SQL,
        ]
        if employee in EMPLOYEE_FILTER_SQL:
            conditions.append(EMPLOYEE_FILTER_SQL[employee])
        params: list[Any] = [sport, period["period_start"], period["period_end"]]
        if gender in ("M", "F"):
            conditions.append("a.gender = ?")
            params.append(gender)
        year_min, year_max = birth_year_range(age_from, age_to, int(str(period["period_end"])[:4]))
        if year_min is not None:
            conditions.append("a.birth_year >= ?")
            params.append(year_min)
        if year_max is not None:
            conditions.append("a.birth_year <= ?")
            params.append(year_max)
        if search:
            conditions.append("a.name_key LIKE ?")
            params.append(f"%{search.lower().replace('ё', 'е')}%")

        where = " AND ".join(conditions)
        raw_rows = await self.fetch(
            f"""
            SELECT re.rank, a.id AS athlete_id, a.display_name, a.birth_year,
                   a.gender, a.club, a.employee_status, re.points, re.best_points, re.starts_count
            FROM rating_entry re
            JOIN athlete a ON a.id = re.athlete_id
            WHERE {where}
            ORDER BY re.points DESC, re.best_points DESC, re.starts_count DESC, re.athlete_id
            LIMIT ?
            """,
            *params,
            limit,
        )
        total = await self.fetchval(
            f"""
            SELECT COUNT(*)
            FROM rating_entry re
            JOIN athlete a ON a.id = re.athlete_id
            WHERE {where}
            """,
            *params,
        )

        # Вычисляем rank_delta по rating_snapshot за прошлый месяц
        snap_map = {}
        p_end_date = date.fromisoformat(str(period["period_end"])[:10])
        prev_snaps = await self.fetch(
            """
            SELECT athlete_id, rank
            FROM rating_snapshot
            WHERE sport = ?
              AND taken_on = (
                  SELECT MAX(taken_on) FROM rating_snapshot
                  WHERE sport = ? AND taken_on <= ?
              )
            """,
            sport, sport, p_end_date - timedelta(days=30),
        )
        snap_map = {s["athlete_id"]: int(s["rank"]) for s in prev_snaps}

        rows = [
            {
                "rank": index,
                "athlete_id": row["athlete_id"],
                "display_name": row["display_name"],
                "birth_year": row["birth_year"],
                "gender": row["gender"],
                "club": clean_club(row["club"]),
                "employee_status": row["employee_status"],
                "points": row["points"],
                "best_points": row["best_points"],
                "starts_count": row["starts_count"],
                "rank_delta": (snap_map.get(row["athlete_id"]) - index) if row["athlete_id"] in snap_map else None,
            }
            for index, row in enumerate(raw_rows, 1)
        ]
        return {
            "sport": sport,
            "period_start": period["period_start"],
            "period_end": period["period_end"],
            "rows": rows,
            "total": total or 0,
        }

    async def get_rating_me_row(
        self,
        athlete_id: int,
        gender: str | None = None,
        sport: str = "run",
        as_of: Any = None,
        age_from: int | None = None,
        age_to: int | None = None,
        employee: str = "all",
        window: tuple[Any, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Строка «это вы» для страницы рейтинга.

        Если выбран фильтр по полу, место пересчитывается среди спортсменов этого пола
        (с теми же тай-брейками, что и общий рейтинг). Спортсмен другого пола скрывается.
        """
        page = await self.get_rating_page(
            sport=sport, as_of=as_of, gender=gender, limit=1000, age_from=age_from, age_to=age_to,
            employee=employee, window=window
        )
        for row in page.get("rows", []):
            if row["athlete_id"] == athlete_id:
                return row
        return None

    async def get_rating_norms(self, year: int = 2026) -> dict[str, Any]:
        """Нормативы года и период действующего рейтинга — для страницы «Как посчитано»."""
        norms = await self.fetch(
            """
            SELECT distance_class, gender, value, unit
            FROM rating_norm
            WHERE year = ?
            ORDER BY CASE distance_class
                WHEN '60m' THEN 1 WHEN '100m' THEN 2 WHEN '200m' THEN 3
                WHEN '400m' THEN 4 WHEN '800m' THEN 5 WHEN '1000m' THEN 6
                WHEN '1500m' THEN 7 WHEN '1mile' THEN 8 WHEN '3000m' THEN 9
                WHEN '5000m' THEN 10 WHEN '10000m' THEN 11
                WHEN 'half_marathon' THEN 12 WHEN 'marathon' THEN 13
                WHEN '100km' THEN 14 WHEN '24h' THEN 15 ELSE 99 END,
                gender
            """,
            year,
        )
        period = await self._published_version()
        if not period:
            period = await self.fetchrow(
                """
                SELECT period_start, period_end FROM rating_entry
                WHERE sport = 'run' AND period_type = 'rolling' AND formula_version = ?
                ORDER BY period_end DESC LIMIT 1
                """,
                FORMULA_VERSION,
            )
        return {
            "year": year,
            "norms": [dict(row) for row in norms],
            "period_start": period["period_start"] if period else None,
            "period_end": period["period_end"] if period else None,
        }
