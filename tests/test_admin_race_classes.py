from typing import get_args

import pytest
from fastapi.testclient import TestClient

from app.api import admin_races
from app.api.auth import get_current_user, require_captain_or_admin
from app.core.postgres import get_session
from app.main import app
from app.modules.auth.schemas import UserOut
from app.modules.rating.calculators.triathlon import TRIATHLON_RMAX
from app.modules.rating.distance_classes import (
    CLASSES_BY_SPORT,
    RunDistanceClass,
    validate_class_for_sport,
)
from parser_running.normalize import NORM_DISTANCES_M

ADMIN = UserOut(username="root", role="admin", display_name="Root")


def test_run_classes_match_parser_norms():
    assert set(get_args(RunDistanceClass)) == {*NORM_DISTANCES_M, "24h"}


def test_triathlon_classes_match_calculator():
    assert CLASSES_BY_SPORT["triathlon"] == frozenset(TRIATHLON_RMAX)


@pytest.mark.parametrize(
    "sport,cls",
    [("run", "10000m"), ("run", "24h"), ("triathlon", "olympic"), ("run", None), ("ski", None), (None, "marathon")],
)
def test_validate_ok(sport, cls):
    validate_class_for_sport(sport, cls)


@pytest.mark.parametrize(
    "sport,cls",
    [("run", "olympic"), ("triathlon", "10000m"), ("ski", "10000m"), ("trail", "marathon"), ("chess", "5000m")],
)
def test_validate_wrong_combination(sport, cls):
    with pytest.raises(ValueError):
        validate_class_for_sport(sport, cls)


def test_openapi_exposes_class_enums():
    schemas = app.openapi()["components"]["schemas"]
    expected = {*get_args(RunDistanceClass), *TRIATHLON_RMAX}
    for model in ("AdminRaceUpdate", "AdminRaceDetail"):
        for field in ("scoring_class", "distance_class_override"):
            prop = schemas[model]["properties"][field]
            enums = [v["enum"] for v in prop["anyOf"] if "enum" in v]
            assert {c for e in enums for c in e} == expected, (model, field)


@pytest.fixture
def http(monkeypatch):
    state = {
        "race": {"id": 1, "competition_id": 1, "name": "r", "effective_sport": "run", "sport": "run"},
        "updates": [],
    }

    async def get_race(self, race_id):
        return {**state["race"], **{k: v for u in state["updates"] for k, v in u.items()}}

    async def update_race(self, race_id, updates):
        state["updates"].append(updates)

    async def log_audit(self, *args, **kwargs):
        pass

    monkeypatch.setattr(admin_races.AdminRacesRepository, "get_race_with_sport", get_race)
    monkeypatch.setattr(admin_races.AdminRacesRepository, "update_race", update_race)
    monkeypatch.setattr(admin_races.AdminRacesRepository, "log_audit", log_audit)

    class Session:
        async def commit(self):
            pass

    app.dependency_overrides[require_captain_or_admin] = lambda: ADMIN
    app.dependency_overrides[get_current_user] = lambda: ADMIN
    app.dependency_overrides[get_session] = lambda: Session()
    client = TestClient(app)
    client.state = state
    yield client
    app.dependency_overrides.clear()


def test_patch_valid_class_sets_manual_source(http):
    resp = http.patch("/api/admin/races/1", json={"scoring_class": "half_marathon"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["scoring_class"] == "half_marathon"
    assert resp.json()["distance_class_override"] == "half_marathon"
    assert http.state["updates"][0]["class_source"] == "manual"


def test_patch_null_class_allowed(http):
    assert http.patch("/api/admin/races/1", json={"distance_class_override": None}).status_code == 200


@pytest.mark.parametrize("value", ["10k", "ski_50k", "", 5])
def test_patch_unknown_class_422(http, value):
    assert http.patch("/api/admin/races/1", json={"scoring_class": value}).status_code == 422
    assert http.patch("/api/admin/races/1", json={"distance_class_override": value}).status_code == 422
    assert http.state["updates"] == []


def test_patch_class_wrong_for_sport_422(http):
    resp = http.patch("/api/admin/races/1", json={"scoring_class": "olympic"})
    assert resp.status_code == 422
    assert "не подходит" in resp.json()["detail"]


def test_patch_sport_change_validates_against_new_sport(http):
    assert http.patch("/api/admin/races/1", json={"sport": "triathlon", "scoring_class": "sprint"}).status_code == 200
    assert http.patch("/api/admin/races/1", json={"sport": "triathlon", "scoring_class": "5000m"}).status_code == 422


@pytest.mark.parametrize("value", ["regular", "worlds", "kona"])
def test_patch_special_accepts_known_statuses(http, value):
    resp = http.patch("/api/admin/races/1", json={"special": value})
    assert resp.status_code == 200, resp.text
    assert resp.json()["special"] == value
    assert http.state["updates"][0]["special"] == value


@pytest.mark.parametrize("value", ["WORLDS", "world", "", "championship", 1])
def test_patch_special_unknown_422(http, value):
    assert http.patch("/api/admin/races/1", json={"special": value}).status_code == 422
    assert http.state["updates"] == []


def test_openapi_exposes_special_enum():
    schemas = app.openapi()["components"]["schemas"]
    for model in ("AdminRaceUpdate", "AdminRaceDetail"):
        prop = schemas[model]["properties"]["special"]
        enums = [v["enum"] for v in prop["anyOf"] if "enum" in v]
        assert {c for e in enums for c in e} == {"regular", "worlds", "kona"}, model
