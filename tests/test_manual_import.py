"""Файловый ручной импорт протокола: разбор, сопоставление колонок, лимиты, права (без БД)."""
import io
import json

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.api import admin_races, manual_import
from app.api.auth import get_current_user
from app.core.postgres import get_session
from app.main import app
from app.modules.auth.schemas import UserOut
from app.modules.manual_import import parsing, service

CSV = (
    "Место;Номер;ФИО;Год рождения;Пол;Клуб;Город;Результат\n"
    "1;101;Иванов Иван;1990;М;Сбер;Москва;00:40:10\n"
    "2;102;Петрова Анна;1991;Ж;Другой;Казань;00:41:00\n"
    "3;103;Сидоров Пётр;1985;М;;;0:42:30,5\n"
)
CTX = {
    "id": 1, "competition_id": 1, "external_id": "r1", "name": "10 км", "distance_km_raw": 10.0,
    "race_type": "individual", "place_by": "chip", "timing_type": None, "discipline": None, "source_url": None,
    "elevation_gain_m": None, "season": None, "series": None, "source_discipline": None,
    "source_distance_class": None, "sport": "run", "source_id": 1, "comp_external_id": "e1",
    "comp_name": "Старт", "date_begin": "2026-11-01",
}


def table(text=CSV):
    return parsing.read_table("p.csv", "text/csv", text.encode("utf-8"))


def parsed(text=CSV, scale="chip"):
    columns, body = table(text)
    return parsing.parse_rows(columns, body, parsing.autodetect(columns), scale)


def xlsx_bytes(rows):
    book = openpyxl.Workbook()
    for row in rows:
        book.active.append(row)
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def test_autodetect_russian_headers():
    columns, _ = table()
    assert parsing.autodetect(columns) == {
        "Место": "place", "Номер": "bib", "ФИО": "full_name", "Год рождения": "birth_year", "Пол": "gender",
        "Клуб": "club", "Город": "city", "Результат": "finish_time",
    }


def test_autodetect_english_headers_and_tab_delimiter():
    text = "Pos\tBib\tName\tYOB\tSex\tTeam\tTime\n1\t5\tJohn Smith\t1990\tM\tSber\t0:30:00\n"
    columns, _ = table(text)
    assert set(parsing.autodetect(columns).values()) == {
        "place", "bib", "full_name", "birth_year", "gender", "club", "finish_time",
    }


def test_missing_required_columns():
    assert parsing.missing_required({"A": "bib", "B": "club"}) == ["full_name", "place", "finish_time"]
    assert parsing.missing_required({"A": "last_name", "B": "first_name", "C": "place", "D": "status"}) == []


def test_rows_normalized_with_stable_participant_ids():
    rows, errors, warnings = parsed()
    assert errors == [] and warnings == []
    assert [r["place_abs"] for r in rows] == [1, 2, 3]
    assert rows[0]["chip_time_s"] == 2410 and rows[0]["gun_time_s"] is None
    assert rows[2]["chip_time_s"] == 2550.5
    assert rows[0]["gender"] == "M" and rows[1]["gender"] == "F"
    again, _, _ = parsed()
    assert [r["external_participant_id"] for r in rows] == [r["external_participant_id"] for r in again]
    assert all(r["external_participant_id"].startswith("manual:") for r in rows)


def test_gun_scale_uses_gun_time():
    rows, _, _ = parsed(scale="gun")
    assert rows[0]["gun_time_s"] == 2410 and rows[0]["chip_time_s"] is None


def test_row_errors_carry_line_numbers_not_contents():
    text = (
        "Место;ФИО;Результат;Год рождения\n"
        "1;Иванов Иван;мусор;1990\n"
        "x;Петров Пётр;0:40:00;1990\n"
        ";;0:41:00;1990\n"
        "4;Сидоров Сергей;0:42:00;1800\n"
    )
    rows, errors, _ = parsed(text)
    assert rows == []
    assert {(e["row"], e["field"]) for e in errors} == {
        (2, "finish_time"), (3, "place"), (4, "full_name"), (4, "place"), (5, "birth_year"),
    }
    assert not any("Иванов" in e["message"] or "мусор" in e["message"] for e in errors)


def test_duplicate_name_and_bib_get_suffix_with_warning():
    text = "Место;Номер;ФИО;Результат\n1;7;Иванов Иван;0:40:00\n2;7;Иванов Иван;0:41:00\n"
    rows, errors, warnings = parsed(text)
    assert errors == [] and len(warnings) == 1
    assert len({r["external_participant_id"] for r in rows}) == 2


