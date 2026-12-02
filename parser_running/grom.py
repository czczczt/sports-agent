"""Коннектор grom.place (серверный HTML + JSON во Vue-атрибутах и RaceResult API). Разведка — SOURCES.md.

Список стартов: /?sort=past&page=N -> секции <section data-series> с названием, датой и ссылкой /results/<slug>
Три вида страницы старта:
  A) /results/<slug>/discipline/<имя>                — :initial-rows на странице дисциплины
  B) /results/<slug> -> /competitions/<код>/results/<id> — тот же :initial-rows
  C) /assets/*/config.js c API_BASE + '/KEY'         — JSON RaceResult API (rr-v4 и rr-final)
Колонки ColumnDataK меняются от гонки к гонке, ищем их по ColumnNameK.
"""
from __future__ import annotations

import html
import json
import re
from collections import Counter
from datetime import date
from urllib.parse import quote, unquote

import requests
from bs4 import BeautifulSoup

if __package__:
    from . import http_cache
    from .normalize import infer_place_by, km_from_name, ru_date, to_seconds
else:
    import http_cache
    from normalize import infer_place_by, km_from_name, ru_date, to_seconds

BASE = "https://grom.place"
NOT_RUN = re.compile(r"swim|bike|плав|велос|\bT1\b|\bT2\b|transition", re.I)
SKI = re.compile(r"лыж|\bski", re.I)
RELAY = re.compile(r"эстафет", re.I)
RR_API = re.compile(r"API_BASE\s*=\s*'(https://api\.raceresult\.com/\d+)'")
RR_KEY = re.compile(r"\b(?:final|results)\s*:\s*API_BASE\s*\+\s*'/([A-Z0-9]+)'")
RR_URL = re.compile(r"\bfinal\s*:\s*'(https://api\.raceresult\.com/\d+/[A-Z0-9]+)'")
CONFIG_JS = re.compile(r'src="(?:https://grom\.place)?(/assets/[^"?]*config\.js)(?:\?[^"]*)?"')
NON_PROTOCOL_IDS = {"winners", "search"}
CATALOG_MAX_PAGES = 30
SPLIT_KEYS = (("swim", "Swim"), ("t1", "T1"), ("bike", "Bike"), ("t2", "T2"), ("run", "Run"))
SPLIT_COLUMNS = (("swim", re.compile(r"^swim|плав", re.I)), ("t1", re.compile(r"\bT1\b|^transition\s*1", re.I)),
                 ("bike", re.compile(r"^bike|велос", re.I)), ("t2", re.compile(r"\bT2\b|^transition\s*2", re.I)),
                 ("run", re.compile(r"^run\b|бег", re.I)))
PLACE_COLUMN = "Место среди всех/всего"
PLACE_KEYS = ("OverallRank", "AutoRank", "RankGun", "Rank")


