"""iron-star.com (Nuxt + GraphQL): фестиваль из событий-дистанций, клубы из списка участников по номеру."""

from datetime import date
from unittest.mock import Mock

import pytest
import requests

from app.pipeline import ironstarsite
from app.pipeline.errors import PilotRejected
from app.pipeline.validation import validate_event
from parser_running.normalize import is_sber_club
from scripts.inkubator_seed_data import pick_irs_codes

TODAY = date(2026, 12, 2)
TRI = [{"type": "swim", "length": 1.93, "measure": "km"}, {"type": "bike", "length": 90, "measure": "km"},
       {"type": "run", "length": 21.1, "measure": "km"}]
INDOOR = [{"type": "swim", "length": 10, "measure": "min"}, {"type": "bike", "length": 25, "measure": "min"},
          {"type": "run", "length": 20, "measure": "min"}]


def listing(slug, title, day, city="Сириус (Сочи)"):
    return {"id": 1, "title": title, "url": f"/results/{slug}", "date": f"2026-10-{day:02d}T10:00:00+03:00", "city": city}


def stages(swim=1450000):
    return [{"time": swim, "stage": "swim", "distance": 1.93}, {"time": 189000, "stage": "t1"},
            {"time": 7687000, "stage": "bike", "distance": 91.3}, {"time": 111000, "stage": "t2"},
            {"time": 4795000, "stage": "run", "distance": 21.1}]


def item(rid, number, name, place, ms, status="Q", category="M40-44", gender="M"):
    return {"id": rid, "status": status, "name": name, "number": number, "gender": gender, "category": category,
            "rank": {"abs": place, "gender": place, "category": 1}, "result": ms,
            "result_data": stages() if ms else []}


def relay_item(rid, name, place, ms):
    legs = [("Калина Андрей", "swim"), ("Калина Андрей", "t1"), ("Холин Олег", "bike"), ("Холин Олег", "t2"),
            ("Залавцев Иван", "run")]
    return {"id": rid, "status": "Q", "name": name, "number": "0876", "gender": None, "category": "Relay.Male",
            "rank": {"abs": place, "gender": None, "category": 1}, "result": ms,
            "result_data": [{"time": 1000 * (i + 1) * 60, "stage": stage, "participant": who}
                            for i, (who, stage) in enumerate(legs)]}


class Site:
    def __init__(self):
        self.events = [listing("ironstar-113-sirius-2026", "IRONSTAR 113 СИРИУС 2026", 3),
                       listing("swimstar-1k-sirius-2026", "SWIMSTAR 1K СИРИУС 2026", 2),
                       listing("indoor-sirius-2026", "INDOOR СИРИУС 2026", 3)]
        self.details = {
            "ironstar-113-sirius-2026": {"id": 1, "title": "IRONSTAR 113 СИРИУС 2026", "url": "/results/ironstar-113-sirius-2026",
                                          "result": 813, "distance": {"length": TRI, "total": {"length": [113, None]}},
                                          "offers": [{"id": 10, "type": "individual"}, {"id": 11, "type": "relay"}]},
            "swimstar-1k-sirius-2026": {"id": 2, "title": "SWIMSTAR 1K", "url": "/results/swimstar-1k-sirius-2026", "result": 5,
                                         "distance": {"length": [{"type": "swim", "length": 1, "measure": "km"}]},
                                         "offers": [{"id": 20, "type": "individual"}]},
            "indoor-sirius-2026": {"id": 3, "title": "INDOOR", "url": "/results/indoor-sirius-2026", "result": 7,
                                    "distance": {"length": INDOOR, "total": None},
                                    "offers": [{"id": 30, "type": "individual"}]},
        }
        self.participants = {"ironstar-113-sirius-2026": [
            {"id": 10, "type": "individual", "users": [
                {"id": 1, "team": "Sberbank Triathlon Team", "number": "0001", "members": []},
                {"id": 2, "team": "IronSber Moscow", "number": "0002", "members": []},
                {"id": 3, "team": "Другой клуб", "number": "0003", "members": []},
                {"id": 4, "team": None, "number": "0004", "members": []}]},
            {"id": 11, "type": "relay", "users": [
                {"id": 9, "team": "Эстафетный клуб", "number": None,
                 "members": [{"name": "Андрей", "last_name": "Калина", "gender": "M"}]}]}]}
        self.results = {
            10: [item(101, "0001", "Первов Иван (elite)", 1, 14232000), item(102, "0002", "Второв Пётр", 2, 14300000),
                 item(103, "0003", "Третьев Олег", 3, 14400000), item(104, "0004", "Четвёртов Лев", 4, 14500000),
                 item(105, "0005", "Пятов Глеб", None, None, status="DNS")],
            11: [relay_item(201, "Команда Альфа", 1, 13974000)],
            20: [item(301, "0100", "Пловцов Иван", 1, 1000000)],
            30: [item(401, "0200", "Крутов Иван", 1, 23.13)],
        }
        self.queries = []

    def post(self, url, json=None, **kwargs):
        query, variables = json["query"], json["variables"]
        self.queries.append(query)
        if query == ironstarsite.EVENTS_QUERY:
            data = {"events": {"items": self.events, "pagination": {"total": len(self.events), "limit": 100, "page": 1}}}
        elif query == ironstarsite.DETAIL_QUERY:
            data = {"event": self.details[variables["id"]]}
        elif query == ironstarsite.PARTICIPANTS_QUERY:
            data = {"items": self.participants.get(variables["id"], [])}
        else:
            data = {"results": {"items": self.results[variables["id"]]}}
        return Mock(status_code=200, **{"json.return_value": {"data": data}})


