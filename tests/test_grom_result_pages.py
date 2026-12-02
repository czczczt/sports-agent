"""Страницы результатов grom.place всех видов: A (дисциплины), B (competitions/results), C (RaceResult API)."""
import html
import json
from datetime import date
from unittest.mock import Mock
from urllib.parse import quote

import pytest
import requests

from app.pipeline import grom
from app.pipeline.errors import PilotRejected
from app.pipeline.validation import validate_event
from parser_running.grom import GromConnector
from scripts.inkubator_seed_data import pick_grom_slugs

SITE = "https://grom.place"
CATALOG = f"{SITE}/?sort=past&page=1"
CATALOG_PAGE_2 = f"{SITE}/?sort=past&page=2"


def section(slug, title, when, category="run"):
    link = f'<a href="{SITE}/results/{slug}">Результаты</a>' if slug else "<span>Результаты пока не загружены</span>"
    return (f'<section data-series="s" data-category="{category}"><h2 class="competitions__title">{title}</h2>'
            f'<span class="competitions__date">{when}</span>{link}</section>')


def rows_attr(rows):
    return f'<race-results :initial-rows="{html.escape(json.dumps(rows))}"></race-results>'


def serve(monkeypatch, bodies):
    monkeypatch.setattr(grom, "sleep", lambda seconds: None)

    def get(self, target, **kwargs):
        if target not in bodies:
            return Mock(status_code=404, text="")
        body = bodies[target]
        return Mock(status_code=200, text=body if isinstance(body, str) else json.dumps(body))

    monkeypatch.setattr(requests.Session, "get", get)


def fetch(monkeypatch, bodies, code):
    serve(monkeypatch, bodies)
    parsed = grom.fetch_event(code)
    validate_event(parsed)
    return parsed


def column_row(bib, last, first, place, chip, **extra):
    return {"Bib": bib, "Lastname": last, "Firstname": first, "Finished": True, "Gender": "M",
            "ColumnName1": "Chip Time", "ColumnData1": chip,
            "ColumnName2": "Место среди всех/всего", "ColumnData2": f"{place}/3", **extra}


V4_COLUMNS = {"ColumnName1": "Swim", "ColumnData1": "00:10:20,7", "ColumnName2": "Место", "ColumnData2": 8,
              "ColumnName3": "Transition1", "ColumnData3": "00:01:23,3", "ColumnName4": "Место", "ColumnData4": 5,
              "ColumnName5": "Bike", "ColumnData5": "00:31:47,3", "ColumnName6": "Место", "ColumnData6": 1,
              "ColumnName7": "Transition2", "ColumnData7": "00:01:06,8", "ColumnName8": "Место", "ColumnData8": 1,
              "ColumnName9": "Run", "ColumnData9": "00:17:45,5", "ColumnName10": "Место", "ColumnData10": 6}


def v4_row(bib, last, first, rank, time, contest="Спринт", **extra):
    return {"AutoRank": rank, "Bib": bib, "Lastname": last, "Firstname": first, "Gender": "M",
            "DateOfBirth": "1989-11-08", "AgeGroup": "M35-39", "Time": time, "Contest.NameShort": contest,
            "Relay": "No", "Finished": True, **V4_COLUMNS, **extra}


def final_row(bib, last, first, rank_key, rank, finish, race="Спринт", **extra):
    return {rank_key: rank, "Bib": bib, "Lastname": last, "Firstname": first, "Category": "Male 40-44", "Sex": "M",
            "Year": 1984, "Swim": "00:10:53,8", "T1": "00:01:15,0", "Bike": "00:30:55,9", "T2": "00:00:58,3",
            "Run": "00:17:30,0", "Finish": finish, "Gun": finish, "RankGun": f"{rank}.", "Race": race, **extra}


