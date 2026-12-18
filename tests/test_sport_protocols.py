from datetime import date

import pytest

from app.pipeline.errors import PilotRejected
from app.pipeline.validation import validate_event


def protocol():
    return {
        "competition": {"external_id": "sprint", "title": "Sprint", "date_begin": date.today().isoformat(),
                        "sport": "ski", "code": "sprint", "url": "https://example.org/sprint"},
        "races": [{
            "race": {"external_id": "10", "name_raw": "Sprint 10", "sport": "ski",
                     "race_type": "individual", "source_discipline": "ski-biathlon",
                     "distance_km": 10, "place_by": "official", "is_final": True},
            "rows": [
                {"external_participant_id": str(i), "status": "FIN", "gender": "M",
                 "place_abs": i, "place_gender": i, "official_time_s": 1200 + i,
                 "chip_time_s": None, "gun_time_s": None, "full_name_raw": f"Athlete {i}"}
                for i in range(1, 11)
            ],
        }],
    }


@pytest.mark.parametrize("place", [0, -1, 11, 1, 3, 1.5])
def test_biathlon_rejects_inconsistent_place_within_gender(place):
    event = protocol()
    event["races"][0]["rows"][1]["place_gender"] = place
    with pytest.raises(PilotRejected, match="place_gender"):
        validate_event(event)


def test_published_biathlon_scores_official_gender_order(pilot_client, migrated_url, monkeypatch):
    import asyncio

    import psycopg

    from app.pipeline import pilot, sources

    event = protocol()
    rows = event["races"][0]["rows"]
    for row in rows:
        row["place_gender"] = None
        row["place_abs"] += 1
    rows.append(dict(rows[0], external_participant_id="woman", full_name_raw="First Woman",
                     gender="F", place_abs=1, official_time_s=1100))
    rows.append(dict(rows[0], external_participant_id="out", full_name_raw="Out Man",
                     status="DNF", place_abs=None, official_time_s=None))
    rows[1].update(shooting=[0, 1], misses_total=1, ski_time_s=1102)
    monkeypatch.setattr(pilot, "DATABASE_URL", migrated_url)
    monkeypatch.setattr(sources, "fetch_event", lambda source, code: event)
    assert pilot_client.post("/api/auth/login", json={"username": "admin", "password": "admin"}).is_success
    response = pilot_client.post("/api/v1/runs", json={
        "kind": "collect", "source": "pionercup", "event_code": "sprint",
    })
    assert response.status_code == 202, response.text
    result = asyncio.run(pilot.collect_event(response.json()["run_id"]))
    assert result["status"] == "succeeded", result
    with psycopg.connect(migrated_url) as conn:
        assert conn.execute("""
            SELECT points, breakdown_json::jsonb->>'time_kind'
            FROM result JOIN rating_score ON result_id=result.id WHERE external_participant_id='2'
        """).fetchone() == (90, "official")
        assert conn.execute("""
            SELECT shooting, misses_total, ski_time_s, official_time_s, chip_time_s, gun_time_s
            FROM result WHERE external_participant_id='2'
        """).fetchone() == ([0, 1], 1, 1102, 1202, None, None)


@pytest.mark.parametrize(("sport", "race_patch", "row_patch", "reason"), [
    ("trail", {"distance_km": None}, {}, "distance"),
    ("trail", {"elevation_gain_m": -1}, {}, "elevation"),
    ("trail", {"elevation_gain_m": float("inf")}, {}, "elevation"),
    ("trail", {}, {"place_abs": 0}, "place_abs"),
    ("ski", {}, {"place_abs": 12}, "place_abs"),
    ("ski", {}, {"official_time_s": None, "gun_time_s": 1201}, "official_time_s"),
    ("ski", {}, {"members": [{"full_name_raw": "Leg One"}]}, "relay"),
    ("ski", {}, {"shooting": [1, 0], "misses_total": 2}, "shooting"),
    ("ski", {"race_type": "relay"}, {"place_gender": -1}, "place_gender"),
    ("run", {}, {}, "ski-biathlon"),
])
def test_sport_protocol_rejects_bad_data(sport, race_patch, row_patch, reason):
    event = protocol()
    item = event["races"][0]
    item["race"].update(sport=sport, **race_patch)
    if sport == "trail":
        item["race"].pop("source_discipline")
    item["rows"][0].update(row_patch)
    with pytest.raises(PilotRejected, match=reason):
        validate_event(event)


@pytest.mark.parametrize("elevation", [None, 0, 500])
def test_trail_accepts_positive_nonstandard_distance(elevation):
    event = protocol()
    race = event["races"][0]["race"]
    race.update(sport="trail", source_discipline="trail", distance_km=10.372, elevation_gain_m=elevation)
    validate_event(event)
