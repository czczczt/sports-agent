
from pydantic import BaseModel


class ManualProtocolRow(BaseModel):
    bib: str | None = None
    full_name_raw: str
    gender: str | None = None
    birth_year: int | None = None
    birth_date: str | None = None
    club_raw: str | None = None
    status: str | None = "FIN"
    place_abs: int | None = None
    place_gender: int | None = None
    chip_time_s: float | None = None
    gun_time_s: float | None = None


class ManualProtocolUploadRequest(BaseModel):
    rows: list[ManualProtocolRow]


class ManualProtocolUploadResponse(BaseModel):
    success: bool
    race_id: int
    imported_count: int
    message: str


class DeleteProtocolResponse(BaseModel):
    success: bool
    race_id: int
    deleted_count: int
    message: str