class GromConnector:
    name, base_url, platform, parse_method = "grom", BASE, "grom", "html"

    def __init__(self, *, get=None):
        self._get = get or http_cache.get
        self._catalog_pages: dict[int, list[dict]] = {}

    def catalog_page(self, page: int, *, strict: bool = False) -> list[dict]:
        """Секции каталога прошедших стартов: slug (None без результатов), title, date_begin, category."""
        if page not in self._catalog_pages:
            try:
                text = self._get(self.name, f"{BASE}/?sort=past&page={page}")
            except requests.RequestException:  # E29: страница списка не ответила — работаем с тем, что собрали
                if strict:
                    raise
                return []
            self._catalog_pages[page] = _catalog_entries(text)
        return self._catalog_pages[page]

    def competitions(self, limit: int, skip: int = 0) -> list[dict]:
        found, page = [], 1
        while len(found) < skip + limit:
            entries = [e for e in self.catalog_page(page) if e["slug"] and e["slug"] not in {f["slug"] for f in found}]
            if not entries:
                break
            found += entries
            page += 1
        return [{"external_id": e["slug"], "code": e["slug"], "url": f"{BASE}/results/{e['slug']}",
                 "title": e["title"], "date_begin": e["date_begin"], "category": e["category"]}
                for e in found[skip: skip + limit]]

    def races(self, comp: dict) -> list[dict]:
        h = self._get(self.name, comp["url"])
        out = self._discipline_races(comp, h) or self._competition_races(h) or self._api_races(comp, h)
        self._fill_meta(comp, h, bool(out))
        return out

    def results(self, comp: dict, race: dict) -> tuple[list[dict], int | None]:
        if "_rows" in race:
            data = race.pop("_rows")
        else:
            url = race.get("_url") or f"{comp['url']}/discipline/{race['_path']}"
            data = _initial_rows(self._get(self.name, url))
        sport = _sport(data, comp, race)
        flags = [_is_relay_row(r) for r in data]
        by_name = bool(RELAY.search(race.get("name_raw") or ""))
        if any(flags) and not all(flags) and not by_name:
            raise ValueError("в протоколе смешаны эстафетные и личные строки")
        race["sport"] = sport
        race["race_type"] = "relay" if by_name or any(flags) else "individual"
        if race["race_type"] == "relay":
            race["distance_km"] = None
        rows = _canonical_clubs([_row(r, sport == "triathlon") for r in data])
        if not any(row["place_abs"] for row in rows):
            for row in rows:
                if row["status"] == "NC":
                    row["status"] = "FIN"
        race["place_by"] = infer_place_by(rows)
        race["is_final"] = None
        return rows, None

    def _discipline_races(self, comp: dict, h: str) -> list[dict]:
        out = []
        for d in dict.fromkeys(re.findall(rf'href="{BASE}/results/{re.escape(comp["code"])}/discipline/([^"/]+)"', h)):
            name = unquote(d)
            out.append({"external_id": name, "name_raw": name, "distance_km": _distance_km(name),
                        "race_type": "individual", "place_by": "chip", "_path": d})
        return out

    def _competition_races(self, h: str) -> list[dict]:
        out, seen = [], set()
        for a in BeautifulSoup(h, "lxml").find_all("a", href=True):
            m = re.fullmatch(rf"(?:{BASE})?/competitions/([^/?#]+)/results/([^/?#]+)", a["href"])
            if not m or m.group(2) in NON_PROTOCOL_IDS or m.group(2) in seen:
                continue
            seen.add(m.group(2))
            url = f"{BASE}/competitions/{m.group(1)}/results/{m.group(2)}"
            page = self._get(self.name, url)
            data = _initial_rows(page)
            title = re.search(r"<title>\s*Результаты\s+(.+?)\s*\|", page)
            name = html.unescape(title.group(1)) if title else (_contest_name(data[0]) if data else "") or m.group(2)
            out.append({"external_id": m.group(2), "name_raw": name, "distance_km": _distance_km(name),
                        "race_type": "individual", "place_by": "chip", "_path": quote(m.group(2), safe=""),
                        "_url": url, "_rows": data})
        return out

    def _api_races(self, comp: dict, h: str) -> list[dict]:
        urls = []
        for config in dict.fromkeys(CONFIG_JS.findall(h)):
            text = self._get(self.name, f"{BASE}{config}")
            api = RR_API.search(text)
            if api:
                urls += [f"{api.group(1)}/{key}" for key in RR_KEY.findall(text)]
        if not urls:
            for sub in dict.fromkeys(re.findall(rf'href="{BASE}/results/{re.escape(comp["code"])}/([^"/?#]+)#final"', h)):
                urls += RR_URL.findall(self._get(self.name, f"{comp['url']}/{sub}"))
        out = []
        for url in dict.fromkeys(urls):
            key = url.rsplit("/", 1)[1]
            groups: dict[str, list[dict]] = {}
            for r in _flatten(json.loads(self._get(self.name, url))):
                groups.setdefault(_contest_name(r) or key, []).append(r)
            for name, data in groups.items():
                external_id = f"{key}:{name}".replace("/", "-")
                out.append({"external_id": external_id, "name_raw": name, "distance_km": _distance_km(name),
                            "race_type": "individual", "place_by": "chip", "_path": quote(external_id, safe=""),
                            "_url": comp["url"], "_rows": data})
        return out

    def _fill_meta(self, comp: dict, h: str, has_protocols: bool) -> None:
        s = BeautifulSoup(h, "lxml")
        title = s.title.get_text(strip=True) if s.title else ""
        m = re.search(r"соревнованию\s*(.+?)\s*\|", title)
        found_title, found_date = (m.group(1) if m else None), ru_date(s.get_text(" ", strip=True))
        if has_protocols and not (found_title and found_date):
            entry = self._catalog_entry(comp["code"])
            if entry:
                found_title, found_date = entry["title"] or found_title, entry["date_begin"] or found_date
                comp["category"] = entry["category"]
        comp.update(title=found_title or comp["code"], date_begin=found_date, sport="run")

    def _catalog_entry(self, slug: str) -> dict | None:
        for page in range(1, CATALOG_MAX_PAGES + 1):
            entries = self.catalog_page(page, strict=True)
            if not entries:
                return None
            for entry in entries:
                if entry["slug"] == slug:
                    return entry
        return None


