"""P12: ручной класс дистанции переживает повторный сбор (PostgreSQL; без TEST_POSTGRES_ADMIN_URL пропускается)."""

import copy

import psycopg
import pytest

from app.pipeline.collection_repository import save_event
from parser_running.distance_classification import classify, clear_manual_class, set_manual_class


def make_event(race_name="Дистанция 5 км", distance_km=5, source_class="5000m"):
    return {
        "competition": {
            "external_id": "ev1", "title": "Событие", "sport": "run", "date_begin": "2026-10-03",
            "url": "https://example.test/ev1",
        },
        "races": [{
            "race": {
                "external_id": "r1", "name_raw": race_name, "distance_km": distance_km, "sport": "run",
                "race_type": "individual", "is_final": True, "place_by": "gun", "total_count": 1,
                "distance_class": source_class,
            },
            "rows": [{
                "external_participant_id": "p1", "full_name_raw": "Петров Тест", "gender": "M",
                "birth_year": 1987, "club_raw": "Сбер", "status": "FIN", "place_abs": 1, "gun_time_s": 1200,
            }],
        }],
    }


@pytest.fixture
def con(migrated_url):
    with psycopg.connect(migrated_url) as connection:
        connection.execute("INSERT INTO source(id, name, base_url, platform) VALUES (1, 's', 'https://example.test', 't')")
        yield connection


def race_state(con):
    return con.execute(
        "SELECT id, class_source, distance_class_override, scoring_class, source_distance_class FROM race"
    ).fetchone()


def test_manual_class_survives_recollection_with_changed_source_data(con):
    save_event(con, 1, make_event())
    race_id = race_state(con)[0]
    set_manual_class(con, race_id, "10000m")
    con.execute("UPDATE race SET scoring_class='10000m' WHERE id=%s", (race_id,))

    save_event(con, 1, copy.deepcopy(make_event(race_name="Марафон", distance_km=42.195, source_class="marathon")))

    _, class_source, override, scoring_class, source_class = race_state(con)
    assert (class_source, override, scoring_class) == ("manual", "10000m", "10000m")
    assert source_class == "marathon"
    race = dict(zip(
        ("name", "distance_m", "class_source", "distance_class_override"),
        con.execute("SELECT name, distance_m, class_source, distance_class_override FROM race WHERE id=%s", (race_id,)).fetchone(),
    ))
    assert classify(race)["distance_class"] == "10000m"


def test_manual_exclusion_survives_and_auto_returns_after_clear(con):
    save_event(con, 1, make_event())
    race_id = race_state(con)[0]
    set_manual_class(con, race_id, None)

    save_event(con, 1, make_event())

    assert race_state(con)[1:3] == ("manual", None)
    clear_manual_class(con, race_id)
    save_event(con, 1, make_event())
    assert race_state(con)[1:3] == ("auto", None)
