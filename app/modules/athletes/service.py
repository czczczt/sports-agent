import json
import re
from datetime import date
from typing import Any

from app.modules.athletes.schemas import (
    AthleteCandidate,
    AthleteResultItem,
    AthleteSummaryResponse,
    DisciplinePace,
    DynamicsPoint,
    PersonalBestItem,
    RatingPlaceholder,
    SportRatingTotal,
)
from app.modules.athletes.web_repository import AthletesWebRepository
from app.modules.rating.periods import ski_season_label
from parser_running.distance_classification import classify_triathlon

RL_DIVISOR = 7
SPORT_ORDER = ("run", "ski", "triathlon", "trail")

# Словарь читаемых названий дистанций
DISTANCE_TITLES = {
    "60m": "60 м",
    "100m": "100 м",
    "200m": "200 м",
    "400m": "400 м",
    "800m": "800 м",
    "1000m": "1 000 м",
    "1500m": "1 500 м",
    "1mile": "1 миля (1 609 м)",
    "3000m": "3 000 м",
    "5000m": "5 000 м (5 км)",
    "10000m": "10 000 м (10 км)",
    "half_marathon": "Полумарафон (21.1 км)",
    "marathon": "Марафон (42.2 км)",
    "100km": "100 км",
    "24h": "Суточный бег (24 ч)",
}


MULTISPORT = frozenset({"triathlon", "duathlon", "aquathlon"})
TRIATHLON_LEGS_M = {
    "supersprint": (750, 20000, 5000),
    "sprint": (750, 20000, 5000),
    "olympic": (1500, 40000, 10000),
    "half": (1900, 90000, 21100),
    "full": (3800, 180000, 42200),
}


DUMMY_CLUBS_EXACT = {
    "нет",
    "лично",
    "индивидуально",
    "-",
    "—",
    "none",
    "null",
    "self",
    "individual",
    "",
}
DUMMY_CLUBS_SUBSTR = ("нет клуба", "no club", "без клуба")


def is_dummy_club(club: str | None) -> bool:
    """Проверяет, является ли значение клуба технической заглушкой (Нет клуба/No club, Лично и т.п.)."""
    if not club:
        return True
    s = club.strip().lower().replace("ё", "е")
    if s in DUMMY_CLUBS_EXACT:
        return True
    return any(k in s for k in DUMMY_CLUBS_SUBSTR)


def clean_club(club: str | None) -> str | None:
    """Возвращает очищенное название клуба или None, если это заглушка."""
    if is_dummy_club(club):
        return None
    return club.strip()


def normalize_term(term: str) -> str:
    """Нормализует строку поиска: нижний регистр, замена ё -> е, удаление спецсимволов."""
    if not term:
        return ""
    s = term.lower().replace("ё", "е")
    tokens = re.findall(r"[a-zа-я0-9]+", s)
    return " ".join(tokens)


