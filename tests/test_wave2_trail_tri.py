"""Verify public TopList pagination and TriStats division consistency offline."""
import json

import pytest
import requests

from app.pipeline import toplist, tristats
from app.pipeline.errors import PilotRejected
from app.pipeline.validation import validate_event
from parser_running import rr_platform


def response(payload, status=200):
    result = requests.Response()
    result.status_code = status
    result._content = json.dumps(payload).encode()
    return result


@pytest.mark.parametrize("incomplete", [False, True])
def test_toplist_keeps_reference_points_and_unknown_elevation(monkeypatch, incomplete):
    distances = [
        {"id": 10, "length": 6, "climb": 50, "resultsCount": None},
        {"id": 11, "length": 24, "climb": 1400, "resultsCount": 1},
        {"id": 12, "length": 15, "climb": 0, "resultsCount": 2},
    ]

    def external(self, url, **kwargs):
        if url.endswith("/race/7"):
            return response({
                "id": 7, "kindOfSport": {"id": 10}, "name": "Trail",
                "beginDate": "2025-05-01", "resultsCount": 3, "distances": distances,
            })
        distance = int(url.rsplit("/", 1)[1])
        assert kwargs["params"] == {"from": 0, "length": 50, "sort": "position"}
        rows = [{
            "id": distance, "raceId": 7, "raceDistanceId": distance, "resultStatus": {"name": "-"},
            "raceResult": "02:30:00", "resultType": "time", "position": 1,
            "rating": 42.5 if distance == 11 else None,
            "athlete": {"surname": "Test", "name": "Runner", "gender": {"id": 1}},
        }]
        if distance == 12:
            rows.append({
                "id": 13, "raceId": 7, "raceDistanceId": 12,
                "resultStatus": {"id": 0, "name": "-"}, "raceResult": None, "resultType": None,
                "position": None, "groupPlace": None, "rating": None,
            })
        return response({"from": 0, "length": 50, "total": len(rows),
                         "competition": [] if incomplete and distance == 12 else rows})

    monkeypatch.setattr(requests.Session, "get", external)
    monkeypatch.setattr(toplist, "sleep", lambda _: None)
    if incomplete:
        with pytest.raises(PilotRejected, match="pagination"):
            toplist.fetch_event("7")
        return

    event = toplist.fetch_event("7")
    validate_event(event)
    assert [item["race"]["elevation_gain_m"] for item in event["races"]] == [1400, None]
    assert [item["rows"][0]["toplist_points"] for item in event["races"]] == [42.5, None]
    assert [item["race"]["total_count"] for item in event["races"]] == [1, 1]
    assert "1" in event["races"][1]["race"]["final_note"]


