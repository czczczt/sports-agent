"""Выбор кодов событий для наполнения стенда без сети и БД."""

from datetime import date

from scripts.inkubator_seed_data import IRONSTAR_TITLE, pick_codes

TODAY = date(2026, 12, 1)


def item(code, begin, discipline="triathlon", title="IRONSTAR TEST", end=None):
    return {"code": code, "beginDate": begin, "endDate": end, "disciplineCode": discipline, "title": title}


def test_ironstar_events_inside_window_newest_first():
    items = [
        item("old", "2025-10-03T09:00:00"),
        item("a", "2026-04-19T09:00:00"),
        item("b", "2026-10-02T09:00:00", end="2026-10-03T18:00:00"),
        item("future", "2027-01-10T09:00:00"),
        item("other-title", "2026-05-01T09:00:00", title="Кубок города"),
        item("run", "2026-05-02T09:00:00", discipline="run"),
        item("lookalike", "2026-05-03T09:00:00", title="IRONSTARS CUP"),
    ]

    assert pick_codes(items, "triathlon", 365, 20, TODAY, IRONSTAR_TITLE) == ["b", "a"]


def test_limit_applies_after_sorting():
    items = [item(f"e{day}", f"2026-11-{day:02d}T09:00:00", "run", "Забег") for day in (3, 9, 5)]

    assert pick_codes(items, "run", 30, 2, TODAY) == ["e9", "e5"]