def test_discipline_page_triathlon_with_splits_and_relay_flag(monkeypatch):
    slug = "tri-test-2025"
    event = (f"<title>Результаты по соревнованиюТест Три | grom.place</title><time>22 августа 2025</time>"
             f'<a href="{SITE}/results/{slug}/discipline/{quote("Спринт")}">Спринт</a>'
             f'<a href="{SITE}/results/{slug}/discipline/{quote("Спринт")}/winners">Победители</a>'
             f'<a href="{SITE}/results/{slug}/discipline/{quote("Эстафета")}">Эстафета</a>')
    sprint = [
        {**column_row(1, "Первов", "Иван", 1, "01:00:00", DateOfBirth="1990-05-17", Club="SBER Team"),
         **V4_COLUMNS},
        column_row(2, "Второв", "Пётр", 2, "01:05:00", DateOfBirth="1985-01-02", Club="Sber Team"),
        column_row(3, "Третьев", "Олег", 3, "01:10:00", Club="Sber Team"),
    ]
    relay = [{**column_row(10, "Команда", "Альфа", 1, "02:00:00"), "Relay": "Yes"}]
    bodies = {f"{SITE}/results/{slug}": event,
              f"{SITE}/results/{slug}/discipline/{quote('Спринт')}": rows_attr(sprint),
              f"{SITE}/results/{slug}/discipline/{quote('Эстафета')}": rows_attr(relay)}

    parsed = fetch(monkeypatch, bodies, slug)

    assert parsed["competition"]["sport"] == "triathlon"
    individual, team = parsed["races"]
    assert individual["race"]["race_type"] == "individual" and team["race"]["race_type"] == "relay"
    first, second, third = individual["rows"]
    assert first["birth_year"] == 1990 and third["birth_year"] is None
    assert [s["code"] for s in first["splits"]] == ["swim", "t1", "bike", "t2", "run"]
    assert first["splits"][0]["time_s"] == pytest.approx(620.7)
    assert {first["club_raw"], second["club_raw"], third["club_raw"]} == {"Sber Team"}


def test_competition_results_pages_use_catalog_title_and_page_title_for_races(monkeypatch):
    slug, base = "osen-test-2025", f"{SITE}/competitions/osen-test/results"
    event = (f"<title>Осень — Результаты — grom.place</title>"
             f'<a href="{base}/404">Результаты</a><a href="{base}/404/winners">Победители</a>'
             f'<a href="{base}/405">Результаты</a><a href="{base}/405/winners">Победители</a>'
             f'<a href="{base}/winners">Победители</a><a href="{base}/search">Поиск</a>')
    ten = [column_row(1, "Первова", "Анна", 1, "40:00", Gender="F", Club="Sber Team", DateOfBirth="1991"),
           column_row(2, "Второва", "Мария", 2, "41:00", Gender="F", DateOfBirth="1992")]
    mass = [column_row(5, "Пятов", "Глеб", 1, "20:00", Gender="M", Club="Бег")]
    bodies = {f"{SITE}/results/{slug}": event, CATALOG: section(None, "Без результатов", "1 мая 2025")
              + section("other", "Другой", "2 мая 2025") + section(slug, "Осенний тест &amp; Ко", "5 сентября 2025"),
              f"{base}/404": "<title>Результаты 10 км | Осень | grom.place</title>" + rows_attr(ten),
              f"{base}/405": "<title>Результаты 5 к | Осень | grom.place</title>" + rows_attr(mass)}

    parsed = fetch(monkeypatch, bodies, slug)

    assert parsed["competition"]["title"] == "Осенний тест & Ко"
    assert parsed["competition"]["date_begin"] == "2025-09-05"
    ten_race, mass_race = parsed["races"]
    assert (ten_race["race"]["external_id"], ten_race["race"]["name_raw"]) == ("404", "10 км")
    assert ten_race["race"]["distance_km"] == 10 and mass_race["race"]["distance_km"] == 5
    assert ten_race["race"]["url"] == f"{base}/404"
    assert [r["birth_year"] for r in ten_race["rows"]] == [1991, 1992]
    assert mass_race["race"]["sport"] == "run"


