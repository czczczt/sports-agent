"""Разбор файла ручного протокола (CSV/XLSX), сопоставление колонок и нормализация строк."""
from __future__ import annotations

import csv
import hashlib
import io
import re
import zipfile
from datetime import date, datetime, time, timedelta
from typing import Any

from app.core.names import norm_name
from parser_running.normalize import to_seconds

MAX_BYTES = 5 * 1024 * 1024
MAX_UNPACKED_BYTES = 50 * 1024 * 1024
MAX_ROWS = 20000
MAX_COLUMNS = 100
MAX_CELL_CHARS = 500
MAX_ISSUES = 200
PREVIEW_ROWS = 20
PID_PREFIX = "manual:"

ALLOWED_TYPES = {
    "text/csv", "application/csv", "text/plain", "application/vnd.ms-excel", "application/octet-stream",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
CANONICAL_FIELDS = (
    "place", "place_gender", "bib", "full_name", "last_name", "first_name", "birth_year", "gender", "club",
    "city", "finish_time", "status", "external_participant_id",
)
SYNONYMS = {
    "place": ("место", "место в абсолюте", "место абс", "абсолютное место", "общее место", "pos", "position",
              "place", "rank", "overall place", "overall"),
    "place_gender": ("место по полу", "место среди мужчин", "место среди женщин", "место пол", "gender place",
                     "place gender", "gender rank"),
    "bib": ("номер", "стартовый номер", "нагрудный номер", "номер участника", "bib", "bib number", "start number"),
    "full_name": ("фио", "участник", "спортсмен", "имя фамилия", "фамилия имя", "фамилия имя отчество",
                  "full name", "name", "athlete", "participant"),
    "last_name": ("фамилия", "last name", "lastname", "surname"),
    "first_name": ("имя", "first name", "firstname", "given name"),
    "birth_year": ("год рождения", "г р", "гр", "год", "birth year", "year of birth", "yob", "дата рождения",
                   "birth date", "birthdate", "dob"),
    "gender": ("пол", "gender", "sex", "м ж", "м/ж"),
    "club": ("клуб", "команда", "club", "team", "организация", "коллектив"),
    "city": ("город", "city", "населенный пункт"),
    "finish_time": ("результат", "время", "финиш", "чистое время", "итоговое время", "время финиша", "finish time",
                    "time", "result", "chip time", "net time", "gun time", "официальное время"),
    "status": ("статус", "status", "статус результата"),
    "external_participant_id": ("id участника", "participant id", "external id", "id", "код участника",
                                "external participant id", "external_participant_id"),
}
STATUS_WORDS = {
    "FIN": ("fin", "финиш", "финишировал", "ok", "ок"),
    "DNF": ("dnf", "сход", "сошел", "не финишировал"),
    "DSQ": ("dsq", "дисквалификация", "дискв", "дисквалифицирован"),
    "DNS": ("dns", "не стартовал", "н/с"),
    "NC": ("nc", "вне зачета", "вк"),
    "LAP": ("lap", "круг"),
}
_SYNONYM_INDEX = {syn: field for field, syns in SYNONYMS.items() for syn in syns}


class ImportFileError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def header_key(value: Any) -> str:
    text = str(value or "").lower().replace("ё", "е").replace("№", "номер ")
    return " ".join(re.sub(r"[^a-zа-я0-9/]+", " ", text).split())


def _cell(value: Any) -> Any:
    if isinstance(value, str):
        return value.strip()[:MAX_CELL_CHARS]
    return value


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _read_csv(data: bytes) -> list[list[Any]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = data.decode("cp1251")
        except UnicodeDecodeError:
            raise ImportFileError(400, "Не удалось определить кодировку CSV (ожидается UTF-8 или CP1251)") from None
    first = text.split("\n", 1)[0]
    delimiter = max((";", "\t", ","), key=first.count)
    try:
        return [[_cell(v) for v in row] for row in csv.reader(io.StringIO(text), delimiter=delimiter)]
    except csv.Error:
        raise ImportFileError(400, "Не удалось прочитать CSV") from None


def _read_xlsx(data: bytes) -> list[list[Any]]:
    import openpyxl

    if data[:2] != b"PK":
        raise ImportFileError(400, "Файл не похож на XLSX")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(info.file_size for info in archive.infolist()) > MAX_UNPACKED_BYTES:
                raise ImportFileError(413, "Распакованный XLSX слишком большой")
        workbook = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except ImportFileError:
        raise
    except Exception:
        raise ImportFileError(400, "Не удалось прочитать XLSX") from None
    rows: list[list[Any]] = []
    try:
        sheet = workbook.active
        for index, values in enumerate(
            sheet.iter_rows(max_row=MAX_ROWS * 2 + 1, max_col=MAX_COLUMNS + 1, values_only=True)
        ):
            if index > MAX_ROWS * 2:
                raise ImportFileError(413, f"В файле больше {MAX_ROWS} строк")
            cells = [_cell(v) for v in values]
            while cells and _blank(cells[-1]):
                cells.pop()
            rows.append(cells)
    except ImportFileError:
        raise
    except Exception:
        raise ImportFileError(400, "Не удалось прочитать XLSX") from None
    finally:
        workbook.close()
    return rows


def read_table(filename: str, content_type: str | None, data: bytes) -> tuple[list[str], list[tuple[int, list[Any]]]]:
    name = (filename or "").lower()
    if not name.endswith((".csv", ".xlsx")):
        raise ImportFileError(415, "Поддерживаются только файлы .csv и .xlsx")
    if (content_type or "").split(";")[0].strip().lower() not in ALLOWED_TYPES:
        raise ImportFileError(415, "Недопустимый тип файла")
    if len(data) > MAX_BYTES:
        raise ImportFileError(413, "Файл больше 5 МБ")
    raw = _read_csv(data) if name.endswith(".csv") else _read_xlsx(data)
    numbered = [(i, row) for i, row in enumerate(raw, start=1) if not all(_blank(v) for v in row)]
    if not numbered:
        raise ImportFileError(422, "В файле нет данных")
    (_, head), body = numbered[0], numbered[1:]
    if len(head) > MAX_COLUMNS:
        raise ImportFileError(413, f"В файле больше {MAX_COLUMNS} колонок")
    if len(body) > MAX_ROWS:
        raise ImportFileError(413, f"В файле больше {MAX_ROWS} строк")
    columns: list[str] = []
    for index, value in enumerate(head, start=1):
        label = str(value).strip() if not _blank(value) else f"Колонка {index}"
        while label in columns:
            label += " (2)"
        columns.append(label)
    body = [(line, row + [None] * (len(columns) - len(row))) for line, row in body]
    return columns, body


def autodetect(columns: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    taken: set[str] = set()
    for column in columns:
        field = _SYNONYM_INDEX.get(header_key(column))
        if field and field not in taken:
            mapping[column] = field
            taken.add(field)
    return mapping


def validate_mapping(columns: list[str], mapping: dict[str, str]) -> None:
    if any(field not in CANONICAL_FIELDS for field in mapping.values()):
        raise ImportFileError(422, "Неизвестное поле в сопоставлении колонок")
    if set(mapping) - set(columns):
        raise ImportFileError(422, "В сопоставлении есть колонка, которой нет в файле")
    if len(set(mapping.values())) != len(mapping):
        raise ImportFileError(422, "Одно поле сопоставлено с несколькими колонками")


def missing_required(mapping: dict[str, str]) -> list[str]:
    present = set(mapping.values())
    missing = []
    if "full_name" not in present and not {"last_name", "first_name"} <= present:
        missing.append("full_name")
    if "place" not in present:
        missing.append("place")
    if not present & {"finish_time", "status"}:
        missing.append("finish_time")
    return missing


def _year(value: Any) -> int | None:
    if isinstance(value, (datetime, date)):
        return value.year
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value) if value == int(value) else None
    found = re.search(r"\b(19\d\d|20\d\d)\b", str(value))
    return int(found.group(1)) if found else None


def _int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value) if value == int(value) else None
    text = str(value).strip().rstrip(".")
    return int(text) if text.isdigit() else None


def _seconds(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, time):
        return value.hour * 3600 + value.minute * 60 + value.second + value.microsecond / 1e6
    if isinstance(value, timedelta):
        return value.total_seconds()
    return to_seconds(str(value))


def _gender(value: Any) -> str | None:
    text = str(value).strip().lower()
    if text.startswith(("м", "m")):
        return "M"
    if text.startswith(("ж", "f", "w")):
        return "F"
    return None


def _status(value: Any) -> str | None:
    text = str(value).strip().lower()
    for code, words in STATUS_WORDS.items():
        if text in words or text == code.lower():
            return code
    return None


def _bib(value: Any) -> str:
    if isinstance(value, float) and value == int(value):
        return str(int(value))
    return str(value).strip()


def parse_rows(
    columns: list[str], body: list[tuple[int, list[Any]]], mapping: dict[str, str], scale: str,
) -> tuple[list[dict], list[dict], list[dict]]:
    index = {field: columns.index(column) for column, field in mapping.items()}
    rows: list[dict] = []
    errors: list[dict] = []
    warnings: list[dict] = []
    seen: dict[str, int] = {}

    def issue(target: list[dict], line: int, field: str | None, message: str) -> None:
        target.append({"row": line, "field": field, "message": message})

    for line, values in body:
        def get(field: str) -> Any:
            position = index.get(field)
            value = values[position] if position is not None and position < len(values) else None
            return None if _blank(value) else value

        problems = len(errors)
        name = get("full_name") or " ".join(str(get(f)) for f in ("last_name", "first_name") if get(f))
        if not name:
            issue(errors, line, "full_name", "Не указано ФИО")
        status = None
        if get("status") is not None:
            status = _status(get("status"))
            if status is None:
                issue(errors, line, "status", "Неизвестный статус")
        seconds = None
        if get("finish_time") is not None:
            seconds = _seconds(get("finish_time"))
            if seconds is None or seconds < 0:
                issue(errors, line, "finish_time", "Время не распознано")
        if status is None and get("status") is None:
            if seconds is not None:
                status = "FIN"
            elif get("finish_time") is None:
                issue(errors, line, "status", "Нет ни времени, ни статуса")
        place = None
        if get("place") is not None:
            place = _int(get("place"))
            if place is None or place < 1:
                issue(errors, line, "place", "Место должно быть целым числом от 1")
        elif status == "FIN":
            issue(errors, line, "place", "Не указано место")
        if status == "FIN" and get("finish_time") is None:
            issue(errors, line, "finish_time", "У финишёра нет времени")
        year = None
        if get("birth_year") is not None:
            year = _year(get("birth_year"))
            if year is None or not 1900 <= year <= date.today().year:
                issue(errors, line, "birth_year", "Год рождения вне диапазона")
                year = None
        gender = None
        if get("gender") is not None:
            gender = _gender(get("gender"))
            if gender is None:
                issue(warnings, line, "gender", "Пол не распознан, привязка к спортсмену невозможна")
        place_gender = None
        if get("place_gender") is not None:
            place_gender = _int(get("place_gender"))
            if place_gender is None:
                issue(warnings, line, "place_gender", "Место по полу не распознано")
        if len(errors) > problems:
            continue
        bib = _bib(get("bib")) if get("bib") is not None else None
        if get("external_participant_id") is not None:
            pid = PID_PREFIX + str(get("external_participant_id")).strip()
        else:
            digest = hashlib.sha1(f"{bib or ''}|{norm_name(name)}".encode()).hexdigest()[:16]
            pid = PID_PREFIX + digest
        seen[pid] = seen.get(pid, 0) + 1
        if seen[pid] > 1:
            if get("external_participant_id") is not None:
                issue(errors, line, "external_participant_id", "Повторяющийся ID участника")
                continue
            issue(warnings, line, None, "Повтор номера и ФИО, строка получила суффикс идентификатора")
            pid = f"{pid}-{seen[pid]}"
        rows.append({
            "_line": line, "external_participant_id": pid, "bib": bib, "full_name_raw": str(name).strip(),
            "gender": gender, "birth_year": year, "club_raw": str(get("club")) if get("club") is not None else None,
            "club_source": "protocol" if get("club") is not None else None,
            "city": str(get("city")) if get("city") is not None else None, "status": status,
            "place_abs": place, "place_gender": place_gender,
            "chip_time_s": seconds if scale == "chip" else None,
            "gun_time_s": seconds if scale != "chip" else None,
        })
    return rows, errors, warnings


def build_event(ctx: dict, rows: list[dict]) -> dict:
    scale = ctx["place_by"] if ctx.get("place_by") in {"chip", "gun"} else "gun"
    return {
        "competition": {
            "external_id": ctx["comp_external_id"], "title": ctx["comp_name"], "date_begin": ctx["date_begin"] or "",
        },
        "races": [{
            "race": {
                "external_id": ctx["external_id"], "name_raw": ctx["name"], "distance_km": ctx["distance_km_raw"],
                "race_type": ctx["race_type"] or "individual", "place_by": scale,
                "timing_type": ctx["timing_type"], "discipline": ctx["discipline"], "is_final": True,
                "total_count": len(rows), "sport": ctx["sport"], "url": ctx["source_url"],
                "elevation_gain_m": ctx["elevation_gain_m"], "season": ctx["season"], "series": ctx["series"],
                "source_discipline": ctx["source_discipline"], "distance_class": ctx["source_distance_class"],
            },
            "rows": rows,
        }],
    }


def place_scale(race_place_by: str | None) -> str:
    return race_place_by if race_place_by in {"chip", "gun"} else "gun"
