"""Допустимые ключи и значения системных настроек (SPEC v1.3 §9.6, §10)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

ValueType = Literal["integer", "number", "string"]

SettingKey = Literal["top_n_verify", "match_threshold", "match_review_threshold", "raw_ttl_days", "match_window_days", "rating_period"]

RATING_PERIOD_CHOICES: tuple[str, ...] = ("rolling", "calendar_year", "ski_season")


@dataclass(frozen=True)
class SettingSpec:
    value_type: ValueType
    default: Any
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple[str, ...] | None = None


SETTING_SPECS: dict[str, SettingSpec] = {
    "top_n_verify": SettingSpec("integer", 10, minimum=1, maximum=100),
    "match_threshold": SettingSpec("number", 0.90, minimum=0, maximum=1),
    "match_review_threshold": SettingSpec("number", 0.75, minimum=0, maximum=1),
    "raw_ttl_days": SettingSpec("integer", 90, minimum=1, maximum=3650),
    "match_window_days": SettingSpec("integer", 30, minimum=0, maximum=365),
    "rating_period": SettingSpec("string", "rolling", choices=RATING_PERIOD_CHOICES),
}


def validate_setting_value(key: str, value: Any) -> Any:
    """Проверяет значение по спецификации ключа и возвращает его; иначе ValueError."""
    spec = SETTING_SPECS.get(key)
    if spec is None:
        raise ValueError(f"Неизвестная настройка: {key}")
    if spec.value_type == "string":
        if not isinstance(value, str) or value not in (spec.choices or ()):
            raise ValueError(f"{key}: допустимые значения {', '.join(spec.choices or ())}")
        return value
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"{key}: ожидается число")
    if spec.value_type == "integer" and not isinstance(value, int):
        raise ValueError(f"{key}: ожидается целое число")
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError(f"{key}: ожидается конечное число")
    if spec.minimum is not None and value < spec.minimum or spec.maximum is not None and value > spec.maximum:
        raise ValueError(f"{key}: значение должно быть в диапазоне {spec.minimum:g}..{spec.maximum:g}")
    return value