@pytest.fixture
def sirius_protocol(monkeypatch):
    path = "/ironstar/sirius/half/2026"
    rows = [
        {"ResultId": 1, "Sex": "M", "Division": "M35-39", "DivisionUrl": "/m35", "Racer": "Test 1",
         "Names": ["Swim", "Финиш"], "Times": ["00:30:00", "05:15:00"], "SexRank": 1, "DivisionRank": 1},
        {"ResultId": 2, "Sex": "F", "Division": "F35-39", "DivisionUrl": "/f35", "Racer": "Test 2",
         "Names": ["Swim", "Финиш"], "Times": ["00:33:00", "05:25:00"], "SexRank": 1, "DivisionRank": 1},
    ]
    timing = [
        {"participantId": "p1", "fullName": "Test 1", "status": 0, "gender": 0, "genderAgeNominationName": "М 35-39",
         "individualResult": "05:15:00"},
        {"participantId": "p2", "fullName": "Test 2", "status": 0, "gender": 1, "genderAgeNominationName": "Ж 35-39",
         "individualResult": "05:25:00"},
    ]
    race = {"RaceId": 233684, "Date": "2026-10-03", "RaceUrl": path, "RaceName": "Sirius Half",
            "RacerCount": 2, "FemaleCount": 1}
    groups = {"/m35": 1, "/f35": 1}
    options = {"isFinalProtocol": True, "disciplineCode": "triathlon"}

    def external(self, method, url, **kwargs):
        if url == "https://tristats.ru/api/rus/race" + path:
            return response(race)
        if url == "https://tristats.ru/api/result" + path:
            return response(rows)
        if url.startswith("https://tristats.ru/api/division" + path):
            division = url.removeprefix("https://tristats.ru/api/division" + path)
            group = next(row["Division"] for row in rows if row["DivisionUrl"] == division)
            return response({"RaceUrl": path, "DivisionUrl": division, "DivisionName": group,
                             "RacerCount": groups[division]})
        if url == "https://results.russiarunning.com/api/results/options/get":
            assert method == "GET"
            assert kwargs["params"]["RaceId"] == "a7baec6a-38b3-49a1-bbc3-b4ccfb8758a1"
            return response(options)
        if url == "https://results.russiarunning.com/api/results/individual/get":
            assert method == "POST"
            assert kwargs["json"]["eventId"] == "36adf935-2105-48de-ae71-249fb5d180ba"
            assert kwargs["json"]["raceId"] == "a7baec6a-38b3-49a1-bbc3-b4ccfb8758a1"
            return response({"totalCount": len(timing), "results": timing})
        raise AssertionError(url)

    monkeypatch.setattr(requests.Session, "request", external)
    monkeypatch.setattr(tristats, "sleep", lambda _: None)
    monkeypatch.setattr(rr_platform, "pace_request", lambda *args: None)
    return race, rows, groups, options, timing


def test_tristats_verifies_each_division_in_its_own_group(sirius_protocol):
    event = tristats.fetch_event("ironstar__sirius__half__2026")
    validate_event(event)
    race = event["races"][0]
    assert race["race"]["distance_class"] == "half"
    assert [(row["age_group"], row["place_age_group"]) for row in race["rows"]] == [("M35-39", 1), ("F35-39", 1)]


def test_tristats_rejects_an_incomplete_division(sirius_protocol):
    _, _, groups, _, _ = sirius_protocol
    groups["/f35"] = 2
    with pytest.raises(PilotRejected, match="division protocol"):
        tristats.fetch_event("ironstar__sirius__half__2026")


@pytest.mark.parametrize("marker", [None, False, 1])
def test_tristats_rejects_missing_or_nonfinal_timekeeper_protocol(sirius_protocol, marker):
    _, _, _, options, _ = sirius_protocol
    options.pop("isFinalProtocol")
    if marker is not None:
        options["isFinalProtocol"] = marker
    with pytest.raises(PilotRejected, match="finality is unconfirmed"):
        tristats.fetch_event("ironstar__sirius__half__2026")


def test_tristats_reports_access_failure_at_the_source(monkeypatch):
    monkeypatch.setattr(requests.Session, "get", lambda self, *a, **kw: response({}, 403))
    with pytest.raises(requests.HTTPError) as error:
        tristats.fetch_event("ironstar__sirius__half__2025")
    assert error.value.response.status_code == 403


def test_tristats_rejects_a_date_that_differs_from_the_organizer(monkeypatch):
    def external(self, url, **kwargs):
        assert url == "https://tristats.ru/api/rus/race/ironstar/sirius/half/2026"
        return response({
            "RaceId": 233684, "Date": "2026-10-04", "RaceUrl": "/ironstar/sirius/half/2026",
            "RaceName": "Sirius Half", "RacerCount": 510, "FemaleCount": 71,
        })

    monkeypatch.setattr(requests.Session, "get", external)
    monkeypatch.setattr(tristats, "sleep", lambda _: None)
    with pytest.raises(PilotRejected, match="date differs from the organizer"):
        tristats.fetch_event("ironstar__sirius__half__2026")


def test_tristats_rejects_a_finishers_only_protocol_when_timekeeper_lists_dns(sirius_protocol):
    _, _, _, _, timing = sirius_protocol
    timing.append({"participantId": "p3", "fullName": "Test 3", "status": 3, "gender": 1, "genderAgeNominationName": "Ж 35-39"})

    with pytest.raises(PilotRejected, match="status counts differ"):
        tristats.fetch_event("ironstar__sirius__half__2026")


