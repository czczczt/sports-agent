from __future__ import annotations

import re
from datetime import date

_SKI_SEASON = re.compile(r"^ski_(\d{4})_(\d{2})$")
_CALENDAR_YEAR = re.compile(r"^\d{4}$")
MIN_YEAR = 2000
_MAX_YEAR = 2100


def ski_season_label(day: date) -> str:
    """Лыжный сезон 1 июля - 30 июня в виде '2025/26' (SPEC v1.3 §9.6)."""
    start = day.year if day.month >= 7 else day.year - 1
    return f"{start}/{(start + 1) % 100:02d}"


def birth_year_range(age_from: int | None, age_to: int | None, reference_year: int) -> tuple[int | None, int | None]:
    """Диапазон годов рождения (min, max) для возраста от/до на конец года reference_year."""
    return (
        None if age_to is None else reference_year - age_to,
        None if age_from is None else reference_year - age_from,
    )


def matches_age(birth_year: int | None, age_from: int | None, age_to: int | None, reference_year: int) -> bool:
    """Попадает ли год рождения в возраст от/до; без года рождения — нет."""
    if birth_year is None:
        return False
    year_min, year_max = birth_year_range(age_from, age_to, reference_year)
    return (year_min is None or birth_year >= year_min) and (year_max is None or birth_year <= year_max)


def resolve_period(period: str | None, sport: str) -> tuple[date, date] | None:
    """None для rolling; иначе границы архивного периода: год (run/triathlon/trail) или ski_YYYY_YY (ski)."""
    key = (period or "rolling").strip().lower()
    if key == "rolling":
        return None
    if _CALENDAR_YEAR.match(key):
        if sport == "ski":
            raise ValueError("Для лыж период задаётся сезоном ski_YYYY_YY")
        year = int(key)
        if not MIN_YEAR <= year <= _MAX_YEAR:
            raise ValueError(f"Год вне диапазона: {key}")
        return date(year, 1, 1), date(year, 12, 31)
    season = _SKI_SEASON.match(key)
    if season:
        if sport != "ski":
            raise ValueError("Лыжный сезон доступен только для лыж")
        year = int(season.group(1))
        if not MIN_YEAR <= year <= _MAX_YEAR or int(season.group(2)) != (year + 1) % 100:
            raise ValueError(f"Некорректный лыжный сезон: {key}")
        return date(year, 11, 1), date(year + 1, 5, 30)
    raise ValueError(f"Неизвестный период: {period}")
