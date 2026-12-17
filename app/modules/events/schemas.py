
from pydantic import BaseModel, Field
from typing_extensions import NotRequired, TypedDict

from app.core.schemas import RaceSpecial, SplitItem
from app.modules.rating.distance_classes import DistanceClass


class RelayMemberItem(BaseModel):
    full_name_raw: str
    legs: int
    gender: str | None = None
    birth_year: int | None = None
    athlete_id: int | None = None
    splits: list[SplitItem] | None = None


class RaceItem(BaseModel):
    id: int
    name_raw: str
    norm_distance: str | None = None
    distance_m: int | None = None
    distance_km_raw: float | None = None
    total_count: int | None = None


class PastEditionDistanceCount(BaseModel):
    distance_name: str
    count: int


class PastEditionStats(BaseModel):
    edition_year: int | None = None
    edition_title: str | None = None
    employees_total: int = 0
    distance_counts: list[PastEditionDistanceCount] = Field(default_factory=list)


class EventItem(BaseModel):
    id: int
    source_id: int
    source_name: str
    title: str
    date_begin: str | None = None
    date_end: str | None = None
    place: str | None = None
    address: str | None = None
    status: str = "done"
    sport: str = "run"
    series_id: int | None = None
    series_name: str | None = None
    possible_duplicate_id: int | None = None
    past_edition: PastEditionStats | None = None
    races: list[RaceItem] = []


class EventSeriesItem(BaseModel):
    id: int
    name: str
    name_norm: str
    city: str | None = None
    sport: str = "run"
    events_count: int = 0


class PlannedDistanceCreate(BaseModel):
    name: str
    distance_m: int | None = None
    distance_km: float | None = None


class PlannedEventCreate(BaseModel):
    title: str
    sport: str = "run"
    city: str | None = None
    address: str | None = None
    planned_date_start: str
    planned_date_end: str | None = None
    planned_note: str | None = None
    series_id: int | None = None
    races: list[PlannedDistanceCreate] = Field(default_factory=list)


class SeriesSuggestItem(BaseModel):
    series_id: int
    series_name: str
    city: str | None = None
    sport: str = "run"
    similarity: float = 1.0


class EventDuplicateCandidate(BaseModel):
    event_id: int
    title: str
    date_begin: str | None = None
    place: str | None = None
    status: str
    similarity_reason: str


class EventMergeRequest(BaseModel):
    planned_event_id: int
    actual_event_id: int


class EventSeriesAttachRequest(BaseModel):
    series_id: int


class RaceProtocolItem(BaseModel):
    result_id: int
    athlete_id: int | None = None
    bib: int | str | None = None
    full_name_raw: str
    gender: str | None = None
    age: int | None = None
    birth_year: int | None = None
    club_raw: str | None = None
    place_abs: int | None = None
    place_gender: int | None = None
    place_age: int | None = None
    age_group: str | None = None
    chip_time_s: float | None = None
    gun_time_s: float | None = None
    official_time_s: float | None = None
    time_formatted: str
    pace_formatted: str
    status: str
    points: float | None = None
    splits: list[SplitItem] | None = None
    members: list[RelayMemberItem] | None = None


class DistributionBin(BaseModel):
    bin_start_s: float
    bin_end_s: float
    label: str
    count: int


class CompetitionAthleteResult(TypedDict):
    result_id: int
    time_s: float
    place_abs: int | str | None
    percentile: NotRequired[float | None]
    top_percent: NotRequired[float | None]
    time_formatted: str | None
    pace_formatted: str | None
    status: str | None
    summary_text: NotRequired[str]


class CompetitionDistribution(BaseModel):
    race_id: int
    race_name: str
    norm_distance: str | None = None
    distance_m: int | None = None
    total_finishers: int
    min_time_s: float
    max_time_s: float
    median_time_s: float
    p25_time_s: float
    p75_time_s: float
    distribution_bins: list[DistributionBin]
    athlete_result: CompetitionAthleteResult | None = None


class RaceInfo(BaseModel):
    sport: str | None = None
    elevation_gain_m: float | None = None
    id: int
    event_id: int
    name_raw: str
    norm_distance: str | None = None
    distance_m: int | None = None
    special: RaceSpecial | None = None


class RacePageResponse(BaseModel):
    race: RaceInfo
    event: EventItem | None = None
    results: list[RaceProtocolItem]
    pinned_athlete_result: RaceProtocolItem | None = None
    competition: CompetitionDistribution | None = None
    finishers_count: int | None = None
    sber_finishers_count: int | None = None


class AdminRaceUpdate(BaseModel):
    scoring_class: DistanceClass | None = None
    distance_class_override: DistanceClass | None = None
    elevation_gain_m: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    is_rl_series: bool | None = None
    sport: str | None = None
    special: RaceSpecial | None = None


class QueuedCorrection(BaseModel):
    job_id: int


class AdminRaceDetail(BaseModel):
    id: int
    competition_id: int
    name: str | None = None
    sport: str | None = None
    scoring_class: DistanceClass | None = None
    distance_class_override: DistanceClass | None = None
    distance_m: int | None = None
    distance_km_raw: float | None = None
    elevation_gain_m: float | None = None
    is_rl_series: bool = False
    special: RaceSpecial | None = "regular"
    total_count: int | None = 0


class CorrectionStatus(BaseModel):
    status: str
    race: AdminRaceDetail | None = None
