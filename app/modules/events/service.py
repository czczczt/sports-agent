from typing import Any

from app.modules.athletes.service import (
    clean_club,
    format_pace,
    format_time,
)
from app.modules.events.schemas import (
    CompetitionDistribution,
    DistributionBin,
    EventItem,
    PastEditionStats,
    RaceItem,
    RaceProtocolItem,
    RelayMemberItem,
)
from app.modules.events.web_repository import EventsWebRepository


async def list_events(
    conn: EventsWebRepository,
    query: str | None = None,
    title: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    city: str | None = None,
    source: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[EventItem]:
    rows = await conn.list_events(
        query or title, date_from, date_to, city, source, limit, offset
    )

    races_by_event = await conn.races_for_events([r["id"] for r in rows])
    events = []
    for r in rows:
        eid = r["id"]
        races_rows = races_by_event.get(eid, [])

        races = [
            RaceItem(
                id=ra["id"],
                name_raw=ra["name_raw"] or "Дистанция",
                norm_distance=ra["norm_distance"],
                distance_m=ra["distance_m"],
                distance_km_raw=ra["distance_km_raw"],
                total_count=ra["total_count"],
            )
            for ra in races_rows
        ]

        past_edition_data = await conn.get_past_edition_stats(
            event_id=r["id"],
            series_id=r.get("series_id"),
            title=r.get("title"),
            date_begin=r.get("date_begin"),
        )
        past_stats = PastEditionStats(**past_edition_data) if past_edition_data else None

        events.append(
            EventItem(
                id=r["id"],
                source_id=r["source_id"],
                source_name=r["source_name"],
                title=r["title"] or "Беговой старт",
                date_begin=r["date_begin"],
                date_end=r["date_end"],
                place=r["place"],
                address=r["address"],
                status=r.get("status") or "done",
                sport=r.get("sport") or "run",
                series_id=r.get("series_id"),
                series_name=r.get("series_name"),
                possible_duplicate_id=r.get("possible_duplicate_id"),
                past_edition=past_stats,
                races=races,
            )
        )

    return events


async def get_event_by_id(conn: EventsWebRepository, event_id: int) -> EventItem | None:
    row = await conn.event(event_id)
    if not row:
        return None

    races_rows = await conn.event_races(event_id)

    races = [
        RaceItem(
            id=ra["id"],
            name_raw=ra["name_raw"] or "Дистанция",
            norm_distance=ra["norm_distance"],
            distance_m=ra["distance_m"],
            distance_km_raw=ra["distance_km_raw"],
            total_count=ra["total_count"],
        )
        for ra in races_rows
    ]

    past_edition_data = await conn.get_past_edition_stats(
        event_id=row["id"],
        series_id=row.get("series_id"),
        title=row.get("title"),
        date_begin=row.get("date_begin"),
    )
    past_stats = PastEditionStats(**past_edition_data) if past_edition_data else None

    return EventItem(
        id=row["id"],
        source_id=row["source_id"],
        source_name=row["source_name"],
        title=row["title"] or "Беговой старт",
        date_begin=row["date_begin"],
        date_end=row["date_end"],
        place=row["place"],
        address=row["address"],
        status=row.get("status") or "done",
        sport=row.get("sport") or "run",
        series_id=row.get("series_id"),
        series_name=row.get("series_name"),
        possible_duplicate_id=row.get("possible_duplicate_id"),
        past_edition=past_stats,
        races=races,
    )


def _finish_time(r: dict):
    official_time_s = r.get("official_time_s")
    time_s = r["chip_time_s"] if r["chip_time_s"] is not None else r["gun_time_s"]
    if official_time_s is not None and (r.get("place_by") == "official" or time_s is None):
        time_s = official_time_s
    return time_s


def _row_to_protocol_item(r: dict, dist_m: int | None, privileged: bool = False) -> RaceProtocolItem:
    official_time_s = r.get("official_time_s")
    time_s = _finish_time(r)
    raw_age = r["age"]
    if raw_age == 0 or (raw_age is None and r["birth_year"] == 2026):
        display_age = 1
    else:
        display_age = raw_age
    is_employee = bool(r["visible"]) if "visible" in r else bool(r.get("athlete_id"))
    pts = r.get("points")
    full_name = r["full_name_raw"] if privileged else (r.get("athlete_display_name") or r["full_name_raw"])
    return RaceProtocolItem(
        result_id=r["result_id"],
        athlete_id=r["athlete_id"] if is_employee else None,
        bib=r["bib"] if is_employee else None,
        full_name_raw=full_name if is_employee else "Участник",
        gender=r["gender"],
        age=display_age,
        birth_year=r["birth_year"],
        club_raw=clean_club(r["club_raw"]) if is_employee and privileged else None,
        place_abs=r["place_abs"],
        place_gender=r["place_gender"],
        place_age=r.get("place_age"),
        age_group=r.get("age_group"),
        chip_time_s=r["chip_time_s"],
        gun_time_s=r["gun_time_s"],
        official_time_s=official_time_s,
        time_formatted=format_time(time_s),
        pace_formatted=format_pace(time_s, dist_m),
        status=r["status"],
        points=round(float(pts), 1) if is_employee and pts is not None else None,
        splits=r.get("splits"),
    )


async def get_race_results(
    conn: EventsWebRepository,
    race_id: int,
    search_query: str | None = None,
    limit: int = 300,
    offset: int = 0,
    employees_only: bool = False,
    privileged: bool = False,
) -> list[RaceProtocolItem]:
    race = await conn.race(race_id)
    dist_m = race["distance_m"] if race else None
    rows = await conn.protocol(
        race_id,
        search_query,
        limit,
        offset,
        employees_only=employees_only or not privileged,
        privileged=privileged,
    )

    items = [_row_to_protocol_item(r, dist_m, privileged) for r in rows]
    await _attach_members(conn, race_id, items)
    return items


async def _attach_members(conn: EventsWebRepository, race_id: int, items: list[RaceProtocolItem]) -> None:
    members: dict[int, list[RelayMemberItem]] = {}
    for member in await conn.relay_members(race_id):
        members.setdefault(member["result_id"], []).append(
            RelayMemberItem(**{k: v for k, v in member.items() if k != "result_id"})
        )
    for item in items:
        item.members = members.get(item.result_id)


async def resolve_highlight_athlete(
    conn: EventsWebRepository,
    athlete_id: int | None,
    privileged: bool,
    viewer_athlete_id: int | None,
) -> int | None:
    if athlete_id is None or privileged or athlete_id == viewer_athlete_id:
        return athlete_id
    return athlete_id if await conn.athlete_visible(athlete_id) else None


async def get_athlete_race_result(
    conn: EventsWebRepository, race_id: int, athlete_id: int, privileged: bool = False
) -> RaceProtocolItem | None:
    race = await conn.race_distance(race_id)
    dist_m = race["distance_m"] if race else None

    row = await conn.athlete_result(race_id, athlete_id)

    if not row:
        return None
    item = _row_to_protocol_item(row, dist_m, privileged)
    await _attach_members(conn, race_id, [item])
    return item


async def get_race_competition(
    conn: EventsWebRepository, race_id: int, athlete_id: int | None = None
) -> CompetitionDistribution | None:
    race = await conn.race(race_id)
    if not race:
        return None

    rows = await conn.finishers(race_id)

    if not rows:
        return None

    times = []
    athlete_res = None
    for r in rows:
        t = _finish_time(r)
        if t and t > 0:
            times.append(t)
            if athlete_id and r["athlete_id"] == athlete_id:
                athlete_res = {
                    "result_id": r["id"],
                    "place_abs": r["place_abs"],
                    "time_s": t,
                    "time_formatted": format_time(t),
                    "pace_formatted": format_pace(t, race["distance_m"]),
                    "status": "FIN",
                }

    if athlete_id and not athlete_res:
        non_fin_row = await conn.athlete_status(race_id, athlete_id)
        if non_fin_row:
            status = non_fin_row["status"]
            athlete_res = {
                "result_id": non_fin_row["id"],
                "place_abs": status,
                "time_s": 0.0,
                "time_formatted": status,
                "pace_formatted": status,
                "status": status,
                "summary_text": f"Статус на дистанции: {status}",
            }

    if not times:
        return None

    times.sort()
    total_fin = len(times)
    min_t = times[0]
    max_t = times[-1]

    p25 = times[int(0.25 * total_fin)]
    med = times[int(0.50 * total_fin)]
    p75 = times[int(0.75 * total_fin)]

    if athlete_res and isinstance(athlete_res.get("place_abs"), (int, float)):
        pl = athlete_res["place_abs"]
        pct = round(100.0 * (total_fin - pl + 1) / total_fin, 1)
        top_pct = round(100.0 * pl / total_fin, 1)
        athlete_res["percentile"] = pct
        athlete_res["top_percent"] = top_pct
        athlete_res["summary_text"] = (
            f"Финишировал на {pl} месте из {total_fin} участников (топ {top_pct}% протокола)."
        )
    elif athlete_res and athlete_res.get("status") in ("DNS", "DNF", "DSQ", "NC"):
        status = athlete_res["status"]
        athlete_res["percentile"] = None
        athlete_res["top_percent"] = None
        athlete_res["summary_text"] = f"Статус на дистанции: {status}"

    num_bins = 10
    step = (max_t - min_t) / num_bins if max_t > min_t else 1.0
    bins: list[DistributionBin] = []

    for i in range(num_bins):
        b_start = min_t + i * step
        b_end = min_t + (i + 1) * step
        count = sum(
            1
            for t in times
            if b_start <= t < b_end or (i == num_bins - 1 and t == b_end)
        )
        label = f"{format_time(b_start)} - {format_time(b_end)}"
        bins.append(
            DistributionBin(
                bin_start_s=round(b_start, 1),
                bin_end_s=round(b_end, 1),
                label=label,
                count=count,
            )
        )

    return CompetitionDistribution(
        race_id=race["id"],
        race_name=race["name_raw"] or "Дистанция",
        norm_distance=race["norm_distance"],
        distance_m=race["distance_m"],
        total_finishers=total_fin,
        min_time_s=min_t,
        max_time_s=max_t,
        median_time_s=med,
        p25_time_s=p25,
        p75_time_s=p75,
        distribution_bins=bins,
        athlete_result=athlete_res,
    )


async def get_race_page(
    conn: EventsWebRepository,
    race_id: int,
    search_query: str | None = None,
    athlete_id: int | None = None,
    limit: int = 300,
    employees_only: bool = False,
    privileged: bool = False,
    viewer_athlete_id: int | None = None,
) -> dict[str, Any] | None:
    race_row = await conn.race(race_id)
    if not race_row:
        return None

    athlete_id = await resolve_highlight_athlete(conn, athlete_id, privileged, viewer_athlete_id)
    event = await get_event_by_id(conn, event_id=race_row["event_id"])
    results = await get_race_results(
        conn,
        race_id=race_id,
        search_query=search_query,
        limit=limit,
        offset=0,
        employees_only=employees_only,
        privileged=privileged,
    )

    pinned = None
    if athlete_id and not search_query:
        athlete_item = await get_athlete_race_result(
            conn, race_id=race_id, athlete_id=athlete_id, privileged=privileged
        )
        if athlete_item and (
            athlete_item.place_abs is None or athlete_item.place_abs > 100
        ):
            pinned = athlete_item
            results = [r for r in results if r.result_id != athlete_item.result_id and r.athlete_id != athlete_id]

    counts = await conn.race_counts(race_id)
    finishers_count = counts["finishers"] or race_row.get("total_count") or 0

    return {
        "race": {**race_row, "name_raw": race_row["name_raw"] or "Дистанция"},
        "event": event,
        "results": results,
        "pinned_athlete_result": pinned,
        "competition": await get_race_competition(
            conn, race_id=race_id, athlete_id=athlete_id
        ),
        "finishers_count": finishers_count,
        "sber_finishers_count": counts["sber_finishers"],
    }


class EventService:
    def __init__(self, repository):
        self.repository = repository

    async def list_events(
        self,
        query: str | None = None,
        title: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        city: str | None = None,
        source: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ):
        return await list_events(
            self.repository,
            query,
            title,
            date_from,
            date_to,
            city,
            source,
            limit,
            offset,
        )

    async def get_event_by_id(self, event_id: int):
        return await get_event_by_id(self.repository, event_id)

    async def get_race_results(
        self,
        race_id: int,
        search_query: str | None = None,
        limit: int = 300,
        offset: int = 0,
        employees_only: bool = False,
        privileged: bool = False,
    ):
        return await get_race_results(
            self.repository, race_id, search_query, limit, offset, employees_only, privileged
        )

    async def resolve_highlight_athlete(
        self, athlete_id: int | None, privileged: bool, viewer_athlete_id: int | None
    ):
        return await resolve_highlight_athlete(
            self.repository, athlete_id, privileged, viewer_athlete_id
        )

    async def get_athlete_race_result(self, race_id: int, athlete_id: int):
        return await get_athlete_race_result(
            self.repository, race_id, athlete_id
        )

    async def get_race_competition(self, race_id: int, athlete_id: int | None = None):
        return await get_race_competition(
            self.repository, race_id, athlete_id
        )

    async def race(self, race_id):
        return await self.repository.race(race_id)

    async def get_race_page(
        self,
        race_id,
        search_query=None,
        athlete_id=None,
        limit=300,
        employees_only=False,
        privileged=False,
        viewer_athlete_id=None,
    ):
        return await get_race_page(
            self.repository,
            race_id,
            search_query,
            athlete_id,
            limit,
            employees_only,
            privileged,
            viewer_athlete_id,
        )