@pytest.fixture
def site(monkeypatch):
    fake = Site()
    monkeypatch.setattr(ironstarsite, "sleep", lambda seconds: None)
    monkeypatch.setattr(requests.Session, "post", lambda self, url, **kw: fake.post(url, **kw))
    return fake


def test_festival_groups_close_events_of_one_city_and_names_it_like_the_rr_source(site):
    events = site.events + [listing("starkids-minsk-2026", "STARKIDS МИНСК 2026", 3, "Минск"),
                            listing("ironstar-113-zavidovo-2026", "IRONSTAR 113 ЗАВИДОВО 2026", 25, "Завидово")]

    festivals = {f["code"]: f for f in ironstarsite.group_festivals(events, TODAY)}

    assert set(festivals) == {"sirius-20261002", "minsk-20261003", "zavidovo-20261025"}
    sirius = festivals["sirius-20261002"]
    assert sirius["title"] == "IRONSTAR СИРИУС 2026" and len(sirius["events"]) == 3
    assert festivals["minsk-20261003"]["title"] == "STARKIDS МИНСК 2026"


def test_future_and_unpublished_events_are_not_festivals():
    events = [listing("a", "IRONSTAR 113 А 2026", 3), {**listing("b", "X", 3), "url": "http://t.iron-star.com/x"}]

    assert [f["events"][0]["url"] for f in ironstarsite.group_festivals(events, date(2026, 10, 3))] == []
    assert len(ironstarsite.group_festivals(events, TODAY)) == 1


def test_fetch_event_links_clubs_by_number_and_keeps_splits_and_relay(site):
    event = ironstarsite.fetch_event("sirius-20261002")
    validate_event(event)

    assert event["competition"]["title"] == "IRONSTAR СИРИУС 2026"
    assert event["competition"]["date_begin"] == "2026-10-02" and event["competition"]["sport"] == "triathlon"
    individual, relay = event["races"]
    assert individual["race"]["race_type"] == "individual" and relay["race"]["race_type"] == "relay"
    assert individual["race"]["name_raw"] == "IRONSTAR 113 СИРИУС 2026" and individual["race"]["distance_km"] == 113
    first, second, third, fourth, absent = individual["rows"]
    assert [r["club_raw"] for r in (first, second, third, fourth)] == [
        "Sberbank Triathlon Team", "IronSber Moscow", "Другой клуб", None]
    assert first["full_name_raw"] == "Первов Иван" and first["birth_year"] is None and first["bib"] == 1
    assert first["chip_time_s"] == 14232 and first["place_abs"] == 1
    assert [s["code"] for s in first["splits"]] == ["swim", "t1", "bike", "t2", "run"]
    assert first["splits"][0]["time_s"] == 1450
    assert (absent["status"], absent["place_abs"], absent["chip_time_s"]) == ("DNS", None, None)
    team, = relay["rows"]
    assert [m["full_name_raw"] for m in team["members"]] == ["Калина Андрей", "Холин Олег", "Залавцев Иван"]
    assert sum(m["legs"] for m in team["members"]) == 3 and team["members"][0]["gender"] == "M"


def test_non_triathlon_and_time_based_indoor_events_are_skipped(site):
    event = ironstarsite.fetch_event("sirius-20261002")

    assert {item["race"]["name_raw"] for item in event["races"]} == {
        "IRONSTAR 113 СИРИУС 2026", "IRONSTAR 113 СИРИУС 2026 ЭСТАФЕТА"}


@pytest.mark.parametrize("club", ["Sberbank Triathlon Team", "IronSber Moscow", "СберКоты"])
def test_site_sber_clubs_match_production_patterns(club):
    assert is_sber_club(club)


@pytest.mark.parametrize("club", ["Айсберг", "Sovcombank Triathlon Team", "Преодолей себя"])
def test_non_sber_clubs_do_not_match(club):
    assert not is_sber_club(club)


def test_festival_without_published_triathlons_is_rejected(site):
    site.details["ironstar-113-sirius-2026"]["result"] = 0

    with pytest.raises(PilotRejected, match="No final"):
        ironstarsite.fetch_event("sirius-20261002")


def test_unknown_code_is_rejected(site):
    with pytest.raises(PilotRejected, match="no published results"):
        ironstarsite.fetch_event("moskva-20260101")
    with pytest.raises(PilotRejected, match="Invalid"):
        ironstarsite.fetch_event("Bad Code")


def test_seed_picks_festivals_in_window_newest_first_past_only():
    festivals = [{"code": "a", "date_begin": date(2026, 8, 1), "date_end": date(2026, 8, 2)},
                 {"code": "b", "date_begin": date(2026, 10, 1), "date_end": date(2026, 10, 3)},
                 {"code": "old", "date_begin": date(2024, 1, 1), "date_end": date(2024, 1, 2)},
                 {"code": "today", "date_begin": date(2026, 12, 2), "date_end": date(2026, 12, 2)}]

    assert pick_irs_codes(festivals, 365, 10, TODAY) == ["b", "a"]
    assert pick_irs_codes(festivals, 365, 1, TODAY) == ["b"]
