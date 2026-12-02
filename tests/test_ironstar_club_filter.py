"""IRONSTAR: клуб Сбера, найденный фильтром clubCode площадки (E35), попадает в строки полного протокола."""

from types import SimpleNamespace

from app.pipeline import ironstar
from app.pipeline.validation import validate_event


def person(pid, name, club=None, position=1):
    return {"participantId": pid, "fullName": name, "gender": 0, "status": 0, "position": position,
            "individualGenderPosition": position, "genderAgeNominationName": "M 30-34",
            "individualGenderAgePosition": position, "individualResult": f"02:0{position}:00",
            "stageResults": [], **({"raceClub": club} if club else {})}


def fetch(monkeypatch, race_clubs, by_club, protocol):
    calls = []
    event = {"id": "event", "code": "IronStarTest", "title": "IRONSTAR Test", "disciplineCode": "triathlon",
             "beginDate": "2026-10-03T00:00:00", "races": [
                 {"id": "r1", "name": "Olympic", "disciplineCode": "triathlon", "isRelay": False, "distance": 51.5,
                  "filters": {"raceClubs": race_clubs}}]}

    def individual_results(event_id, race_id, club_code=None, stages=False):
        calls.append(club_code)
        if club_code is None:
            return protocol, len(protocol)
        return by_club[club_code], len(by_club[club_code])

    client = SimpleNamespace(
        get_event=lambda _: event, race_options=lambda _: {"isFinalProtocol": True},
        individual_results=individual_results, s=SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(ironstar, "RRClient", lambda *_a, **_k: client)
    parsed = ironstar.fetch_event("IronStarTest")
    validate_event(parsed)
    return parsed["races"][0]["rows"], calls


def test_sber_club_found_only_via_filter_marks_row(monkeypatch):
    protocol = [person("a", "Антон Тестов", position=1), person("b", "Борис Тестов", "Другой клуб", 2)]
    rows, calls = fetch(monkeypatch, [{"code": "sber_team", "title": "SBER Team"}, {"code": "x", "title": "Другой клуб"}],
                        {"sber_team": [person("a", "Антон Тестов")]}, protocol)

    assert calls == [None, "sber_team"]
    first, second = rows
    assert (first["club_raw"], first["club_source"]) == ("SBER Team", "filter")
    assert (second["club_raw"], second["club_source"]) == ("Другой клуб", "protocol")


def test_row_present_in_protocol_and_filter_is_not_duplicated_or_overwritten(monkeypatch):
    protocol = [person("a", "Антон Тестов", "Sber Team", 1), person("b", "Борис Тестов", None, 2)]
    rows, _ = fetch(monkeypatch, [{"code": "sber_team", "title": "SBER Team"}],
                    {"sber_team": [person("a", "Антон Тестов", "Sber Team"), person("zzz", "Чужой Тестов")]}, protocol)

    assert [r["external_participant_id"] for r in rows] == ["a", "b"]
    assert (rows[0]["club_raw"], rows[0]["club_source"]) == ("Sber Team", "protocol")
    assert rows[1]["club_raw"] is None


def test_no_sber_club_in_race_list_keeps_single_protocol_request(monkeypatch):
    protocol = [person("a", "Антон Тестов", position=1)]
    rows, calls = fetch(monkeypatch, [{"code": "ice", "title": "Айсберг"}], {}, protocol)

    assert calls == [None]
    assert rows[0]["club_raw"] is None