def test_protocol_without_overall_places_keeps_finishers(monkeypatch):
    slug, base = "relay-test-2025", f"{SITE}/competitions/relay-test/results"
    event = f'<title>Эстафета — Результаты — grom.place</title><a href="{base}/409">Результаты</a>'
    team = {"Bib": 80, "Club": "Sber Team", "Time": "1:06:05,78", "Relay": "Yes", "Gender": "M", "Finished": True,
            "GenderRank": 1, "OverallRank": "", "AgeGroupRank": "", "Lastname": "Команда", "Firstname": "Один",
            "Contest.NameShort": "Эстафета", "ColumnName1": "Lap1", "ColumnData1": "0:12:44,14"}
    absent = {**team, "Bib": 81, "Time": None, "Finished": False, "Lastname": "Команда", "Firstname": "Два"}
    bodies = {f"{SITE}/results/{slug}": event, CATALOG: section(slug, "Тестовая эстафета", "10 октября 2025"),
              f"{base}/409": "<title>Результаты эстафета (5х4,2 км) | Т | grom.place</title>"
              + rows_attr([team, absent])}

    parsed = fetch(monkeypatch, bodies, slug)

    item, = parsed["races"]
    assert item["race"]["race_type"] == "relay" and item["race"]["distance_km"] is None
    assert [(r["status"], r["place_abs"]) for r in item["rows"]] == [("FIN", None), ("DNS", None)]


def test_raceresult_v4_uses_only_results_stream(monkeypatch):
    slug, base = "tri-v4-2025", "https://api.raceresult.com/410403"
    config = (f"var API_BASE = '{base}';\nvar URLS = {{\n    live:    API_BASE + '/LIVEKEY',\n"
              f"    results: API_BASE + '/RESKEY',\n    team:    API_BASE + '/TEAMKEY'\n}};\n"
              f"var SPECIALS = [{{ slug: 'special1', url: API_BASE + '/SPECKEY' }}];")
    team = {**v4_row(50, "Команда", "Бета", 1, "02:00:00,0", "Эстафета"), "Relay": "Yes", "Gender": "A"}
    dnf = {**v4_row(3, "Сошёл", "Иван", "DNF", None), "Finished": False, "ColumnData9": None}
    results = [v4_row(1, "Первов", "Иван", 1, "01:00:00,5", Club="SBER Team"),
               v4_row(2, "Второв", "Пётр", 2, "01:01:00,0", Club="Sber Team"), dnf, team]
    bodies = {f"{SITE}/results/{slug}": '<title>Тест — Результаты — grom.place</title>'
              '<script src="/assets/x/js/config.js"></script>', f"{SITE}/assets/x/js/config.js": config,
              f"{base}/RESKEY": results, CATALOG: section(slug, "Тест Три II этап", "12 июля 2025", "triathlon")}

    parsed = fetch(monkeypatch, bodies, slug)

    races = {item["race"]["name_raw"]: item for item in parsed["races"]}
    assert set(races) == {"Спринт", "Эстафета"}
    assert races["Эстафета"]["race"]["race_type"] == "relay"
    assert {i["race"]["sport"] for i in races.values()} == {"triathlon"}
    first, second, absent = races["Спринт"]["rows"]
    assert first["birth_year"] == 1989 and first["place_abs"] == 1 and first["chip_time_s"] == pytest.approx(3600.5)
    assert first["club_raw"] == second["club_raw"]
    assert [s["code"] for s in first["splits"]] == ["swim", "t1", "bike", "t2", "run"]
    assert (absent["status"], absent["place_abs"]) == ("DNF", None)
    assert races["Спринт"]["race"]["url"] == f"{SITE}/results/{slug}"


