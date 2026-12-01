import pytest
from fastapi.testclient import TestClient

from app.api import admin_settings
from app.api.auth import get_current_user, require_admin
from app.core.postgres import get_session
from app.core.setting_specs import SETTING_SPECS
from app.main import app
from app.modules.auth.schemas import UserOut

ADMIN = UserOut(username="root", role="admin", display_name="Root")

VALID = [
    ("top_n_verify", 1),
    ("top_n_verify", 100),
    ("match_threshold", 0),
    ("match_threshold", 0.85),
    ("match_threshold", 1),
    ("raw_ttl_days", 1),
    ("raw_ttl_days", 3650),
    ("match_window_days", 0),
    ("match_window_days", 365),
    ("rating_period", "rolling"),
    ("rating_period", "calendar_year"),
    ("rating_period", "ski_season"),
]
INVALID = [
    ("top_n_verify", 0),
    ("top_n_verify", 101),
    ("top_n_verify", 5.5),
    ("top_n_verify", "10"),
    ("top_n_verify", True),
    ("match_threshold", -0.01),
    ("match_threshold", 1.01),
    ("match_threshold", "0.9"),
    ("match_threshold", None),
    ("raw_ttl_days", 0),
    ("raw_ttl_days", -5),
    ("raw_ttl_days", 30.0),
    ("match_window_days", -1),
    ("match_window_days", 366),
    ("match_window_days", False),
    ("rating_period", "rolling_365"),
    ("rating_period", 365),
    ("rating_period", ""),
    ("no_such_key", 1),
]


@pytest.fixture
def http(monkeypatch):
    saved = []

    async def upsert(self, key, value, user_id):
        saved.append((key, value))
        return {"key": key, "value": value, "updated_at": None, "updated_by": user_id}

    async def log_audit(self, *args, **kwargs):
        pass

    monkeypatch.setattr(admin_settings.AdminSettingsRepository, "upsert_setting", upsert)
    monkeypatch.setattr(admin_settings.AdminSettingsRepository, "log_audit", log_audit)
    monkeypatch.setattr(admin_settings.AdminSettingsRepository, "get_all_settings", _all_defaults)
    app.dependency_overrides[require_admin] = lambda: ADMIN
    app.dependency_overrides[get_current_user] = lambda: ADMIN

    class Session:
        async def commit(self):
            pass

    app.dependency_overrides[get_session] = lambda: Session()
    client = TestClient(app)
    client.saved = saved
    yield client
    app.dependency_overrides.clear()


async def _all_defaults(self):
    return [{"key": k, "value": s.default, "updated_at": None, "updated_by": None} for k, s in SETTING_SPECS.items()]


@pytest.mark.parametrize("key,value", VALID)
def test_valid_values_saved(http, key, value):
    resp = http.patch("/api/admin/settings", json={"key": key, "value": value})
    assert resp.status_code == 200, resp.text
    assert http.saved == [(key, value)]
    assert resp.json()["value_type"] == SETTING_SPECS[key].value_type


@pytest.mark.parametrize("key,value", INVALID)
def test_invalid_values_rejected_422(http, key, value):
    resp = http.patch("/api/admin/settings", json={"key": key, "value": value})
    assert resp.status_code == 422, resp.text
    assert http.saved == []


def test_list_exposes_type_and_constraints(http):
    items = {i["key"]: i for i in http.get("/api/admin/settings").json()}
    assert items["top_n_verify"]["value_type"] == "integer"
    assert (items["top_n_verify"]["minimum"], items["top_n_verify"]["maximum"]) == (1, 100)
    assert items["match_threshold"]["value_type"] == "number"
    assert items["rating_period"]["choices"] == ["rolling", "calendar_year", "ski_season"]
    assert items["rating_period"]["value"] == "rolling"


def test_openapi_describes_setting_key_enum_and_fields():
    schemas = app.openapi()["components"]["schemas"]
    assert set(schemas["AdminSettingUpdate"]["properties"]["key"]["enum"]) == set(SETTING_SPECS)
    assert {"value_type", "minimum", "maximum", "choices"} <= set(schemas["AdminSettingItem"]["properties"])
