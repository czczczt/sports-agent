"""Collect IRONSTAR festivals from the iron-star.com GraphQL API, where clubs are known."""

import re
from datetime import date, datetime, timedelta
from time import sleep

import requests

from app.pipeline.errors import PilotRejected
from parser_running.http_cache import UA
from parser_running.normalize import translit
from parser_running.request_pacing import pace_request

SITE = "https://iron-star.com"
GRAPHQL = f"{SITE}/graphql"
PAGE_LIMIT = 100
FESTIVAL_GAP_DAYS = 2
LEGS = ("swim", "bike", "run")
SPLIT_CODES = ("swim", "t1", "bike", "t2", "run")
STATUSES = {"Q": "FIN", "DNS": "DNS", "DNF": "DNF", "DSQ": "DSQ", "NC": "NC"}
BRAND = re.compile(r"(ЛИГА ТРИАТЛОНА & )?IRONSTAR\b", re.I)
CODE = re.compile(r"(?P<city>[a-z0-9-]{1,150})-(?P<day>\d{8})")

EVENTS_QUERY = """query($p: PaginationInput, $f: Objects, $s: Objects) {
  events: Events(pagination: $p, filter: $f, sort: $s) {
    items { id title url date city }
    pagination { total limit page }
  }
}"""
DETAIL_QUERY = """query($id: String!) {
  event: Event(id: $id) {
    id title url date city result
    distance { title length { type length measure } total }
    offers { id title type }
  }
}"""
PARTICIPANTS_QUERY = """query($id: String!) {
  items: EventParticipants(id: $id) {
    id type users { id team number members { name last_name gender } }
  }
}"""
RESULTS_QUERY = """query($id: Int!, $f: Objects) { results: Results(id: $id, filter: $f) }"""


class Graph:
    def __init__(self, session):
        self.session = session

    def __call__(self, query: str, variables: dict) -> dict:
        pace_request(GRAPHQL, sleep=sleep)
        response = self.session.post(GRAPHQL, json={"query": query, "variables": variables},
                                     timeout=(5, 15), allow_redirects=False)
        response.raise_for_status()
        if response.status_code != 200:
            raise PilotRejected("Unexpected iron-star.com response")
        payload = response.json()
        if payload.get("errors") or not isinstance(payload.get("data"), dict):
            raise PilotRejected("iron-star.com GraphQL error")
        return payload["data"]


def list_events(graph, since: date) -> list[dict]:
    """All site events starting on or after `since`, oldest first."""
    items, page = [], 1
    while True:
        data = graph(EVENTS_QUERY, {"p": {"limit": PAGE_LIMIT, "page": page}, "s": {"date": "asc"},
                                    "f": {">=date": since.strftime("%d.%m.%Y")}})["events"]
        items += data["items"]
        if not data["items"] or len(items) >= data["pagination"]["total"]:
            return items
        page += 1


def _slug(url: str) -> str | None:
    m = re.fullmatch(r"/results/([A-Za-z0-9_-]{1,200})", url or "")
    return m.group(1) if m else None


def _city(raw: str) -> str:
    return re.sub(r"\s*\(.*?\)\s*", " ", raw or "").strip()


def group_festivals(events: list[dict], today: date) -> list[dict]:
    """Published past events of one city, at most two days apart, form one festival."""
    published = sorted(
        ({**e, "_date": datetime.fromisoformat(e["date"]).date()} for e in events
         if _slug(e.get("url")) and e.get("city") and e["date"]),
        key=lambda e: e["_date"])
    festivals = []
    for event in published:
        if event["_date"] >= today:
            continue
        last = next((f for f in festivals if f["city"] == event["city"]
                     and 0 <= (event["_date"] - f["date_end"]).days <= FESTIVAL_GAP_DAYS), None)
        if last is None:
            last = {"city": event["city"], "date_begin": event["_date"], "date_end": event["_date"], "events": []}
            festivals.append(last)
        last["date_end"] = max(last["date_end"], event["_date"])
        last["events"].append(event)
    for festival in festivals:
        city = _city(festival["city"])
        city_slug = re.sub(r"[^a-z0-9]+", "-", translit(city)).strip("-") or "event"
        festival["code"] = f"{city_slug}-{festival['date_begin']:%Y%m%d}"
        brand = next((m[0].upper() for e in festival["events"] if (m := BRAND.match(e["title"]))), None)
        festival["title"] = (f"{brand} {city.upper()} {festival['date_begin'].year}" if brand
                             else festival["events"][0]["title"])
    return festivals


def _seconds(ms) -> float | None:
    return ms / 1000 if type(ms) in (int, float) and ms > 0 else None


def _clean_name(name) -> str | None:
    cleaned = re.sub(r"\s*\((?:elite|элита)\)\s*$", "", str(name or ""), flags=re.I).strip()
    return cleaned or None


def _gender(item: dict) -> str | None:
    if item.get("gender") in ("M", "F"):
        return item["gender"]
    category = str(item.get("category") or "").lower()
    if category.startswith("f") or "женщин" in category:
        return "F"
    return "M" if category.startswith("m") or "мужчин" in category else None


def _splits(stages: list[dict]) -> list[dict] | None:
    found = {s.get("stage"): _seconds(s.get("time")) for s in stages or []}
    return [{"code": code, "time_s": found[code]} for code in SPLIT_CODES if found.get(code)] or None