def test_explicit_participant_id_duplicate_is_error():
    text = "Место;ФИО;Результат;ID\n1;А Б;0:40:00;9\n2;В Г;0:41:00;9\n"
    _, errors, _ = parsed(text)
    assert [(e["row"], e["field"]) for e in errors] == [(3, "external_participant_id")]


def test_status_without_time_for_dnf():
    text = "Место;ФИО;Результат;Статус\n1;А Б;0:40:00;\n;В Г;;сход\n"
    rows, errors, _ = parsed(text)
    assert errors == [] and [r["status"] for r in rows] == ["FIN", "DNF"]


def test_xlsx_roundtrip_and_formulas_are_not_evaluated():
    data = xlsx_bytes([
        ["Место", "ФИО", "Результат"], [1, "Иванов Иван", "=1+1"], [2, "Петров Пётр", "0:40:00"],
    ])
    columns, body = parsing.read_table(
        "p.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", data,
    )
    assert columns == ["Место", "ФИО", "Результат"]
    assert body[0][1][2] is None
    rows, errors, _ = parsing.parse_rows(columns, body, parsing.autodetect(columns), "chip")
    assert [(e["row"], e["field"]) for e in errors] == [(2, "status")]
    assert [r["place_abs"] for r in rows] == [2]


@pytest.mark.parametrize(
    ("name", "ctype", "data", "status"),
    [
        ("p.pdf", "application/pdf", b"x", 415),
        ("p.csv", "image/png", b"a;b\n1;2\n", 415),
        ("p.xls", "application/vnd.ms-excel", b"x", 415),
        ("p.csv", "text/csv", b"x" * (parsing.MAX_BYTES + 1), 413),
        ("p.xlsx", "application/octet-stream", b"not a zip", 400),
        ("p.csv", "text/csv", b"\n\n", 422),
    ],
)
def test_file_limits_and_types(name, ctype, data, status):
    with pytest.raises(parsing.ImportFileError) as exc:
        parsing.read_table(name, ctype, data)
    assert exc.value.status_code == status


def test_row_limit(monkeypatch):
    monkeypatch.setattr(parsing, "MAX_ROWS", 2)
    with pytest.raises(parsing.ImportFileError) as exc:
        table("Место;ФИО;Результат\n1;А;0:1:00\n2;Б;0:2:00\n3;В;0:3:00\n")
    assert exc.value.status_code == 413


def test_mapping_validation():
    columns = ["A", "B"]
    parsing.validate_mapping(columns, {"A": "place", "B": "full_name"})
    for bad in ({"A": "nope"}, {"Z": "place"}, {"A": "place", "B": "place"}):
        with pytest.raises(parsing.ImportFileError):
            parsing.validate_mapping(columns, bad)


def test_validate_event_accepts_good_rows_and_rejects_broken_order():
    rows, _, _ = parsed()
    assert service.check_event(CTX, rows) is None
    rows[0]["place_abs"], rows[1]["place_abs"] = 2, 1
    assert service.check_event(CTX, rows)


def test_validate_event_rejects_missing_date_and_unknown_sport():
    rows, _, _ = parsed()
    assert service.check_event({**CTX, "date_begin": None}, rows)
    assert service.check_event({**CTX, "sport": "chess"}, rows)


@pytest.fixture
def http(monkeypatch):
    state = {"role": "admin", "sports": [], "race_sport": "run", "stored": [], "confirmed": []}

    async def get_race(self, race_id):
        return {"id": race_id, "effective_sport": state["race_sport"], "place_by": "chip"} if race_id == 1 else None

    def store_preview(race_id, user_id, rows):
        state["stored"].append(rows)
        return {
            "validation_ok": True, "validation_error": None,
            "linking": {"linked": 1, "ambiguous": 0, "new_athletes": 1, "unlinked": 1},
            "existing": {"manual_rows": 0, "foreign_rows": 0}, "draft_token": "tok", "expires_at": None,
        }

    def confirm(race_id, token, user_id):
        state["confirmed"].append(token)
        return {
            "race_id": race_id, "imported_rows": 3, "removed_rows": 0, "total_count": 3, "linked_rows": 1,
            "rating_recalculated": False, "rating_version_id": None, "replayed": len(state["confirmed"]) > 1,
        }

    monkeypatch.setattr(admin_races.AdminRacesRepository, "get_race_with_sport", get_race)
    monkeypatch.setattr(manual_import.service, "store_preview", store_preview)
    monkeypatch.setattr(manual_import.service, "confirm", confirm)
    app.dependency_overrides[get_current_user] = lambda: UserOut(
        id=7, username="u", role=state["role"], display_name="U", captain_sports=state["sports"],
    )
    app.dependency_overrides[get_session] = lambda: object()
    client = TestClient(app)
    client.state = state
    yield client
    app.dependency_overrides.clear()


