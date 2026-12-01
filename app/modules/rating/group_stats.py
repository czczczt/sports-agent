"""Лидер, медиана и размер группы результатов для формул SPEC v1.3 §9.3-9.4."""
from __future__ import annotations

import statistics
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

AGE_GROUP_SPORTS = frozenset({"triathlon", "trail"})

GroupKey = tuple[Any, Any, str | None]


def normalize_age_group(value: Any) -> str | None:
    return " ".join(str(value or "").split()).casefold() or None


def build_group_stats(
    rows: Iterable[tuple[Any, Any, Any, Any, Any, Any]],
) -> dict[GroupKey, dict[str, Any]]:
    """rows: (race_id, gender, age_group, status, duplicate_of, time_s); ключ (race_id, пол, возрастная группа | None)."""
    groups: dict[GroupKey, dict[str, Any]] = defaultdict(lambda: {"count": 0, "times": []})
    for race_id, gender, age_group, status, duplicate_of, time_s in rows:
        if status != "FIN" or duplicate_of is not None:
            continue
        keys: list[GroupKey] = [(race_id, gender, None)]
        age = normalize_age_group(age_group)
        if age:
            keys.append((race_id, gender, age))
        for key in keys:
            groups[key]["count"] += 1
            if isinstance(time_s, (int, float)) and time_s > 0:
                groups[key]["times"].append(float(time_s))
    for stats in groups.values():
        times = stats["times"]
        stats["leader_time_s"] = min(times) if times else None
        stats["median_time_s"] = statistics.median(times) if times else None
        stats["group_size"] = len(times)
    return dict(groups)


def pick_group_stats(
    stats: dict[GroupKey, dict[str, Any]], sport: str, race_id: Any, gender: Any, age_group: Any,
    relay: bool = False,
) -> tuple[str, dict[str, Any]]:
    """Подпись группы и её статистика: возраст+пол для триатлона/трейла при наличии группы, иначе пол; эстафета — тип команды."""
    age = normalize_age_group(age_group) if sport in AGE_GROUP_SPORTS and not relay else None
    label = (gender or "mix") if relay else (f"{gender}" if age is None else f"{gender}/{age}")
    return label, stats.get((race_id, gender, age), {})