def _row(item: dict, club: str | None, members: list[dict] | None) -> dict:
    status = STATUSES.get(item.get("status"))
    rank = item.get("rank") or {}
    chip = _seconds(item.get("result"))
    if status == "FIN" and not (chip and rank.get("abs")):
        status = "NC"
    finishing = status == "FIN"
    number = str(item.get("number") or "")
    if status is None or not item.get("id"):
        raise PilotRejected("Invalid iron-star.com result")
    return {
        "external_participant_id": str(item["id"]), "bib": int(number) if number.isdigit() else None,
        "full_name_raw": _clean_name(item.get("name")), "gender": _gender(item),
        "age": None, "birth_year": None, "club_raw": club, "club_source": "protocol" if club else None,
        "status": status, "age_group": item.get("category"),
        "place_abs": rank.get("abs") if finishing else None,
        "place_gender": rank.get("gender") if finishing else None,
        "place_age_group": rank.get("category") if finishing else None,
        "chip_time_s": chip if finishing else None, "gun_time_s": None,
        "splits": None if members is not None else _splits(item.get("result_data")),
        **({"members": members} if members else {}),
    }


def _relay_members(item: dict, genders: dict) -> list[dict] | None:
    stages = item.get("result_data") or []
    names = list(dict.fromkeys(s["participant"] for s in stages if s.get("participant")))
    members = []
    for index, name in enumerate(names):
        mine = [s for s in stages if s.get("participant") == name]
        members.append({
            "external_participant_id": f"{item['id']}-{index}", "full_name_raw": name,
            "gender": genders.get(name), "club_raw": None, "birth_year": None,
            "legs": sum(1 for s in mine if s.get("stage") in LEGS), "splits": _splits(mine)})
    return members if sum(m["legs"] for m in members) == len(LEGS) else None


def _participants(graph, slug: str) -> dict[int, dict]:
    out = {}
    for group in graph(PARTICIPANTS_QUERY, {"id": slug})["items"] or []:
        clubs, genders = {}, {}
        for user in group["users"]:
            if user.get("number") and user.get("team"):
                clubs[user["number"]] = user["team"].strip()
            for member in user.get("members") or []:
                genders[f"{member.get('last_name')} {member.get('name')}"] = member.get("gender")
        out[group["id"]] = {"clubs": clubs, "genders": genders}
    return out


def _is_triathlon(detail: dict) -> bool:
    parts = (detail.get("distance") or {}).get("length") or []
    return {part.get("type") for part in parts if part.get("measure") in ("km", "m")} >= set(LEGS)


def _distance_km(detail: dict) -> float | None:
    distance = detail["distance"]
    total = ((distance.get("total") or {}).get("length") or [None])[0]
    if type(total) in (int, float) and total > 0:
        return float(total)
    parts = [p["length"] for p in distance["length"] if p.get("measure") == "km" and p.get("length")]
    return round(sum(parts), 3) or None


def _event_races(graph, event: dict) -> list[dict]:
    slug = _slug(event["url"])
    detail = graph(DETAIL_QUERY, {"id": slug})["event"]
    if not detail or not detail.get("result") or not _is_triathlon(detail):
        return []
    participants = _participants(graph, slug)
    races = []
    for offer in detail["offers"]:
        relay = offer.get("type") == "relay"
        data = graph(RESULTS_QUERY, {"id": offer["id"], "f": {}})["results"] or {}
        items = data.get("items") or []
        if not items:
            continue
        known = participants.get(offer["id"], {"clubs": {}, "genders": {}})
        rows = [_row(item, None if relay else known["clubs"].get(item.get("number")),
                     _relay_members(item, known["genders"]) if relay else None) for item in items]
        name = f"{detail['title']} ЭСТАФЕТА" if relay else detail["title"]
        races.append({"race": {
            "external_id": str(offer["id"]), "name_raw": name, "sport": "triathlon",
            "race_type": "relay" if relay else "individual", "place_by": "chip",
            "distance_km": _distance_km(detail), "is_final": True, "total_count": len(rows),
            "source_discipline": "triathlon-relay" if relay else "triathlon", "url": f"{SITE}{detail['url']}"},
            "rows": rows})
    return races


def fetch_event(event_code: str) -> dict:
    """Collect one iron-star.com festival: individual and relay triathlon protocols with clubs."""
    match = CODE.fullmatch(event_code) if isinstance(event_code, str) else None
    if not match:
        raise PilotRejected("Invalid iron-star.com event code")
    begin = datetime.strptime(match["day"], "%Y%m%d").date()
    with requests.Session() as session:
        session.headers.update(UA)
        graph = Graph(session)
        try:
            festival = next((f for f in group_festivals(list_events(graph, begin - timedelta(days=1)), date.today())
                             if f["code"] == event_code), None)
            if festival is None:
                raise PilotRejected("iron-star.com festival has no published results")
            races, seen = [], set()
            for event in festival["events"]:
                for item in _event_races(graph, event):
                    if item["race"]["external_id"] in seen:
                        raise PilotRejected("Duplicate iron-star.com race")
                    seen.add(item["race"]["external_id"])
                    races.append(item)
        except PilotRejected:
            raise
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise PilotRejected("Invalid or incomplete iron-star.com response") from exc
    if not races:
        raise PilotRejected("No final iron-star.com triathlon protocols")
    comp = {"external_id": event_code, "code": event_code, "title": festival["title"],
            "date_begin": festival["date_begin"].isoformat(), "date_end": festival["date_end"].isoformat(),
            "place": _city(festival["city"]), "sport": "triathlon", "url": f"{SITE}{festival['events'][0]['url']}"}
    return {"competition": comp, "races": races}
