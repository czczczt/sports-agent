"""Файловый ручной импорт протокола: загрузка, сопоставление колонок, предпросмотр, подтверждение."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from app.api.admin_races import AdminRacesRepository
from app.api.auth import CaptainOrAdminDep, check_captain_sport_scope
from app.core.postgres import SessionDep
from app.modules.manual_import import parsing, service

router = APIRouter(prefix="/admin/races", tags=["admin-races"])
CanonicalField = Literal[
    "place", "place_gender", "bib", "full_name", "last_name", "first_name", "birth_year", "gender", "club",
    "city", "finish_time", "status", "external_participant_id",
]


class RowIssue(BaseModel):
    row: int
    field: str | None
    message: str


class PreviewRow(BaseModel):
    line: int
    place: int | None
    place_gender: int | None
    bib: str | None
    full_name: str
    birth_year: int | None
    gender: str | None
    club: str | None
    city: str | None
    status: str | None
    finish_time_s: float | None
    external_participant_id: str


class LinkingStats(BaseModel):
    linked: int
    ambiguous: int
    new_athletes: int
    unlinked: int


class ExistingRows(BaseModel):
    manual_rows: int
    foreign_rows: int


class ManualImportPreview(BaseModel):
    file_name: str
    columns: list[str]
    mapping: dict[str, CanonicalField]
    mapping_source: Literal["auto", "manual"]
    missing_required: list[CanonicalField]
    rows_total: int
    rows_valid: int
    preview_rows: list[PreviewRow]
    errors: list[RowIssue]
    errors_total: int
    warnings: list[RowIssue]
    warnings_total: int
    validation_ok: bool
    validation_error: str | None
    linking: LinkingStats
    existing: ExistingRows
    can_confirm: bool
    draft_token: str | None
    expires_at: datetime | None


class ManualImportConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft_token: str = Field(min_length=1, max_length=64)


class ManualImportResult(BaseModel):
    race_id: int
    imported_rows: int
    removed_rows: int
    total_count: int
    linked_rows: int
    rating_recalculated: bool
    rating_version_id: int | None
    replayed: bool


async def _authorized_race(race_id: int, user, session) -> dict:
    race = await AdminRacesRepository(session).get_race_with_sport(race_id)
    if not race:
        raise HTTPException(status_code=404, detail="Дистанция не найдена")
    check_captain_sport_scope(user, race["effective_sport"], "ручной импорт протокола")
    return race


def _parse_mapping(raw: str | None, columns: list[str]) -> dict[str, str] | None:
    if raw is None or not raw.strip():
        return None
    try:
        mapping = json.loads(raw)
    except ValueError:
        raise parsing.ImportFileError(422, "mapping должен быть JSON-объектом") from None
    if not isinstance(mapping, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in mapping.items()):
        raise parsing.ImportFileError(422, "mapping должен быть JSON-объектом вида {колонка: поле}")
    parsing.validate_mapping(columns, mapping)
    return mapping


def _preview_row(row: dict) -> PreviewRow:
    return PreviewRow(
        line=row["_line"], place=row["place_abs"], place_gender=row["place_gender"], bib=row["bib"],
        full_name=row["full_name_raw"], birth_year=row["birth_year"], gender=row["gender"], club=row["club_raw"],
        city=row["city"], status=row["status"], finish_time_s=row["chip_time_s"] or row["gun_time_s"],
        external_participant_id=row["external_participant_id"],
    )


@router.post("/{race_id}/manual-import/preview", response_model=ManualImportPreview)
async def preview_manual_import(
    race_id: int,
    current_user: CaptainOrAdminDep,
    session: SessionDep,
    file: UploadFile = File(...),
    mapping: str | None = Form(default=None),
):
    """Разбирает CSV/XLSX, показывает предпросмотр и проверки; данные сайта не меняются, строки уходят в черновик на 24 часа."""
    race = await _authorized_race(race_id, current_user, session)
    data = await file.read(parsing.MAX_BYTES + 1)
    try:
        columns, body = await asyncio.to_thread(parsing.read_table, file.filename or "", file.content_type, data)
        explicit = _parse_mapping(mapping, columns)
    except parsing.ImportFileError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
    used = explicit if explicit is not None else parsing.autodetect(columns)
    missing = parsing.missing_required(used)
    rows: list[dict] = []
    errors: list[dict] = []
    warnings: list[dict] = []
    if not missing:
        scale = parsing.place_scale(race.get("place_by"))
        rows, errors, warnings = await asyncio.to_thread(parsing.parse_rows, columns, body, used, scale)
    checks = {
        "validation_ok": False, "validation_error": "Не хватает обязательных колонок" if missing else None,
        "linking": {"linked": 0, "ambiguous": 0, "new_athletes": 0, "unlinked": 0},
        "existing": {"manual_rows": 0, "foreign_rows": 0}, "draft_token": None, "expires_at": None,
    }
    if not missing and not errors:
        try:
            checks = await asyncio.to_thread(service.store_preview, race_id, current_user.id, rows)
        except service.DraftNotFound:
            raise HTTPException(status_code=404, detail="Дистанция не найдена") from None
    elif not missing:
        checks["validation_error"] = "В файле есть ошибки в строках"
    return ManualImportPreview(
        file_name=file.filename or "", columns=columns, mapping=used,
        mapping_source="manual" if explicit is not None else "auto", missing_required=missing,
        rows_total=len(body), rows_valid=len(rows), preview_rows=[_preview_row(r) for r in rows[:parsing.PREVIEW_ROWS]],
        errors=errors[:parsing.MAX_ISSUES], errors_total=len(errors),
        warnings=warnings[:parsing.MAX_ISSUES], warnings_total=len(warnings),
        can_confirm=checks["draft_token"] is not None, **checks,
    )


@router.post("/{race_id}/manual-import/confirm", response_model=ManualImportResult)
async def confirm_manual_import(
    race_id: int, body: ManualImportConfirm, current_user: CaptainOrAdminDep, session: SessionDep,
):
    """Идемпотентно записывает черновик через общий конвейер и пересчитывает рейтинг; повтор того же токена возвращает прежний итог."""
    await _authorized_race(race_id, current_user, session)
    try:
        return await asyncio.to_thread(service.confirm, race_id, body.draft_token, current_user.id)
    except service.DraftNotFound:
        raise HTTPException(status_code=404, detail="Черновик не найден") from None
    except service.DraftExpired:
        raise HTTPException(status_code=410, detail="Срок черновика истёк, загрузи файл заново") from None
    except service.ImportConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except service.ImportRejected as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
