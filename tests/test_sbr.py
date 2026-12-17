from datetime import datetime
from pathlib import Path

import pytest
import requests

from app.pipeline.catalogs import discover_public_catalog
from app.pipeline.errors import PilotRejected
from app.pipeline.sources import fetch_event
from app.pipeline.validation import validate_event

BASE = "https://biathlonrus.com"
CARD = "/sorevnovaniya/races/2722914/"
PDF = "/upload/iblock/aee/2tw4dx2md3k1s203q2d0837rzl1s1a91/20251129_M_Sprint_RS.pdf"


@pytest.fixture
def pages(monkeypatch):
    responses = {
        BASE + "/sorevnovaniya/rossiyskie/all/2025-2026/": f"""
        <a href="{CARD}">Спринт 10 км Мужчины</a>
        <div>Мужчины</div><div>29 Ноя 2025, 09:00 UTC+3 (Moscow)</div>
        <a href="/sorevnovaniya/races/2722915/">Эстафета - ОТМЕНА</a>
        <div>29 Ноя 2025, 09:00 UTC+3 (Moscow)</div>""",
    }

    def get(self, url, **kwargs):
        response = requests.Response()
        response.status_code = 200
        data = responses[url]
        response._content = data.encode() if isinstance(data, str) else data
        response._content_consumed = True
        return response

    monkeypatch.setattr(requests.Session, "get", get)
    return responses


def test_sbr_discovers_races_by_date_without_codes(pages):
    codes, _ = discover_public_catalog("sbr", datetime(2025, 11, 28), datetime(2025, 11, 29), None)
    assert codes == ["2722914"]


def test_sbr_year_from_season(pages):
    url = next(iter(pages))
    pages[url] = pages[url].replace("29 Ноя 2025,", "29 Янв,")
    assert discover_public_catalog("sbr", datetime(2026, 1, 29), datetime(2026, 1, 29), None)[0] == ["2722914"]


def test_sbr_full_month(pages):
    url = next(iter(pages))
    pages[url] = pages[url].replace("29 Ноя", "26 Июль")
    assert discover_public_catalog("sbr", datetime(2025, 7, 26), datetime(2025, 8, 26), None)[0] == ["2722914"]


def test_sbr_official_times_and_statuses(pages):
    pages[BASE + CARD] = f"""
    <h1>Спринт 10 км Мужчины, Мужчины (29 Ноября 2025, 09:00)</h1>
    <a href="/upload/start.pdf">Стартовый протокол</a>
    <a href="{PDF}">Итоговый протокол</a>"""
    pages[BASE + PDF] = Path("tests/fixtures/sbr_sprint.pdf").read_bytes()
    event = fetch_event("sbr", "2722914")
    validate_event(event)
    assert event["competition"]["date_begin"] == "2025-11-29"
    item, = event["races"]
    assert item["race"]["source_discipline"] == "ski-biathlon"
    assert item["race"]["distance_km"] == 10
    rows = item["rows"]
    assert len(rows) == 100
    assert rows[0]["official_time_s"] == 1618.4
    assert rows[2]["shooting"] == [0, 1]
    assert rows[2]["official_time_s"] == 1641
    assert rows[91]["place_gender"] == 92
    assert [r["status"] for r in rows[92:]] == ["DNF"] + ["DNS"] * 7
    assert all(r["official_time_s"] is None for r in rows[92:])


def test_sbr_rejects_another_races_pdf(pages):
    pages[BASE + CARD] = f"""
    <h1>Спринт 10 км Мужчины, Мужчины (30 Ноя 2025, 09:00)</h1>
    <a href="{PDF}">Итоговый протокол</a>"""
    pages[BASE + PDF] = Path("tests/fixtures/sbr_sprint.pdf").read_bytes()
    with pytest.raises(PilotRejected, match="дат"):
        fetch_event("sbr", "2722914")


def test_sbr_does_not_substitute_cup_standings(pages):
    pages[BASE + CARD] = f'<a href="{PDF}">Итоговый протокол Альфа-Банк Кубка России</a>'
    with pytest.raises(PilotRejected, match="дождитесь"):
        fetch_event("sbr", "2722914")


def test_dnf_preserves_only_verified_shooting():
    from parser_biathlon.parse_protocol import parse_pages

    race = parse_pages([["Не финишировали", "10 ПЕРВЫЙ Иван МОС 01.01.2000 МС 2 2",
                         "11 ВТОРОЙ Иван МОС 01.01.2000 КМС 0"]], "1", "", "")
    first, second = race.results
    assert (first.shooting, first.misses_total, first.time_s) == ([2], 2, None)
    assert second.shooting == []


def test_invalid_clock_rejected_before_conversion():
    from parser_biathlon.parse_protocol import to_seconds

    for value in ("26:75.0", "1:65:00"):
        with pytest.raises(ValueError, match="время"):
            to_seconds(value)
