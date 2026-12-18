import re

from app.core.repository import ReadRepository
from app.modules.rating.calculator import formula_version_sql
from app.modules.relays.repository import (
    ATHLETE_IS_MEMBER_SQL,
    MEMBER_VISIBLE_SQL,
    TEAM_HAS_VISIBLE_MEMBER_SQL,
    members_of_race,
    team_has_visible_member_sql,
)


class EventsWebRepository(ReadRepository):
    async def list_events(self, query, date_from, date_to, city, source, limit, offset):
        clauses, params = [], {"limit": limit, "offset": offset}
        for index, word in enumerate(
            re.findall(r"\w+", (query or "").lower().replace("ё", "е"))
        ):
            key = f"word{index}"
            clauses.append(f"""(strpos(search_text(e.title), :{key}) > 0 OR EXISTS
                (SELECT 1 FROM web_race ra WHERE ra.event_id=e.id
                 AND strpos(search_text(ra.name_raw), :{key}) > 0))""")
            params[key] = word
        if date_from:
            clauses.append("e.date_begin >= :date_from")
            params["date_from"] = date_from.strip()[:10]
        if date_to:
            clauses.append("e.date_begin <= :date_to")
            params["date_to"] = date_to.strip()[:10]
        if source:
            clauses.append("s.name=:source")
            params["source"] = source.lower()
        if city:
            words = re.findall(r"\w+", city.lower().replace("ё", "е"))
            words = [
                w
                for w in words
                if w not in ("г", "город", "обл", "область", "край", "р", "рн", "район")
            ] or words
            for index, word in enumerate(words):
                stem = word[:-1] if len(word) >= 4 and word[-1] in "аяеиыуюо" else word
                stem = stem if len(stem) >= 3 else word
                key = f"city{index}"
                clauses.append(
                    f"search_text(concat_ws(' ', e.place, e.address)) ~ :{key}"
                )
                params[key] = r"(^|[^a-zа-я0-9_])" + re.escape(stem)
        where = " AND ".join(clauses) or "true"
        return await self.rows(
            f"""
            SELECT e.*, s.name AS source_name FROM web_event e JOIN source s ON s.id=e.source_id
            WHERE {where} ORDER BY e.date_begin DESC NULLS LAST, e.id DESC LIMIT :limit OFFSET :offset
        """,
            params,
        )

    async def protocol(
        self,
        race_id: int,
        search: str | None = None,
        limit: int = 300,
        offset: int = 0,
        employees_only: bool = False,
        privileged: bool = False,
    ):
        clauses = ["r.race_id=:id", "r.duplicate_of IS NULL"]
        params = {"id": race_id, "limit": limit, "offset": offset}
        visible_emp = MEMBER_VISIBLE_SQL
        row_visible = f"(({visible_emp}) OR {TEAM_HAS_VISIBLE_MEMBER_SQL})"
        if employees_only:
            clauses.append(row_visible)
        if search:
            number = re.sub(r"^[№#\s]+", "", search.strip()).lower().replace("ё", "е")
            params["bib"] = number
            name_clauses = []
            for index, word in enumerate(re.findall(r"[a-zа-я0-9]+", number)):
                key = f"word{index}"
                raw_name_match = (
                    f" OR ({visible_emp} AND strpos(search_text(r.full_name_raw),:{key})>0)" if privileged else ""
                )
                member_match = " OR " + team_has_visible_member_sql(f" AND strpos(ma.name_key,:{key})>0")
                name_clauses.append(f"(({visible_emp} AND strpos(a.name_key,:{key})>0){raw_name_match}{member_match})")
                params[key] = word
            name_match = " AND ".join(name_clauses) or "false"
            clauses.append(
                f"((({row_visible}) AND search_text(r.bib)=:bib) OR ({name_match}))"
            )
        where = " AND ".join(clauses)
        return await self.rows(
            f"""
            SELECT r.id AS result_id, {row_visible} AS visible,
                   CASE
                       WHEN {row_visible} THEN r.athlete_id
                       ELSE NULL
                   END AS athlete_id,
                   CASE
                       WHEN {row_visible} THEN r.bib
                       ELSE NULL
                   END AS bib,
                   CASE
                       WHEN {row_visible} THEN COALESCE(r.full_name_raw, 'Участник')
                       ELSE 'Участник'
                   END AS full_name_raw,
                   a.display_name AS athlete_display_name,
                   r.gender, r.age, r.birth_year,
                   CASE
                       WHEN {row_visible} THEN r.club_raw
                       ELSE NULL
                   END AS club_raw,
                   r.place_abs, r.place_gender, r.place_age_group AS place_age, r.age_group,
                   r.chip_time_s, r.gun_time_s, r.status, r.splits,
                   timing.official_time_s, timing_race.place_by,
                   CASE
                       WHEN {row_visible} THEN sc.points
                       ELSE NULL
                   END AS points
            FROM web_result r JOIN result timing ON timing.id=r.id
            JOIN race timing_race ON timing_race.id=r.race_id
            JOIN competition timing_comp ON timing_comp.id=timing_race.competition_id
            LEFT JOIN athlete a ON a.id=r.athlete_id
            LEFT JOIN web_rating_score sc ON sc.result_id=r.id
                 AND sc.formula_version={formula_version_sql("COALESCE(timing_race.sport_type, timing_comp.sport_type, timing_race.sport, 'run')")}
            WHERE {where}
            ORDER BY CASE WHEN r.status='FIN' THEN 0 ELSE 1 END, r.place_abs NULLS LAST,
                     r.chip_time_s NULLS LAST, r.id LIMIT :limit OFFSET :offset
        """,
            params,
        )

    async def relay_members(self, race_id: int):
        return await members_of_race(self, race_id)

    async def athlete_visible(self, athlete_id: int) -> bool:
        return bool(
            await self.scalar(
                """
                SELECT EXISTS (
                    SELECT 1 FROM athlete a
                    WHERE a.id = :athlete_id AND a.is_hidden IS NOT TRUE
                      AND a.excluded_at IS NULL
                )
                """,
                {"athlete_id": athlete_id},
            )
        )

    async def race_counts(self, race_id: int) -> dict:
        row = await self.row(
            f"""
            SELECT COUNT(*) FILTER (WHERE r.status = 'FIN') AS finishers,
                   COUNT(*) FILTER (
                       WHERE r.status = 'FIN' AND (
                           (a.id IS NOT NULL AND a.is_hidden IS NOT TRUE
                            AND a.excluded_at IS NULL)
                           OR {TEAM_HAS_VISIBLE_MEMBER_SQL}
                       )
                   ) AS sber_finishers
            FROM web_result r
            LEFT JOIN athlete a ON a.id = r.athlete_id
            WHERE r.race_id = :race_id AND r.duplicate_of IS NULL
            """,
            {"race_id": race_id},
        )
        return {"finishers": int(row["finishers"] or 0), "sber_finishers": int(row["sber_finishers"] or 0)}

    async def event(self, event_id):
        return await self.row(
            """
            SELECT
                e.id, e.source_id, s.name AS source_name, e.title,
                e.date_begin, e.date_end, e.place, e.address,
                COALESCE(e.status, 'done') AS status,
                COALESCE(e.sport, 'run') AS sport,
                e.series_id, e.series_name, e.possible_duplicate_id
            FROM web_event e
            JOIN source s ON s.id = e.source_id
            WHERE e.id = :event_id
        """,
            {"event_id": event_id},
        )

    async def get_past_edition_stats(
        self,
        event_id: int,
        series_id: int | None = None,
        title: str | None = None,
        date_begin: str | None = None,
    ) -> dict | None:
        """Агрегаты прошлого выпуска серии по сотрудникам (числа без ФИО и списков людей)."""
        past_event = None
        if series_id:
            past_event = await self.row(
                """
                SELECT c.id, c.name AS title, c.date_begin
                FROM competition c
                WHERE c.series_id = :series_id
                  AND c.id != :event_id
                  AND (c.status = 'done' OR c.status IS NULL)
                  AND EXISTS (SELECT 1 FROM web_event active WHERE active.id=c.id)
                  AND (CAST(:date_begin AS text) IS NULL OR c.date_begin < CAST(:date_begin AS date))
                ORDER BY c.date_begin DESC NULLS LAST, c.id DESC
                LIMIT 1
                """,
                {"series_id": series_id, "event_id": event_id, "date_begin": str(date_begin) if date_begin else None},
            )

        if not past_event and title:
            norm_title = re.sub(r"\d{4}", "", title).strip()
            past_event = await self.row(
                """
                SELECT c.id, c.name AS title, c.date_begin
                FROM competition c
                WHERE c.id != :event_id
                  AND (c.status = 'done' OR c.status IS NULL)
                  AND EXISTS (SELECT 1 FROM web_event active WHERE active.id=c.id)
                  AND search_text(c.name) LIKE search_text(:pattern)
                  AND (CAST(:date_begin AS text) IS NULL OR c.date_begin < CAST(:date_begin AS date))
                ORDER BY c.date_begin DESC NULLS LAST, c.id DESC
                LIMIT 1
                """,
                {"event_id": event_id, "pattern": f"%{norm_title[:15]}%", "date_begin": str(date_begin) if date_begin else None},
            )

        if not past_event:
            return None

        past_id = past_event["id"]
        try:
            total_res = await self.scalar(
                """
                SELECT COUNT(DISTINCT l.athlete_id)
                FROM race ra
                JOIN result r ON r.race_id = ra.id
                JOIN result_athlete l ON l.result_id = r.id
                JOIN athlete a ON a.id = l.athlete_id
                WHERE ra.competition_id = :past_id
                  AND ra.superseded_by_race_id IS NULL
                  AND a.employee_status IN ('presumed', 'confirmed')
                """,
                {"past_id": past_id},
            )

            dist_rows = await self.rows(
                """
                SELECT COALESCE(ra.name, 'Дистанция') AS distance_name, COUNT(DISTINCT l.athlete_id) AS count
                FROM race ra
                JOIN result r ON r.race_id = ra.id
                JOIN result_athlete l ON l.result_id = r.id
                JOIN athlete a ON a.id = l.athlete_id
                WHERE ra.competition_id = :past_id
                  AND ra.superseded_by_race_id IS NULL
                  AND a.employee_status IN ('presumed', 'confirmed')
                GROUP BY ra.id, ra.name
                ORDER BY count DESC, ra.id ASC
                """,
                {"past_id": past_id},
            )
        except Exception:
            return None

        year = None
        if past_event.get("date_begin"):
            try:
                year = int(str(past_event["date_begin"])[:4])
            except ValueError:
                pass

        return {
            "edition_year": year,
            "edition_title": past_event.get("title"),
            "employees_total": int(total_res or 0),
            "distance_counts": [
                {"distance_name": d.get("distance_name") or "Дистанция", "count": int(d.get("count", 0))}
                for d in dist_rows
            ],
        }

    async def event_races(self, event_id):
        return await self.rows(
            """
            SELECT id, event_id, name_raw, norm_distance, distance_m, distance_km_raw, total_count
            FROM web_race
            WHERE event_id = :event_id
            ORDER BY distance_m ASC, id ASC
        """,
            {"event_id": event_id},
        )

    async def race_distance(self, race_id):
        return await self.row(
            """
            SELECT distance_m FROM web_race WHERE id = :race_id
        """,
            {"race_id": race_id},
        )

    async def athlete_result(self, race_id, athlete_id):
        return await self.row(
            f"""
            SELECT
                r.id AS result_id,
                r.athlete_id,
                r.bib,
                r.full_name_raw,
                r.gender,
                r.age,
                r.birth_year,
                r.club_raw,
                a.display_name AS athlete_display_name,
                r.place_abs,
                r.place_gender,
                r.chip_time_s,
                r.gun_time_s,
                r.status,
                r.splits,
                TRUE AS visible,
                timing.official_time_s,
                timing_race.place_by
            FROM web_result r JOIN result timing ON timing.id=r.id
            JOIN race timing_race ON timing_race.id=r.race_id
            LEFT JOIN athlete a ON a.id=r.athlete_id
            WHERE r.race_id = :race_id AND r.duplicate_of IS NULL
              AND (r.athlete_id = :athlete_id
                   OR {ATHLETE_IS_MEMBER_SQL})
            ORDER BY (r.athlete_id = :athlete_id) DESC NULLS LAST, r.id
            LIMIT 1
        """,
            {"race_id": race_id, "athlete_id": athlete_id},
        )

    async def race(self, race_id):
        return await self.row(
            """
            SELECT w.id, w.event_id, w.name_raw, w.norm_distance, w.distance_m, w.total_count,
                   COALESCE(ra.sport, ra.sport_type, c.sport_type) AS sport, ra.elevation_gain_m,
                   CASE WHEN COALESCE(ra.sport_type, c.sport_type, ra.sport) = 'triathlon'
                        THEN COALESCE(ra.special, 'regular') END AS special
            FROM web_race w JOIN race ra ON ra.id = w.id JOIN competition c ON c.id = ra.competition_id
            WHERE w.id = :race_id
        """,
            {"race_id": race_id},
        )

    async def finishers(self, race_id):
        return await self.rows(
            """
            SELECT r.id, r.chip_time_s, r.gun_time_s, r.place_abs, r.athlete_id,
                   timing.official_time_s, timing_race.place_by
            FROM web_result r JOIN result timing ON timing.id=r.id
            JOIN race timing_race ON timing_race.id=r.race_id
            WHERE r.race_id = :race_id
              AND r.status = 'FIN'
              AND r.duplicate_of IS NULL
        """,
            {"race_id": race_id},
        )

    async def athlete_status(self, race_id, athlete_id):
        return await self.row(
            """
            SELECT r.id, r.status, r.place_abs, r.chip_time_s, r.gun_time_s
            FROM web_result r
            WHERE r.race_id = :race_id AND r.athlete_id = :athlete_id AND r.duplicate_of IS NULL
            LIMIT 1
        """,
            {"race_id": race_id, "athlete_id": athlete_id},
        )

    async def races_for_events(self, ids):
        rows = await self.rows(
            """
            SELECT id,event_id,name_raw,norm_distance,distance_m,distance_km_raw,total_count
            FROM web_race WHERE event_id=ANY(CAST(:ids AS integer[]))
            ORDER BY distance_m NULLS FIRST,id
        """,
            {"ids": ids},
        )
        grouped = {}
        for row in rows:
            grouped.setdefault(row["event_id"], []).append(row)
        return grouped
