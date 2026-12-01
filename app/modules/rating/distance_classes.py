"""Допустимые классы дистанций по видам спорта для ручной правки старта."""

from __future__ import annotations

from typing import Literal

from app.modules.rating.calculators.triathlon import TRIATHLON_RMAX

RunDistanceClass = Literal[
    "60m",
    "100m",
    "200m",
    "400m",
    "800m",
    "1000m",
    "1500m",
    "1mile",
    "3000m",
    "5000m",
    "10000m",
    "half_marathon",
    "marathon",
    "100km",
    "24h",
]
TriathlonDistanceClass = Literal["full", "half", "olympic", "sprint", "supersprint", "indoor"]
DistanceClass = RunDistanceClass | TriathlonDistanceClass

CLASSES_BY_SPORT: dict[str, frozenset[str]] = {
    "run": frozenset(RunDistanceClass.__args__),
    "triathlon": frozenset(TRIATHLON_RMAX),
    "ski": frozenset(),
    "biathlon": frozenset(),
    "trail": frozenset(),
}
ALL_CLASSES: frozenset[str] = frozenset().union(*CLASSES_BY_SPORT.values())


def validate_class_for_sport(sport: str | None, distance_class: str | None) -> None:
    """Бросает ValueError, если класс не применим к виду спорта; None (снятие зачёта) допустим всегда."""
    if distance_class is None:
        return
    allowed = CLASSES_BY_SPORT.get((sport or "run").lower(), frozenset())
    if distance_class not in allowed:
        hint = ", ".join(sorted(allowed)) if allowed else "для этого вида спорта классов нет"
        raise ValueError(f"Класс {distance_class!r} не подходит для вида спорта {sport or 'run'!r}: {hint}")