def upload(http, text=CSV, name="p.csv", ctype="text/csv", mapping=None, race_id=1):
    data = {"mapping": json.dumps(mapping)} if mapping is not None else {}
    return http.post(
        f"/api/admin/races/{race_id}/manual-import/preview", data=data,
        files={"file": (name, text.encode() if isinstance(text, str) else text, ctype)},
    )


def test_preview_endpoint_happy_path(http):
    response = upload(http)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mapping_source"] == "auto" and body["rows_total"] == 3 and body["rows_valid"] == 3
    assert body["can_confirm"] is True and body["draft_token"] == "tok"
    assert body["preview_rows"][0]["full_name"] == "Иванов Иван"
    assert body["linking"]["linked"] == 1 and body["errors_total"] == 0


def test_preview_with_explicit_mapping(http):
    text = "A;B;C\n1;Иванов Иван;0:40:00\n"
    response = upload(http, text, mapping={"A": "place", "B": "full_name", "C": "finish_time"})
    assert response.status_code == 200, response.text
    assert response.json()["mapping_source"] == "manual" and response.json()["can_confirm"] is True


def test_preview_missing_columns_does_not_store_draft(http):
    response = upload(http, "A;B\n1;2\n")
    body = response.json()
    assert response.status_code == 200
    assert body["missing_required"] == ["full_name", "place", "finish_time"]
    assert body["can_confirm"] is False and http.state["stored"] == []


def test_preview_row_errors_do_not_store_draft(http):
    body = upload(http, "Место;ФИО;Результат\n1;Иванов;мусор\n").json()
    assert body["errors_total"] == 1 and body["can_confirm"] is False and http.state["stored"] == []


def test_preview_bad_mapping_422(http):
    assert upload(http, mapping={"Нет такой": "place"}).status_code == 422
    assert upload(http, mapping={"Место": "bogus"}).status_code == 422


def test_preview_wrong_type_415_and_oversize_413(http):
    assert upload(http, name="p.pdf", ctype="application/pdf").status_code == 415
    assert upload(http, text=b"x" * (parsing.MAX_BYTES + 10)).status_code == 413


def test_preview_unknown_race_404(http):
    assert upload(http, race_id=2).status_code == 404


def test_user_is_forbidden(http):
    http.state["role"] = "user"
    assert upload(http).status_code == 403
    assert http.post("/api/admin/races/1/manual-import/confirm", json={"draft_token": "t"}).status_code == 403


def test_captain_of_other_sport_is_forbidden(http):
    http.state.update(role="captain", sports=["ski"])
    assert upload(http).status_code == 403
    assert http.post("/api/admin/races/1/manual-import/confirm", json={"draft_token": "t"}).status_code == 403


def test_captain_of_own_sport_allowed(http):
    http.state.update(role="captain", sports=["run"])
    assert upload(http).status_code == 200


def test_confirm_endpoint_maps_replay_and_errors(http, monkeypatch):
    first = http.post("/api/admin/races/1/manual-import/confirm", json={"draft_token": "tok"})
    second = http.post("/api/admin/races/1/manual-import/confirm", json={"draft_token": "tok"})
    assert first.json()["replayed"] is False and second.json()["replayed"] is True
    assert {k: v for k, v in first.json().items() if k != "replayed"} == {
        k: v for k, v in second.json().items() if k != "replayed"
    }
    for error, code in ((service.DraftNotFound(), 404), (service.DraftExpired(), 410),
                        (service.ImportConflict("x"), 409), (service.ImportRejected("x"), 422)):
        def boom(*args, _e=error):
            raise _e
        monkeypatch.setattr(manual_import.service, "confirm", boom)
        assert http.post("/api/admin/races/1/manual-import/confirm", json={"draft_token": "t"}).status_code == code


def test_old_manual_upload_is_deprecated_in_openapi():
    operation = app.openapi()["paths"]["/api/admin/races/{race_id}/manual-upload"]["post"]
    assert operation["deprecated"] is True


def test_xlsx_wider_than_column_cap_is_rejected_while_streaming():
    import io

    import openpyxl

    from app.modules.manual_import.parsing import MAX_COLUMNS, ImportFileError, read_table

    book = openpyxl.Workbook()
    book.active.append([f"c{i}" for i in range(MAX_COLUMNS + 5)])
    buffer = io.BytesIO()
    book.save(buffer)
    with pytest.raises(ImportFileError) as error:
        read_table(
            "wide.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            buffer.getvalue(),
        )
    assert error.value.status_code == 413