def format_time(seconds: float | None) -> str:
    """Форматирует секунды в ЧЧ:ММ:СС или ММ:СС."""
    if seconds is None or seconds <= 0:
        return "-"
    total = round(seconds)
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def format_pace(time_s: float | None, dist_m: float | None) -> str:
    """Вычисляет средний темп (мин:сек / км)."""
    if not time_s or not dist_m or dist_m <= 0 or time_s <= 0:
        return "-"
    pace_s = time_s / (dist_m / 1000.0)
    m = int(pace_s // 60)
    s = round(pace_s % 60)
    if s >= 60:
        m += 1
        s = 0
    return f"{m:02d}:{s:02d} /км"


def get_pace_seconds(time_s: float | None, dist_m: float | None) -> float | None:
    """Возвращает темп в секундах на 1 км."""
    if not time_s or not dist_m or dist_m <= 0 or time_s <= 0:
        return None
    return time_s / (dist_m / 1000.0)


def has_whole_pace(sport: str | None, team_name: str | None = None) -> bool:
    """Средний темп по всей дистанции осмыслен только для моновидов; мультиспорт и эстафеты считаются по этапам."""
    return sport not in MULTISPORT and not team_name


def discipline_pace(
    sport: str | None, distance_name: str | None, distance_m: float | None, splits: list[Any] | None,
) -> DisciplinePace | None:
    """Темпы по этапам из сплитов и стандартных длин этапов класса дистанции; None для моновидов."""
    if sport not in MULTISPORT:
        return None
    legs = None
    if sport == "triathlon":
        distance_class = classify_triathlon(distance_name, distance_m / 1000 if distance_m else None)
        legs = TRIATHLON_LEGS_M.get(distance_class)
    times = {item["code"]: item.get("time_s") for item in splits or [] if isinstance(item, dict)}
    pace = DisciplinePace()
    if not legs:
        return pace
    swim_m, bike_m, run_m = legs
    if times.get("swim"):
        pace.swim_s_per_100m = times["swim"] / (swim_m / 100)
    if times.get("bike"):
        pace.bike_kmh = bike_m / 1000 / (times["bike"] / 3600)
    if times.get("run"):
        pace.run_s_per_km = times["run"] / (run_m / 1000)
    return pace


async def search_athletes(
    conn: AthletesWebRepository,
    last_name: str,
    birth_year: int | None = None,
    limit: int = 50,
) -> list[AthleteCandidate]:
    """
    Поиск спортсменов:
    - Регистронезависимо, замена е/ё.
    - Строгая фильтрация по году рождения.
    """
    norm = normalize_term(last_name)
    rows = await conn.search_candidates(norm, birth_year, limit) if norm else []

    return [
        AthleteCandidate(
            id=r["id"],
            display_name=r["display_name"],
            first_name=r["first_name"],
            last_name=r["last_name"],
            middle_name=r["middle_name"],
            birth_date=r["birth_date"],
            employee_status=r["employee_status"],
            is_hidden=r["is_hidden"],
            birth_year=r["birth_year"],
            gender=r["gender"],
            city=r["city"],
            region=r["region"],
            club=clean_club(r["club"]),
            excluded_at=r["excluded_at"],
            starts_count=r["starts_count"],
            results_count=r["results_count"],
        )
        for r in rows
    ]


async def get_athlete_by_id(
    conn: AthletesWebRepository, athlete_id: int
) -> AthleteCandidate | None:
    """Получает данные спортсмена по ID."""
    row = await conn.athlete(athlete_id)
    if not row:
        return None
    return AthleteCandidate(
        id=row["id"],
        display_name=row["display_name"],
        first_name=row["first_name"],
        last_name=row["last_name"],
        middle_name=row["middle_name"],
        birth_date=row["birth_date"],
        employee_status=row["employee_status"],
        is_hidden=row["is_hidden"],
        birth_year=row["birth_year"],
        gender=row["gender"],
        city=row["city"],
        region=row["region"],
        club=clean_club(row["club"]),
        excluded_at=row["excluded_at"],
        starts_count=row["starts_count"],
        results_count=row["results_count"],
    )


async def get_athlete_results(
    conn: AthletesWebRepository, athlete_id: int
) -> list[AthleteResultItem]:
    """Возвращает все результаты спортсмена (включая DNS, DNF, DSQ)."""
    rows = sorted(
        [*await conn.results(athlete_id), *await conn.relay_results(athlete_id)],
        key=lambda row: (row["event_date"] or "", row["result_id"]),
        reverse=True,
    )

    results = []
    for r in rows:
        status = r["status"]
        time_s = r["chip_time_s"] if r["chip_time_s"] is not None else r["gun_time_s"]
        dist_m = r["distance_m"]
        time_fmt = format_time(time_s)
        whole_pace = has_whole_pace(r["sport"], r.get("team_name"))
        pace_fmt = format_pace(time_s, dist_m) if whole_pace else "-"
        pl_abs = r["place_abs"]
        pl_gender = r["place_gender"]

        tot_fin = r["max_fin_place"]
        tot_part = r["race_total_count"] or r["race_participants_count"]
        results.append(
            AthleteResultItem(
                result_id=r["result_id"],
                event_id=r["event_id"],
                event_title=r["event_title"] or "Беговой старт",
                event_date=r["event_date"],
                source_name=r["source_name"],
                race_id=r["race_id"],
                distance_name=r["distance_name"] or "Дистанция",
                norm_distance=r["norm_distance"],
                distance_m=dist_m,
                place_abs=pl_abs,
                place_gender=pl_gender,
                place_age=r.get("place_age"),
                age_group=r.get("age_group"),
                total_finishers=tot_fin,
                total_participants=tot_part,
                chip_time_s=r["chip_time_s"],
                gun_time_s=r["gun_time_s"],
                time_formatted=time_fmt,
                pace_formatted=pace_fmt,
                status=status,
                bib=r["bib"],
                sport=r["sport"],
                splits=r.get("splits"),
                discipline_pace=discipline_pace(r["sport"], r["distance_name"], dist_m, r.get("splits")),
                team_name=r.get("team_name"),
                rating_points=r["rating_points"],
                rating_reason=r["rating_reason"],
                rating_breakdown=(
                    json.loads(r["rating_breakdown_json"])
                    if r["rating_breakdown_json"]
                    else None
                ),
            )
        )
    return results


async def get_sport_ratings(
    conn: AthletesWebRepository, athlete_id: int
) -> list[SportRatingTotal]:
    """Скользящие итоги спортсмена по видам спорта; для лыж добавляет строку очков Russialoppet."""
    rows = {r["sport"]: r for r in await conn.sport_ratings(athlete_id)}
    totals = []
    for sport in SPORT_ORDER:
        row = rows.get(sport)
        if row is None:
            continue
        total = SportRatingTotal(
            sport=sport,
            points=row["points"],
            rank=row["rank"],
            starts_count=row["starts_count"],
            best_points=row["best_points"],
            period_start=row["period_start"],
            period_end=row["period_end"],
        )
        if sport == "ski":
            season = ski_season_label(date.fromisoformat(str(row["period_end"])[:10]))
            rl_row = await conn.rl_points(athlete_id, season)
            if rl_row is not None:
                total.rl_points = float(rl_row["points"])
                total.rl_divisor = RL_DIVISOR
                total.rl_contribution = total.rl_points / RL_DIVISOR
        totals.append(total)
    return totals


PB_DISTANCE_ORDER = (
    "60m", "100m", "200m", "400m", "800m", "1000m", "1500m", "1mile", "3000m",
    "5000m", "10000m", "half_marathon", "marathon", "100km", "24h",
)


def personal_bests(
    results: list[AthleteResultItem],
    confirmed_ids: set[int],
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict[str, dict[str, Any]]:
    """Лучшее время по нормализованной дистанции: FIN, не эстафета, привязка confirmed, старт в периоде."""
    bests: dict[str, dict[str, Any]] = {}
    for res in results:
        nd = res.norm_distance
        if res.status != "FIN" or res.team_name or not nd or res.result_id not in confirmed_ids:
            continue
        start = res.event_date[:10] if res.event_date else None
        if (date_from or date_to) and not start:
            continue
        if (date_from and start < date_from.isoformat()) or (date_to and start > date_to.isoformat()):
            continue
        time_s = res.chip_time_s if res.chip_time_s is not None else res.gun_time_s
        if time_s is None or time_s <= 0:
            continue
        if nd not in bests or time_s < bests[nd]["time_s"]:
            bests[nd] = {
                "norm_distance": nd,
                "distance_title": DISTANCE_TITLES.get(nd, nd),
                "time_s": time_s,
                "time_formatted": format_time(time_s),
                "pace_formatted": res.pace_formatted,
                "event_title": res.event_title,
                "event_date": res.event_date,
            }
    return bests


async def get_athlete_summary(
    conn: AthletesWebRepository,
    athlete_id: int,
    date_from: date | None = None,
    date_to: date | None = None,
) -> AthleteSummaryResponse | None:
    """Формирует сводку по спортсмену: профиль, личные рекорды, динамику, рейтинг-заглушку."""
    athlete = await get_athlete_by_id(conn, athlete_id)
    if not athlete:
        return None

    results = await get_athlete_results(conn, athlete_id)

    confirmed_ids = await conn.confirmed_result_ids(athlete_id)
    pb_dict = personal_bests(results, confirmed_ids, date_from, date_to)

    sorted_pbs = [
        PersonalBestItem(**pb_dict[d]) for d in PB_DISTANCE_ORDER if d in pb_dict
    ] + [PersonalBestItem(**item) for d, item in pb_dict.items() if d not in PB_DISTANCE_ORDER]

    # Формирование точек динамики для графика (по возрастанию даты)
    dynamics: list[DynamicsPoint] = []
    sorted_by_date = sorted(
        [r for r in results if r.event_date and r.status == "FIN" and not r.team_name],
        key=lambda x: x.event_date or "",
    )
    for r in sorted_by_date:
        time_s = r.chip_time_s if r.chip_time_s is not None else r.gun_time_s
        if time_s and time_s > 0:
            whole_pace = has_whole_pace(r.sport)
            per_leg = r.discipline_pace or DisciplinePace()
            dynamics.append(
                DynamicsPoint(
                    date=r.event_date[:10] if r.event_date else "",
                    event_title=r.event_title,
                    norm_distance=r.norm_distance,
                    distance_name=r.distance_name,
                    time_s=time_s,
                    time_formatted=format_time(time_s),
                    pace_formatted=r.pace_formatted,
                    pace_s_per_km=get_pace_seconds(time_s, r.distance_m) if whole_pace else None,
                    swim_s_per_100m=per_leg.swim_s_per_100m,
                    bike_kmh=per_leg.bike_kmh,
                    run_s_per_km=per_leg.run_s_per_km,
                )
            )

    # Проверка наличия кэшированной оценки
    has_cache = await conn.cached_assessment_exists(athlete_id) is not None

    rating_row = await conn.published_rating(athlete_id)

    return AthleteSummaryResponse(
        athlete=athlete,
        total_starts=len(results),
        personal_bests=sorted_pbs,
        dynamics=dynamics,
        rating=RatingPlaceholder(
            status="counted" if rating_row else "no_data",
            message="Рейтинг за последние 365 дней"
            if rating_row
            else "Нет результатов в рейтинговом периоде",
            points=rating_row["points"] if rating_row else None,
            rank=rating_row["rank"] if rating_row else None,
            starts_count=rating_row["starts_count"] if rating_row else 0,
            period_start=rating_row["period_start"] if rating_row else None,
            period_end=rating_row["period_end"] if rating_row else None,
        ),
        sport_ratings=await get_sport_ratings(conn, athlete_id),
        has_cached_assessment=has_cache,
    )


class AthleteService:
    def __init__(self, web_repository, session_factory) -> None:
        self.web_repository = web_repository
        self.session_factory = session_factory

    async def search_candidates(self, last_name, birth_year=None, limit=50):
        return await search_athletes(self.web_repository, last_name, birth_year, limit)

    async def athlete(self, athlete_id):
        return await get_athlete_by_id(self.web_repository, athlete_id)

    async def results(self, athlete_id):
        return await get_athlete_results(self.web_repository, athlete_id)

    async def summary(self, athlete_id, date_from=None, date_to=None):
        return await get_athlete_summary(self.web_repository, athlete_id, date_from, date_to)

    async def assessment(self, athlete_id):
        from app.modules.analytics.assessment import get_or_generate_assessment

        if not await self.web_repository.athlete(athlete_id):
            from .exceptions import AthleteNotFound

            raise AthleteNotFound(f"Спортсмен {athlete_id} не найден")
        return await get_or_generate_assessment(
            self.web_repository, athlete_id, self.session_factory
        )
