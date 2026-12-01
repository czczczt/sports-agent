from __future__ import annotations

import re
from datetime import date

AGE_GROUPS: dict[str, tuple[int, int | None]] = {
    "18-29": (18, 29),
    "30-39": (30, 39),
    "40-49": (40, 49),
    "50-59": (50, 59),
    "60+": (60, None),
}

_SKI_SEASON = re.compile(r"^ski_(\d{4})_(\d{2})$")
_CALENDAR_YEAR = re.compile(r"^\d{4}$")
_MIN_YEAR = 2000
_MAX_YEAR = 2100


def ski_season_label(day: date) -> str:
    """Лыжный сезон 1 июля - 30 июня в виде '2025/26' (SPEC v1.3 §9.6)."""
    start = day.year if day.month >= 7 else day.year - 1
    return f"{start}/{(start + 1) % 100:02d}"


def normalize_age_group(value: str | None) -> str | None:
    """Приводит age_group к ключу AGE_GROUPS; '60 ' из '60+' в URL читается как '60+'."""
    if value is None or not value.strip():
        return None
    key = value.replace(" ", "+")
    if key not in AGE_GROUPS:
        raise ValueError(f"Неизвестная возрастная группа: {value}")
    return key


def birth_year_bounds(age_group: str, reference_year: int) -> tuple[int | None, int]:
    """Диапазон годов рождения (min, max) для группы на конец года reference_year."""
    low, high = AGE_GROUPS[age_group]
    return (None if high is None else reference_year - high, reference_year - low)


def matches_age_group(birth_year: int | None, age_group: str, reference_year: int) -> bool:
    """Попадает ли год рождения в возрастную группу; без года рождения — нет."""
    if birth_year is None:
        return False
    year_min, year_max = birth_year_bounds(age_group, reference_year)
    return (year_min is None or birth_year >= year_min) and birth_year <= year_max


def resolve_period(period: str | None, sport: str) -> tuple[date, date] | None:
    """None для rolling; иначе границы архивного периода: год (run/triathlon/trail) или ski_YYYY_YY (ski)."""
    key = (period or "rolling").strip().lower()
    if key == "rolling":
        return None
    if _CALENDAR_YEAR.match(key):
        if sport == "ski":
            raise ValueError("Для лыж период задаётся сезоном ski_YYYY_YY")
        year = int(key)
        if not _MIN_YEAR <= year <= _MAX_YEAR:
            raise ValueError(f"Год вне диапазона: {key}")
        return date(year, 1, 1), date(year, 12, 31)
    season = _SKI_SEASON.match(key)
    if season:
        if sport != "ski":
            raise ValueError("Лыжный сезон доступен только для лыж")
        year = int(season.group(1))
        if not _MIN_YEAR <= year <= _MAX_YEAR or int(season.group(2)) != (year + 1) % 100:
            raise ValueError(f"Некорректный лыжный сезон: {key}")
        return date(year, 11, 1), date(year + 1, 5, 30)
    raise ValueError(f"Неизвестный период: {period}")