def _catalog_entries(text: str) -> list[dict]:
    out = []
    for section in text.split("<section data-series")[1:]:
        title = re.search(r'competitions__title">([^<]*)', section)
        when = re.search(r'competitions__date">([^<]*)', section)
        category = re.search(r'data-category="([^"]*)"', section)
        slug = re.search(r'href="https://grom\.place/results/([^"/?#]+)"', section)
        out.append({"slug": slug.group(1) if slug else None,
                    "title": html.unescape(title.group(1)).strip() if title else None,
                    "date_begin": ru_date(html.unescape(when.group(1))) if when else None,
                    "category": category.group(1) if category else None})
    return out


def _initial_rows(text: str) -> list[dict]:
    m = re.search(r':initial-rows="([^"]*)"', text)
    return json.loads(html.unescape(m.group(1))) if m else []


def _flatten(payload) -> list[dict]:
    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, dict)]
    if isinstance(payload, dict):
        return [r for v in payload.values() for r in _flatten(v)]
    return []


def _contest_name(r: dict) -> str:
    return str(r.get("Contest.NameShort") or r.get("Contest.Name") or r.get("Race") or "").strip()


def _distance_km(name: str) -> float | None:
    if (km := km_from_name(name)) is not None:
        return km
    m = re.search(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*[kк](?![a-zа-я\d])", name.lower())
    return float(m.group(1).replace(",", ".")) if m else None


def _is_relay_row(r: dict) -> bool:
    return str(r.get("Relay")).lower() in ("yes", "true")


def _sport(data: list[dict], comp: dict, race: dict) -> str:
    col_names = {v for r in data[:50] for k, v in r.items() if k.startswith("ColumnName") and isinstance(v, str)}
    if any(NOT_RUN.search(n) for n in col_names) or any("Swim" in r or "Bike" in r for r in data[:50]):
        return "triathlon"
    if comp.get("category") in ("ski", "skis") or SKI.search(f"{race.get('name_raw') or ''} {comp.get('title') or ''}"):
        return "ski"
    return "run"


def _gender(value) -> str | None:
    s = str(value or "").strip().lower()
    if not s or s.startswith(("mix", "микс")):
        return None
    if s.startswith(("female", "жен", "ж", "f", "w")):
        return "F"
    if s.startswith(("male", "муж", "м", "m")):
        return "M"
    return None


def _birth_year(r: dict) -> int | None:
    v = str(r.get("DateOfBirth") or r.get("Year") or "").strip()
    m = re.fullmatch(r"(\d{4})(?:-\d\d-\d\d.*)?|\d\d[./]\d\d[./](\d{4})", v)
    year = int(m.group(1) or m.group(2)) if m else None
    return year if year and 1900 <= year <= date.today().year else None


def _splits(r: dict, by_name: dict) -> list[dict] | None:
    found = {code: to_seconds(str(r.get(key) or "")) for code, key in SPLIT_KEYS if key in r}
    for column, value in by_name.items():
        for code, pattern in SPLIT_COLUMNS:
            if isinstance(column, str) and pattern.search(column) and code not in found:
                found[code] = to_seconds(str(value or ""))
    return [{"code": code, "time_s": found[code]} for code, _ in SPLIT_KEYS if found.get(code)] or None


def _canonical_clubs(rows: list[dict]) -> list[dict]:
    variants: dict[str, Counter] = {}
    for row in rows:
        if row["club_raw"]:
            variants.setdefault(" ".join(row["club_raw"].casefold().split()), Counter())[row["club_raw"]] += 1
    for row in rows:
        if row["club_raw"]:
            row["club_raw"] = variants[" ".join(row["club_raw"].casefold().split())].most_common(1)[0][0]
    return rows


def _row(r: dict, triathlon: bool = False) -> dict:
    by_name = {r.get(f"ColumnName{i}"): r.get(f"ColumnData{i}") for i in range(1, 60) if f"ColumnName{i}" in r}
    chip = to_seconds(str(by_name.get("Chip Time") or r.get("Time") or r.get("Finish") or "")) or None
    gun = to_seconds(str(by_name.get("Gun Time") or r.get("GunTime") or "")) or None
    splits = _splits(r, by_name) if triathlon else None
    finished = bool(r.get("Finished")) if "Finished" in r else chip is not None
    place_key = next((k for k in PLACE_KEYS if k in r), None)
    place = _rank(by_name[PLACE_COLUMN]) if PLACE_COLUMN in by_name else _rank(r.get(place_key))
    gender = _gender(r.get("Gender") or r.get("Sex")) or _gender(r.get("AgeGroup") or r.get("Category"))  # E25
    if finished:
        status = "FIN" if place else "NC"  # E24: финишировал, но места нет или «-1/-1» — вне зачёта
    elif str(r.get("Finish") or "").strip().upper() in ("DSQ", "DQ"):
        status = "DSQ"
    else:
        status = "DNF" if chip or gun or splits else "DNS"
    age_group = r.get("AgeGroup") or r.get("Category") or None
    return {
        "external_participant_id": str(r.get("Bib")), "bib": r.get("Bib") if isinstance(r.get("Bib"), int) else None,
        # почему: «N.N.» с фамилией = номеру (E26) — чип без участника; место занимает, но человека нет
        "full_name_raw": None if r.get("Firstname") == "N.N." else
        " ".join(x for x in (r.get("Lastname"), r.get("Firstname")) if x) or str(r.get("Name") or "").strip() or None,
        "gender": gender,
        "birth_year": _birth_year(r),
        "club_raw": " ".join(str(r.get("Club") or "").split()) or None, "age_group": age_group,
        "status": status,
        "place_abs": place if status == "FIN" else None,
        "place_gender": _rank(by_name.get("Место по полу/всего")) if status == "FIN" else None,
        "place_age_group": _rank(by_name.get("Место по возрасту/всего")) if status == "FIN" else None,
        "chip_time_s": chip if finished else None, "gun_time_s": gun if finished else None,
        "splits": splits,
    }


def _rank(v) -> int | None:
    """'1/1390' / '2.' / 5 -> число; '-1/-1' (вне зачёта) и пусто -> None."""
    m = re.match(r"\s*(\d+)\s*(?:/|\.|$)", str(v if v is not None else ""))
    return int(m.group(1)) or None if m else None