def test_raceresult_final_streams_from_config_js(monkeypatch):
    slug, base = "tri-final-2025", "https://api.raceresult.com/405441"
    config = (f"var API_BASE = '{base}';\nvar DISCIPLINES = {{\n sprint: {{ urls: {{\n"
              f"  final:          API_BASE + '/KEYA',\n  live:           API_BASE + '/LIVEA',\n"
              f"  ageGroupAwards: API_BASE + '/AWARDA' }} }},\n uor: {{ urls: {{\n"
              f"  final:          API_BASE + '/KEYB',\n  live:           API_BASE + '/LIVEB' }} }}\n}};\n"
              f"var RATINGS = {{ upper: {{ url: API_BASE + '/RATING' }} }};")
    rows = [
        final_row(1, "Первов", "Иван", "AutoRank", 1, "01:01:33,0", Club="SBER Team"),
        final_row(2, "Второв", "Пётр", "AutoRank", 2, "01:02:24,1", Club="Sber Team"),
        final_row(3, "Внезачётов", "Олег", "AutoRank", "", "01:03:00,0"),
        {**final_row(4, "Сошёл", "Иван", "AutoRank", "", ""), "T1": "", "Bike": "", "T2": "", "Run": ""},
    ]
    other = [final_row(9, "Девятова", "Анна", "AutoRank", 1, "01:00:10,0", "Спринт. УОР", Sex="F")]
    bodies = {f"{SITE}/results/{slug}": '<title>Тест — Результаты — grom.place</title>'
              '<script src="/assets/x/js/config.js"></script>', f"{SITE}/assets/x/js/config.js": config,
              f"{base}/KEYA": rows, f"{base}/KEYB": other,
              CATALOG: section(slug, "Тест Три I этап", "13 июня 2025", "triathlon")}

    parsed = fetch(monkeypatch, bodies, slug)

    sprint, uor = parsed["races"]
    assert uor["race"]["name_raw"] == "Спринт. УОР" and len(uor["rows"]) == 1
    first, second, outside, dnf = sprint["rows"]
    assert (first["birth_year"], second["birth_year"]) == (1984, 1984)
    assert (first["place_abs"], second["place_abs"]) == (1, 2)
    assert [s["code"] for s in first["splits"]] == ["swim", "t1", "bike", "t2", "run"]
    assert (outside["status"], outside["place_abs"]) == ("NC", None)
    assert dnf["status"] == "DNF" and dnf["gender"] == "M"
    assert first["club_raw"] == second["club_raw"] and first["age_group"] == "Male 40-44"
    assert first["gender"] == "M" and uor["rows"][0]["gender"] == "F"


def test_raceresult_final_streams_from_discipline_subpages_with_year_only_birth(monkeypatch):
    slug, base = "bmt-test-2025", "https://api.raceresult.com/401930"
    home = (f'<title>Тест — Результаты — grom.place</title><a href="{SITE}/results/{slug}/half#final">Результаты</a>'
            f'<a href="{SITE}/results/{slug}/half#live">Live</a><a href="{SITE}/results/{slug}/upper">Лига</a>'
            f'<a href="{SITE}/results/{slug}/half-relay#final">Результаты</a>')
    sub = "<script>var cfg = {{ final: '{base}/{key}', live: '{base}/L{key}' }};</script>"
    rows = [final_row(11, "Первова", "Анна", "OverallRank", 1, "04:49:12,7", "Полужелезная", Sex="F", Year=1997)]
    team = [{**final_row(1025, "Команда", "Три", "OverallRank", 1, "02:08:26,9", "Полужелезная. Эстафета"),
             "Sex": "A", "Category": ""}]
    bodies = {f"{SITE}/results/{slug}": home,
              f"{SITE}/results/{slug}/half": sub.format(base=base, key="HALF"),
              f"{SITE}/results/{slug}/half-relay": sub.format(base=base, key="RELAY"),
              f"{base}/HALF": rows, f"{base}/RELAY": team,
              CATALOG: section(slug, "Тест Московский", "30 мая 2025", "triathlon")}

    parsed = fetch(monkeypatch, bodies, slug)

    half, relay = parsed["races"]
    assert half["rows"][0]["birth_year"] == 1997 and half["rows"][0]["place_abs"] == 1
    assert half["race"]["race_type"] == "individual" and half["race"]["sport"] == "triathlon"
    assert relay["rows"][0]["gender"] is None and relay["race"]["name_raw"] == "Полужелезная. Эстафета"
    assert relay["race"]["race_type"] == "relay"


