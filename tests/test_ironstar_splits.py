import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.pipeline import ironstar
from app.pipeline.validation import validate_event

SAMPLE = json.loads((Path(__file__).parent / "fixtures" / "ironstar_splits.json").read_text(encoding="utf-8"))


def fetch(monkeypatch, individual=None, relay=None):
    individual = individual or SAMPLE["individual"]
    relay = relay or SAMPLE["relay"]
    event = {"id": "event", "code": "IronStarTest", "title": "IRONSTAR Test", "disciplineCode": "triathlon",
             "beginDate": "2026-10-03T00:00:00", "races": [
                 {"id": "ind", "name": "IRONSTAR 113 TEST", "disciplineCode": "triathlon", "isRelay": False,
                  "distance": 0},
                 {"id": "rel", "name": "IRONSTAR 113 ЭСТАФЕТА TEST", "disciplineCode": "triathlon-relay",
                  "isRelay": True, "distance": 113}]}

    def call(method, path, body):
        assert body["isStagesOn"] is True
        return {"totalCount": 1, "results": [relay]}

    client = SimpleNamespace(
        get_event=lambda _: event,
        race_options=lambda race_id: SAMPLE["individual_options" if race_id == "ind" else "relay_options"],
        _call=call, individual_results=lambda *args: ([individual], 1) if args[3] is True else None,
        s=SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(ironstar, "RRClient", lambda *_a, **_k: client)
    return ironstar.fetch_event("IronStarTest")


def test_individual_row_keeps_ordered_splits(monkeypatch):
    event = fetch(monkeypatch)
    validate_event(event)
    row = event["races"][0]["rows"][0]
    assert row["splits"] == [
        {"code": "swim", "time_s": 1450.0}, {"code": "t1", "time_s": 189.0}, {"code": "bike", "time_s": 7687.0},
        {"code": "t2", "time_s": 111.0}, {"code": "run", "time_s": 4795.0},
    ]
    assert event["races"][0]["race"]["name_raw"] == "IRONSTAR 113 TEST"


def test_relay_team_collects_members_with_legs_and_splits(monkeypatch):
    event = fetch(monkeypatch)
    validate_event(event)
    team = event["races"][1]["rows"][0]
    assert team["splits"] is None
    swimmer, cyclist, runner = team["members"]
    assert [m["legs"] for m in team["members"]] == [1, 1, 1]
    assert [s["code"] for s in swimmer["splits"]] == ["swim", "t1"]
    assert [s["code"] for s in cyclist["splits"]] == ["bike", "t2"]
    assert [s["code"] for s in runner["splits"]] == ["run"]
    assert swimmer["external_participant_id"] == "m1" and swimmer["gender"] == "M"
    assert swimmer["birth_year"] == 2026 - 39 and swimmer["club_raw"] is None


def test_two_person_relay_gives_one_member_two_legs(monkeypatch):
    relay = copy.deepcopy(SAMPLE["relay"])
    relay["participants"].pop()
    for stage in relay["stagesResults"]:
        if stage["participantId"] == "m3":
            stage["participantId"] = "m2"
    team = fetch(monkeypatch, relay=relay)["races"][1]["rows"][0]
    assert sorted(m["legs"] for m in team["members"]) == [1, 2]


def test_finished_team_with_invalid_legs_is_saved_without_members_and_noted(monkeypatch):
    relay = copy.deepcopy(SAMPLE["relay"])
    relay["stagesResults"] = relay["stagesResults"][:3]
    race = fetch(monkeypatch, relay=relay)["races"][1]
    assert "members" not in race["rows"][0]
    assert race["race"]["final_note"] == "Состав эстафеты не распознан у 1 команд"


def test_four_legs_per_member_relay_is_member_less(monkeypatch):
    relay = copy.deepcopy(SAMPLE["relay"])
    relay["stagesResults"] = relay["stagesResults"] * 4
    assert "members" not in fetch(monkeypatch, relay=relay)["races"][1]["rows"][0]


def test_duplicate_member_ids_do_not_reject_event(monkeypatch):
    relay = copy.deepcopy(SAMPLE["relay"])
    relay["participants"][1]["participantId"] = relay["participants"][0]["participantId"]
    assert "members" not in fetch(monkeypatch, relay=relay)["races"][1]["rows"][0]


def test_row_without_stage_results_has_no_splits(monkeypatch):
    individual = {**SAMPLE["individual"], "stageResults": []}
    assert fetch(monkeypatch, individual=individual)["races"][0]["rows"][0]["splits"] is None


@pytest.mark.asyncio
async def test_protocol_attaches_splits_and_members_to_team_rows():
    from app.modules.events.service import get_race_results

    class Repo:
        async def race(self, race_id):
            return {"distance_m": 113000}

        async def protocol(self, *args, **kwargs):
            return [{"result_id": 7, "athlete_id": None, "bib": None, "full_name_raw": "Команда 1", "visible": True,
                     "athlete_display_name": None, "gender": None, "age": None, "birth_year": None,
                     "club_raw": None, "place_abs": 1, "place_gender": None, "chip_time_s": 14000.0,
                     "gun_time_s": None, "status": "FIN", "official_time_s": None, "place_by": "chip",
                     "points": None, "splits": [{"code": "swim", "time_s": 1.0}]}]

        async def relay_members(self, race_id):
            return [{"result_id": 7, "legs": 1, "gender": "F", "birth_year": None, "athlete_id": None,
                     "full_name_raw": "Участник", "splits": [{"code": "run", "time_s": 5.0}]}]

    (item,) = await get_race_results(Repo(), 1, privileged=True)
    dumped = item.model_dump()
    assert dumped["full_name_raw"] == "Команда 1"
    assert dumped["splits"] == [{"code": "swim", "time_s": 1.0}]
    assert dumped["members"] == [{"full_name_raw": "Участник", "legs": 1, "gender": "F", "birth_year": None,
                                  "athlete_id": None, "splits": [{"code": "run", "time_s": 5.0}]}]


@pytest.mark.asyncio
async def test_team_without_visible_member_keeps_masked_name():
    from app.modules.events.service import get_race_results

    class Repo:
        async def race(self, race_id):
            return {"distance_m": 113000}

        async def protocol(self, *args, **kwargs):
            return [{"result_id": 7, "athlete_id": None, "bib": None, "full_name_raw": "Команда 1",
                     "visible": False, "athlete_display_name": None, "gender": None, "age": None,
                     "birth_year": None, "club_raw": None, "place_abs": 1, "place_gender": None,
                     "chip_time_s": 14000.0, "gun_time_s": None, "status": "FIN", "official_time_s": None,
                     "place_by": "chip", "points": None}]

        async def relay_members(self, race_id):
            return []

    (item,) = await get_race_results(Repo(), 1, privileged=True)
    assert item.full_name_raw == "Участник" and item.members is None
