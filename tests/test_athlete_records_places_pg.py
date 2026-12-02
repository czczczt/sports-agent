"""Личные рекорды (только confirmed, период) и три среза места из web_result (PostgreSQL)."""

from types import SimpleNamespace

import psycopg

from app.modules.athletes.service import personal_bests


def _result(result_id, time_s, event_date="2026-05-01", status="FIN", team_name=None, norm="10k"):
    return SimpleNamespace(
        result_id=result_id,
        status=status,
        team_name=team_name,
        norm_distance=norm,
        chip_time_s=time_s,
        gun_time_s=None,
        event_date=event_date,
        event_title="Старт",
        pace_formatted="05:00 /км",
    )


def test_personal_bests_pick_fastest_confirmed_finish():
    results = [_result(1, 3000), _result(2, 2900), _result(3, 2800, status="DNF"), _result(4, 2700, team_name="Т")]
    best = personal_bests(results, {1, 2, 3, 4})
    assert best["10k"]["time_s"] == 2900
    assert best["10k"]["time_formatted"] == "48:20"


def test_personal_bests_skip_unconfirmed_and_missing_time():
    results = [_result(1, 3000), _result(2, 2900), _result(3, None)]
    assert personal_bests(results, {1, 3})["10k"]["time_s"] == 3000
    assert personal_bests(results, set()) == {}


def test_personal_bests_period_is_inclusive():
    from datetime import date

    results = [_result(1, 3000, "2026-01-10"), _result(2, 2900, "2026-03-10"), _result(3, 2800, "2026-06-10")]
    ids = {1, 2, 3}
    assert personal_bests(results, ids, date(2026, 1, 10), date(2026, 3, 10))["10k"]["time_s"] == 2900
    assert personal_bests(results, ids, date(2026, 3, 11), None)["10k"]["time_s"] == 2800
    assert personal_bests(results, ids, None, date(2026, 1, 9)) == {}


def _second_event(url):
    with psycopg.connect(url) as con:
        con.execute(
            "INSERT INTO competition(id, source_id, external_id, code, name, date_begin, date_end, location,"
            " sport_type, fetched_at) VALUES (2, 1, 'e2', 'e2', 'Spring', '2026-05-01', '2026-05-01', 'City',"
            " 'run', now())"
        )
        con.execute(
            "INSERT INTO race(id, competition_id, external_id, name, distance_km_raw, distance_m, distance_type,"
            " race_type, place_by, is_final_protocol, total_count)"
            " VALUES (2, 2, 'r2', '10 km', 10, 10000, '10k', 'individual', 'chip', true, 1)"
        )
        con.execute(
            "INSERT INTO result(id, race_id, full_name_raw, gender, birth_year, status, position, chip_time_s)"
            " VALUES (20, 2, 'Фёдоров Иван', 'M', 1990, 'FIN', 1, 2300)"
        )
        con.execute("INSERT INTO result_athlete(result_id, athlete_id) VALUES (20, 1)")


def _pbs(client, headers, query=""):
    res = client.get(f"/api/athletes/1/summary{query}", headers=headers)
    assert res.status_code == 200, res.text
    return {pb["norm_distance"]: pb for pb in res.json()["personal_bests"]}


def test_summary_records_only_confirmed_links(client, imported_url, session_headers):
    headers = session_headers("user")
    assert _pbs(client, headers) == {}
    with psycopg.connect(imported_url) as con:
        con.execute("UPDATE result_athlete SET status='confirmed' WHERE result_id=1")
    assert _pbs(client, headers)["10k"]["time_s"] == 2400


def test_summary_records_respect_period(client, imported_url, session_headers):
    _second_event(imported_url)
    with psycopg.connect(imported_url) as con:
        con.execute("UPDATE result_athlete SET status='confirmed'")
    headers = session_headers("user")
    assert _pbs(client, headers)["10k"]["time_s"] == 2300
    assert _pbs(client, headers, "?date_from=2026-06-01")["10k"]["time_s"] == 2400
    assert _pbs(client, headers, "?date_to=2026-05-31")["10k"]["time_s"] == 2300
    assert _pbs(client, headers, "?date_from=2026-11-02") == {}
    assert client.get("/api/athletes/1/summary?date_from=2026-06-01&date_to=2026-05-01", headers=headers).status_code == 422


def test_athlete_results_and_protocol_expose_three_places(client, imported_url, session_headers):
    with psycopg.connect(imported_url) as con:
        con.execute(
            "UPDATE result SET position_gender=1, position_age_group=4, age_group='М40' WHERE id=1"
        )
        con.execute("UPDATE result SET age_group=NULL, position_age_group=NULL WHERE id=2")
    headers = session_headers("user")
    mine = client.get("/api/athletes/1/results", headers=headers).json()[0]
    assert (mine["place_abs"], mine["place_gender"], mine["place_age"], mine["age_group"]) == (1, 1, 4, "М40")
    protocol = client.get("/api/races/1/results", headers=headers).json()
    by_id = {row["result_id"]: row for row in protocol}
    assert (by_id[1]["place_gender"], by_id[1]["place_age"], by_id[1]["age_group"]) == (1, 4, "М40")
    assert by_id[2]["place_age"] is None and by_id[2]["age_group"] is None
    assert by_id[3]["place_gender"] == 2 and by_id[3]["place_age"] is None
