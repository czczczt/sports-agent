
from pydantic import BaseModel, ConfigDict, Field

from app.core.schemas import EmployeeStatusStr, SplitItem


class AthleteCandidate(BaseModel):
    id: int
    display_name: str
    first_name: str | None = None
    last_name: str | None = None
    middle_name: str | None = None
    birth_date: str | None = None
    birth_year: int | None = None
    gender: str | None = None
    city: str | None = None
    region: str | None = None
    club: str | None = None
    employee_status: str | None = "presumed"
    employee_since: str | None = None
    employee_until: str | None = None
    is_hidden: bool = False
    excluded_at: str | None = None
    starts_count: int = 0
    results_count: int = 0


class RatingBreakdown(BaseModel):
    """Разбивка баллов за результат; набор полей зависит от вида спорта."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    sport: str | None = None
    formula: str | None = None
    formula_version: str | None = None
    points: float | None = None
    reason: str | None = None
    gender: str | None = None
    group: str | None = None
    group_size: int | None = None
    time_kind: str | None = None
    time_s: float | None = None
    distance_class: str | None = Field(default=None, alias="class")
    norm_value: float | None = None
    norm_unit: str | None = None
    norm_year: int | None = None
    place: int | None = None
    finishers_count: int | None = None
    r_max: float | None = None
    k: float | None = None
    b_med: float | None = None
    bgr: float | None = None
    kdist: float | None = None
    leader_time_s: float | None = None
    median_time_s: float | None = None
    distance_km: float | None = None
    elevation_gain_m: float | None = None
    relay: bool | None = None
    team_points: float | None = None
    legs: int | None = None
    team_type: str | None = None


class DisciplinePace(BaseModel):
    swim_s_per_100m: float | None = None
    bike_kmh: float | None = None
    run_s_per_km: float | None = None


class AthleteResultItem(BaseModel):
    result_id: int
    event_id: int
    event_title: str
    event_date: str | None = None
    source_name: str
    race_id: int
    distance_name: str
    norm_distance: str | None = None
    distance_m: int | None = None
    place_abs: int | str | None = None
    place_gender: int | str | None = None
    place_age: int | str | None = None
    age_group: str | None = None
    total_finishers: int | None = None
    total_participants: int | None = None
    chip_time_s: float | None = None
    gun_time_s: float | None = None
    time_formatted: str
    pace_formatted: str
    status: str
    points: float | None = None
    bib: int | str | None = None
    rating_points: float | None = None
    rating_reason: str | None = None
    rating_breakdown: RatingBreakdown | None = None
    sport: str | None = None
    splits: list[SplitItem] | None = None
    discipline_pace: DisciplinePace | None = None
    team_name: str | None = None


class PersonalBestItem(BaseModel):
    norm_distance: str
    distance_title: str
    time_s: float
    time_formatted: str
    pace_formatted: str
    event_title: str
    event_date: str | None = None


class RatingPlaceholder(BaseModel):
    status: str = "counted"
    message: str = "Рейтинг за последние 365 дней"
    points: float | None = None
    rank: int | None = None
    starts_count: int = 0
    period_start: str | None = None
    period_end: str | None = None


class SportRatingTotal(BaseModel):
    sport: str
    points: float
    rank: int
    starts_count: int
    best_points: float
    period_start: str
    period_end: str
    rl_points: float | None = None
    rl_divisor: int | None = None
    rl_contribution: float | None = None


class DynamicsPoint(BaseModel):
    date: str
    event_title: str
    norm_distance: str | None = None
    distance_name: str
    time_s: float
    time_formatted: str
    pace_formatted: str
    pace_s_per_km: float | None = None
    swim_s_per_100m: float | None = None
    bike_kmh: float | None = None
    run_s_per_km: float | None = None


class AthleteSummaryResponse(BaseModel):
    athlete: AthleteCandidate
    total_starts: int
    personal_bests: list[PersonalBestItem]
    dynamics: list[DynamicsPoint]
    rating: RatingPlaceholder
    sport_ratings: list[SportRatingTotal] = Field(default_factory=list)
    has_cached_assessment: bool = False


class AdminAthleteDetail(BaseModel):
    id: int
    display_name: str
    first_name: str | None = None
    last_name: str | None = None
    middle_name: str | None = None
    birth_date: str | None = None
    birth_year: int | None = None
    gender: str | None = None
    city: str | None = None
    club: str | None = None
    employee_status: str | None = "presumed"
    employee_since: str | None = None
    employee_until: str | None = None
    is_hidden: bool = False
    excluded_at: str | None = None
    starts_count: int = 0
    results_count: int = 0
    linked_user_id: int | None = None
    linked_username: str | None = None


class AthleteExclusionResponse(BaseModel):
    athlete_id: int
    excluded_at: str | None = None


class AdminAthleteCreate(BaseModel):
    first_name: str
    last_name: str
    middle_name: str | None = None
    birth_date: str | None = None
    birth_year: int | None = None
    gender: str | None = None
    city: str | None = None
    club: str | None = None
    employee_status: EmployeeStatusStr = "presumed"
    employee_since: str | None = None
    employee_until: str | None = None
    is_hidden: bool = False


class AdminAthleteUpdate(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    middle_name: str | None = None
    birth_date: str | None = None
    birth_year: int | None = None
    gender: str | None = None
    city: str | None = None
    club: str | None = None
    employee_status: EmployeeStatusStr | None = None
    employee_since: str | None = None
    employee_until: str | None = None
    is_hidden: bool | None = None


class RosterAmbiguous(BaseModel):
    line: int
    name: str
    candidate_ids: list[int]


class RosterImportResult(BaseModel):
    total: int
    created: int
    updated: int
    ambiguous: list[RosterAmbiguous] = []
    errors: list[str] = []
