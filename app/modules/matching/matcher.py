"""Оценка соответствия строки протокола карточке спортсмена (SPEC v1.3 §8.2)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher
from typing import Any, Literal

from app.core.names import norm_name
from app.modules.athletes.service import is_dummy_club

WEIGHTS = {"surname": 0.40, "first_name": 0.25, "patronymic": 0.05, "birth": 0.20, "city": 0.05, "club": 0.05}
DEFAULT_AUTO_THRESHOLD = 0.90
DEFAULT_REVIEW_THRESHOLD = 0.75
MAX_CANDIDATES = 5
SWAP_MIN_SIMILARITY = 0.8
MIN_SURNAME_SIMILARITY = 0.85
NAME_ONLY_SCORE_CAP = 0.85
MIN_FIRST_NAME_SIMILARITY = 0.75
DIMINUTIVE_SIMILARITY = 0.9
INITIAL_SIMILARITY = 0.8
CHILD_MAX_AGE = 12

_DIGRAPHS = (
    ("shch", "щ"), ("sch", "щ"), ("zh", "ж"), ("kh", "х"), ("ts", "ц"), ("ch", "ч"), ("sh", "ш"),
    ("yu", "ю"), ("ya", "я"), ("yo", "е"), ("ye", "е"), ("ju", "ю"), ("ja", "я"),
)
_LATIN = {
    "a": "а", "b": "б", "c": "к", "d": "д", "e": "е", "f": "ф", "g": "г", "h": "х", "i": "и", "j": "и",
    "k": "к", "l": "л", "m": "м", "n": "н", "o": "о", "p": "п", "q": "к", "r": "р", "s": "с", "t": "т",
    "u": "у", "v": "в", "w": "в", "x": "кс", "y": "и", "z": "з",
}


def to_cyrillic(text: str | None) -> str:
    """Латиница -> кириллица по упрощённой схеме; кириллица остаётся как есть."""
    value = (text or "").lower()
    for latin, cyrillic in _DIGRAPHS:
        value = value.replace(latin, cyrillic)
    return "".join(_LATIN.get(ch, ch) for ch in value)


def fold(text: str | None) -> str:
    """Каноническая форма для сравнения: кириллица, е вместо ё, и вместо й."""
    return to_cyrillic(text).replace("ё", "е").replace("й", "и")


def name_similarity(left: str | None, right: str | None) -> float | None:
    """Похожесть двух слов 0..1 после транслитерации; None, если одного из слов нет."""
    if not left or not right:
        return None
    return SequenceMatcher(None, fold(left), fold(right)).ratio()


_DIMINUTIVE_GROUPS = (
    ("александр", "александра", "саша", "шура", "санек", "сашка"),
    ("алексей", "леша", "алеша", "леха"),
    ("евгений", "евгения", "женя"),
    ("михаил", "миша", "мишка"),
    ("владимир", "вова", "володя", "вовка"),
    ("дмитрий", "дима", "митя"),
    ("татьяна", "таня"),
    ("екатерина", "катя", "катюша"),
    ("иван", "ваня"),
    ("анастасия", "настя", "стася"),
    ("мария", "маша", "маня"),
    ("наталья", "наталия", "наташа"),
    ("елена", "лена", "алена"),
    ("ольга", "оля"),
    ("анна", "аня", "анюта"),
    ("сергей", "сережа", "серега"),
    ("николай", "коля"),
    ("андрей", "андрюша"),
    ("павел", "паша"),
    ("юлия", "юля"),
    ("виктор", "витя"),
    ("виктория", "вика"),
    ("василий", "вася"),
    ("константин", "костя"),
    ("игорь", "игорек"),
    ("валентина", "валя"),
    ("светлана", "света"),
    ("ирина", "ира"),
    ("галина", "галя"),
    ("людмила", "люда", "мила"),
    ("надежда", "надя"),
    ("григорий", "гриша"),
    ("петр", "петя"),
    ("геннадий", "гена"),
    ("федор", "федя"),
    ("денис", "деня"),
    ("артем", "тема"),
    ("максим", "макс"),
    ("роман", "рома"),
    ("тимофей", "тима"),
    ("степан", "стёпа", "степа"),
    ("борис", "боря"),
    ("вячеслав", "слава"),
    ("олег", "олежа"),
    ("кирилл", "кира"),
    ("георгий", "жора"),
    ("валерий", "валера"),
    ("леонид", "леня"),
    ("ксения", "ксюша"),
    ("дарья", "даша"),
    ("полина", "поля"),
    ("александра", "саша", "шура"),
)


def _group_index() -> dict[str, set[int]]:
    index: dict[str, set[int]] = {}
    for number, group in enumerate(_DIMINUTIVE_GROUPS):
        for name in group:
            index.setdefault(fold(name), set()).add(number)
    return index


_DIMINUTIVES = _group_index()


def first_name_similarity(left: str | None, right: str | None, allow_initial: bool = False) -> float | None:
    """Похожесть имён: уменьшительные считаются почти равными, одна буква — только при allow_initial."""
    if not left or not right:
        return None
    a, b = fold(left), fold(right)
    if a == b:
        return 1.0
    if len(a) == 1 or len(b) == 1:
        return INITIAL_SIMILARITY if allow_initial and a[0] == b[0] else 0.0
    if _DIMINUTIVES.get(a, set()) & _DIMINUTIVES.get(b, set()):
        return DIMINUTIVE_SIMILARITY
    return SequenceMatcher(None, a, b).ratio()


def name_tokens(full_name: str | None) -> list[str]:
    return re.findall(r"[a-zа-яё0-9'-]+", (full_name or "").lower())


NameVariant = tuple[str, str | None, str | None]


def _tagged_variants(tokens: list[str]) -> list[tuple[NameVariant, bool]]:
    if not tokens:
        return []
    if len(tokens) == 1:
        return [((tokens[0], None, None), False)]
    rest = " ".join(tokens[2:]) or None
    return [((tokens[0], tokens[1], rest), False), ((tokens[1], tokens[0], rest), True)]


def name_variants(tokens: list[str]) -> list[NameVariant]:
    """Варианты (фамилия, имя, отчество): порядок слов в протоколах не гарантирован."""
    return [variant for variant, _ in _tagged_variants(tokens)]


def search_keys(full_name: str | None) -> list[str]:
    """Ключи name_key для pg_trgm-поиска: как написано и в кириллице."""
    keys = [norm_name(full_name), norm_name(to_cyrillic(full_name))]
    return list(dict.fromkeys(key for key in keys if key))


@dataclass(frozen=True)
class RowInfo:
    name: str
    gender: str | None = None
    birth_date: date | None = None
    birth_year: int | None = None
    derived_years: tuple[int, int] | None = None
    city: str | None = None
    sber: bool = False
    club: str | None = None

    @property
    def has_birth(self) -> bool:
        return self.birth_date is not None or self.birth_year is not None or self.derived_years is not None

    @property
    def year_bounds(self) -> tuple[int, int] | None:
        if self.birth_date is not None:
            return self.birth_date.year, self.birth_date.year
        if self.birth_year is not None:
            return self.birth_year, self.birth_year
        return self.derived_years

    @property
    def year_window(self) -> tuple[int, int] | None:
        bounds = self.year_bounds
        if bounds is None or self.derived_years is not None:
            return bounds
        return bounds[0] - 1, bounds[1] + 1


@dataclass(frozen=True)
class Candidate:
    athlete_id: int
    display_name: str
    first_name: str | None = None
    last_name: str | None = None
    middle_name: str | None = None
    gender: str | None = None
    birth_date: date | None = None
    birth_year: int | None = None
    city: str | None = None
    aliases: tuple[str, ...] = ()
    club: str | None = None

    @property
    def year(self) -> int | None:
        return self.birth_date.year if self.birth_date is not None else self.birth_year

    def tagged_variants(self) -> list[tuple[NameVariant, bool]]:
        """Варианты имени кандидата с признаком перестановки фамилии и имени."""
        result: list[tuple[NameVariant, bool]] = []
        if self.last_name and self.first_name:
            middle = (self.middle_name or "").lower() or None
            result.append(((self.last_name.lower(), self.first_name.lower(), middle), False))
        for full_name in (self.display_name, *self.aliases):
            result.extend(_tagged_variants(name_tokens(full_name)))
        return result

    def variants(self) -> list[NameVariant]:
        return [variant for variant, _ in self.tagged_variants()]


@dataclass(frozen=True)
class Score:
    athlete_id: int
    score: float
    breakdown: dict[str, float]
    tolerant: bool = False
    year_off: bool = False

    @property
    def fields_used(self) -> int:
        return len(self.breakdown)

    def as_json(self) -> dict[str, Any]:
        return {"athlete_id": self.athlete_id, "score": round(self.score, 4), "breakdown": self.breakdown,
                "tolerant": self.tolerant, "year_off": self.year_off, "fields_used": self.fields_used}


@dataclass
class Decision:
    action: Literal["auto", "pending", "none"]
    best: Score | None = None
    candidates: list[Score] = field(default_factory=list)


def row_info(row: dict[str, Any], event_year: int | None, sber: bool) -> RowInfo:
    """Собирает RowInfo; год, выведенный из возраста, хранится интервалом [E-age-1, E-age]."""
    birth_date = row.get("birth_date")
    if isinstance(birth_date, str):
        try:
            birth_date = date.fromisoformat(birth_date[:10])
        except ValueError:
            birth_date = None
    year = row.get("birth_year")
    derived = None
    age = row.get("age")
    if year is None and birth_date is None and age is not None and event_year is not None:
        derived = (event_year - age - 1, event_year - age)
    gender = row.get("gender")
    return RowInfo(
        name=row.get("full_name_raw") or "", gender=gender if gender in {"M", "F"} else None,
        birth_date=birth_date, birth_year=year, derived_years=derived, city=row.get("city"), sber=sber,
        club=row.get("club_raw"),
    )


def _best_name_parts(row: RowInfo, candidate: Candidate) -> dict[str, float] | None:
    best: tuple[float, dict[str, float]] | None = None
    row_year = row.year_bounds
    exact_year = row_year is not None and row_year[0] == row_year[1] == candidate.year
    for (r_sur, r_first, r_pat), r_swapped in _tagged_variants(name_tokens(row.name)):
        for (c_sur, c_first, c_pat), c_swapped in candidate.tagged_variants():
            if r_swapped and c_swapped:
                continue
            surname = name_similarity(r_sur, c_sur)
            if surname is None or surname < MIN_SURNAME_SIMILARITY:
                continue
            first = first_name_similarity(r_first, c_first, allow_initial=exact_year and surname == 1.0)
            if first is not None and first < MIN_FIRST_NAME_SIMILARITY:
                continue
            parts = {"surname": surname, "first_name": first, "patronymic": name_similarity(r_pat, c_pat)}
            present = {key: value for key, value in parts.items() if value is not None}
            if (r_swapped or c_swapped) and any(
                value < SWAP_MIN_SIMILARITY for key, value in present.items() if key != "patronymic"
            ):
                continue
            weight = sum(WEIGHTS[key] for key in present)
            total = sum(WEIGHTS[key] * value for key, value in present.items()) / weight
            if best is None or total > best[0]:
                best = (total, present)
    return best[1] if best else None


def _birth_part(row: RowInfo, candidate: Candidate) -> tuple[float | None, bool, bool] | None:
    bounds, year = row.year_bounds, candidate.year
    if bounds is None or year is None:
        return None, False, False
    low, high = bounds
    distance = 0 if low <= year <= high else min(abs(year - low), abs(year - high))
    if distance > (0 if row.derived_years is not None else 1):
        return None
    if row.birth_date is not None and candidate.birth_date is not None:
        return (1.0 if row.birth_date == candidate.birth_date else 0.5), False, distance == 1
    if row.derived_years is not None:
        return 0.8, year != high, False
    return (1.0 if distance == 0 else 0.5), False, distance == 1


def _has_club(club: str | None) -> bool:
    return bool(club) and not is_dummy_club(club)


_AGE_RANGE = re.compile(r"(\d{1,2})\s*[-–—]\s*(\d{1,2})\s*лет")
_AGE_UPTO = re.compile(r"до\s*(\d{1,2})\s*лет")
_CHILD_WORDS = re.compile(r"\bдетск|\bдети\b|\bkids?\b|мальчик|девочк|малыш|кроха")


def is_child_row(row: dict[str, Any], event_year: int | None) -> bool:
    """Ребёнок: возраст <= 12 (колонка или год рождения) либо детская метка в группе/названии заезда."""
    age = row.get("age")
    if isinstance(age, int) and age <= CHILD_MAX_AGE:
        return True
    birth_date = row.get("birth_date")
    year = row.get("birth_year") or (int(str(birth_date)[:4]) if birth_date else None)
    if age is None and year and event_year and event_year - year <= CHILD_MAX_AGE:
        return True
    label = f"{row.get('age_group') or ''} {row.get('race_name') or ''}".lower().replace("ё", "е")
    if _CHILD_WORDS.search(label):
        return True
    ranges = [int(m.group(2)) for m in _AGE_RANGE.finditer(label)] + [int(m.group(1)) for m in _AGE_UPTO.finditer(label)]
    return any(upper <= CHILD_MAX_AGE for upper in ranges)


def score_candidate(row: RowInfo, candidate: Candidate) -> Score | None:
    """Оценка 0..1 по полям, присутствующим с обеих сторон; None при жёстком отказе."""
    if row.gender and candidate.gender and row.gender != candidate.gender:
        return None
    birth = _birth_part(row, candidate)
    if birth is None:
        return None
    parts = _best_name_parts(row, candidate)
    if parts is None:
        return None
    value, tolerant, year_off = birth
    if value is not None:
        parts["birth"] = value
    if row.city and candidate.city:
        parts["city"] = 1.0 if fold(row.city) == fold(candidate.city) else 0.0
    if _has_club(row.club) and _has_club(candidate.club):
        parts["club"] = 1.0 if fold(row.club) == fold(candidate.club) else 0.0
    weight = sum(WEIGHTS[key] for key in parts)
    score = sum(WEIGHTS[key] * item for key, item in parts.items()) / weight
    if not parts.keys() & {"birth", "city", "club"}:
        score = min(score, NAME_ONLY_SCORE_CAP)
    return Score(candidate.athlete_id, score, {key: round(item, 4) for key, item in parts.items()},
                 tolerant=tolerant, year_off=year_off)


def rank_candidates(row: RowInfo, candidates: list[Candidate]) -> list[Score]:
    """Оценивает кандидатов, отбрасывает жёсткие отказы, оставляет топ-5 по убыванию оценки."""
    scores = [score for candidate in candidates if (score := score_candidate(row, candidate)) is not None]
    scores.sort(key=lambda item: (-item.score, item.athlete_id))
    return scores[:MAX_CANDIDATES]


def decide(
    row: RowInfo, scores: list[Score], auto: float = DEFAULT_AUTO_THRESHOLD,
    review: float = DEFAULT_REVIEW_THRESHOLD,
) -> Decision:
    """Автопривязка только при единственном уверенном кандидате и данных о рождении в строке; спорное уходит в модерацию."""
    review = min(review, auto)
    viable = [item for item in scores if item.score >= review]
    if not viable:
        return Decision("none")
    best = viable[0]
    confident = sum(item.score >= auto for item in scores)
    ambiguous_tolerance = best.tolerant and len(viable) > 1
    if (best.score >= auto and confident == 1 and "birth" in best.breakdown and not best.year_off
            and not ambiguous_tolerance):
        return Decision("auto", best, viable)
    return Decision("pending", best, viable)