@pytest.mark.parametrize(
    "field, value", [("genderAgeNominationName", "Ж 40-44"), ("individualResult", "05:25:01")],
)
def test_tristats_rejects_category_or_time_mismatches_in_a_final_protocol(sirius_protocol, field, value):
    _, _, _, _, timing = sirius_protocol
    timing[1][field] = value

    with pytest.raises(PilotRejected, match="participants, categories, or times differ"):
        tristats.fetch_event("ironstar__sirius__half__2026")


def test_tristats_preserves_a_confirmed_non_finisher_status(sirius_protocol):
    race, rows, groups, _, timing = sirius_protocol
    rows.append({**rows[1], "ResultId": 3, "Racer": "Test 3", "Times": [None, "DNS"]})
    timing.append({"participantId": "p3", "fullName": "Test 3", "status": 3, "gender": 1, "genderAgeNominationName": "Ж 35-39"})
    race.update(RacerCount=3, FemaleCount=2)
    groups["/f35"] = 2

    event = tristats.fetch_event("ironstar__sirius__half__2026")
    validate_event(event)
    protocol = event["races"][0]
    assert protocol["race"]["is_final"] is True
    assert protocol["race"]["total_count"] == 3
    assert [row["status"] for row in protocol["rows"]] == ["FIN", "FIN", "DNS"]
    assert protocol["rows"][-1]["official_time_s"] is None


def test_tristats_does_not_reuse_reference_for_another_race_id(sirius_protocol):
    race, _, _, _, _ = sirius_protocol
    race["RaceId"] = 125

    with pytest.raises(PilotRejected, match="no verified official reference"):
        tristats.fetch_event("ironstar__sirius__half__2026")


def test_tristats_rejects_times_reassigned_between_athletes_in_the_same_group(sirius_protocol):
    race, rows, groups, _, timing = sirius_protocol
    rows.append({**rows[1], "ResultId": 3, "Racer": "Test 3", "Times": ["00:33:00", "05:29:00"],
                 "SexRank": 2, "DivisionRank": 2})
    timing.append({**timing[1], "participantId": "p3", "individualResult": "05:29:00"})
    timing[1]["fullName"] = "Test 3"
    race.update(RacerCount=3, FemaleCount=2)
    groups["/f35"] = 2

    with pytest.raises(PilotRejected, match="participants, categories, or times differ"):
        tristats.fetch_event("ironstar__sirius__half__2026")


def test_tristats_rejects_missing_athlete_identity(sirius_protocol):
    _, rows, _, _, _ = sirius_protocol
    rows[0]["Racer"] = "  "

    with pytest.raises(PilotRejected, match="Missing athlete name"):
        tristats.fetch_event("ironstar__sirius__half__2026")


def test_tristats_normalizes_case_yo_and_whitespace_when_comparing_names(sirius_protocol):
    _, rows, _, _, timing = sirius_protocol
    rows[0]["Racer"] = "Елкин Семен"
    timing[0]["fullName"] = "  Ёлкин   Семён "

    event = tristats.fetch_event("ironstar__sirius__half__2026")
    validate_event(event)


def test_tristats_stops_before_another_timekeeper_request_after_the_deadline(sirius_protocol, monkeypatch):
    clock = [0]
    monkeypatch.setattr(tristats, "monotonic", lambda: clock[0])
    monkeypatch.setattr(rr_platform, "monotonic", lambda: clock[0])
    external = requests.Session.request

    def expire_during_options(self, method, url, **kwargs):
        result = external(self, method, url, **kwargs)
        if url.endswith("/f35"):
            clock[0] = 126
        if url.endswith("/results/options/get"):
            assert kwargs["timeout"].total == 24
            clock[0] = 151
        elif url.endswith("/results/individual/get"):
            pytest.fail("Timekeeper results requested after collection deadline")
        return result

    monkeypatch.setattr(requests.Session, "request", expire_during_options)
    with pytest.raises(requests.Timeout, match="collection timed out"):
        tristats.fetch_event("ironstar__sirius__half__2026")