def test_ski_event_detected_from_catalog_category(monkeypatch):
    slug, base = "lyzhnya-test-2025", f"{SITE}/competitions/lyzhnya/results"
    event = f'<title>Лыжня — Результаты — grom.place</title><a href="{base}/300">30 км</a>'
    bodies = {f"{SITE}/results/{slug}": event, CATALOG: section(slug, "Лыжня Теста", "1 февраля 2025", "skis"),
              f"{base}/300": "<title>Результаты 30 км | Л | grom.place</title>" + rows_attr([column_row(1, "Лыжников", "Саша", 1, "01:30:00")])}

    parsed = fetch(monkeypatch, bodies, slug)

    assert parsed["competition"]["sport"] == "ski"
    assert parsed["races"][0]["race"]["distance_km"] == 30


def test_page_without_results_is_rejected_cleanly(monkeypatch):
    slug = "empty-2025"
    serve(monkeypatch, {f"{SITE}/results/{slug}": "<title>Пусто — Результаты — grom.place</title>"
                        "<p>Результаты пока не загружены</p>"})
    with pytest.raises(PilotRejected, match="no historical protocols"):
        grom.fetch_event(slug)


def test_missing_results_page_is_rejected_cleanly(monkeypatch):
    serve(monkeypatch, {})
    with pytest.raises(PilotRejected, match="not found"):
        grom.fetch_event("nothing-2025")


def test_title_missing_in_catalog_is_rejected(monkeypatch):
    slug, base = "lost-2025", f"{SITE}/competitions/lost/results"
    serve(monkeypatch, {f"{SITE}/results/{slug}": f'<title>Lost — Результаты — grom.place</title><a href="{base}/1">5 км</a>',
                        CATALOG: section("other", "Другой", "2 мая 2025"), CATALOG_PAGE_2: "",
                        f"{base}/1": rows_attr([column_row(1, "А", "Б", 1, "20:00")])})
    with pytest.raises(PilotRejected, match="no historical protocols"):
        grom.fetch_event(slug)


def test_mixed_relay_and_individual_rows_are_rejected(monkeypatch):
    slug = "mixed-2025"
    event = (f"<title>Результаты по соревнованиюСмесь | grom.place</title><time>1 мая 2025</time>"
             f'<a href="{SITE}/results/{slug}/discipline/5">5</a>')
    rows = [column_row(1, "А", "Б", 1, "20:00"), {**column_row(2, "В", "Г", 2, "21:00"), "Relay": "Yes"}]
    serve(monkeypatch, {f"{SITE}/results/{slug}": event, f"{SITE}/results/{slug}/discipline/5": rows_attr(rows)})
    with pytest.raises(PilotRejected, match="Invalid or incomplete"):
        grom.fetch_event(slug)


def test_catalog_competitions_carry_title_date_and_skip_unpublished():
    pages = {CATALOG: section(None, "Без", "1 мая 2025") + section("a", "Старт А", "2 июня 2025"), CATALOG_PAGE_2: ""}
    connector = GromConnector(get=lambda source, url: pages[url])

    found = connector.competitions(5)

    assert [(c["code"], c["title"], c["date_begin"]) for c in found] == [("a", "Старт А", "2025-06-02")]


def test_pick_grom_slugs_window_newest_first_and_past_only():
    today = date(2025, 12, 1)
    entries = [
        {"slug": "new", "date_begin": "2025-11-20"}, {"slug": "mid", "date_begin": "2025-06-01"},
        {"slug": "old", "date_begin": "2024-01-01"}, {"slug": "today", "date_begin": "2025-12-01"},
        {"slug": None, "date_begin": "2025-10-01"}, {"slug": "undated", "date_begin": None},
        {"slug": "new", "date_begin": "2025-11-20"},
    ]
    assert pick_grom_slugs(entries, 365, 10, today) == ["new", "mid"]
    assert pick_grom_slugs(entries, 365, 1, today) == ["new"]
