"""Discover event codes from public catalog pages without fetching result rows."""

import hashlib
import json
import re
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup

from app.core.names import norm_name
from app.pipeline import ironstarsite, myrunstats, racetime, resultszone, russialoppet, toplist, tristats
from app.pipeline.errors import PilotRejected
from app.pipeline.sources import SourceCode
from parser_running.grom import CATALOG_MAX_PAGES, GromConnector
from parser_running.http_cache import UA
from parser_running.normalize import ru_date
from parser_running.request_pacing import pace_request

EVENT_CODE_PATTERN = r"^[a-zA-Z0-9_-]{1,200}$"
DISCOVERY_WINDOW = timedelta(days=30)
_MONTHS = dict(zip("янв фев мар апр май июн июл авг сен окт ноя дек".split(), range(1, 13)))
_MYFINISH_INDEX = "https://www.ski66.ru/app/res/"
_MYRUNSTATS_EVENTS = "https://myrunstats.ru/api/v1/events"
_ORGEO_ARCHIVE = "https://orgeo.ru/event/archive"
_PROBEG_CALENDAR = "https://probeg.org/races/"


def _get(session, url, *, params=None):
    for attempt in range(2):
        pace_request(url)
        try:
            response = session.get(url, params=params, timeout=(5, 15), allow_redirects=False)
            break
        except (requests.Timeout, requests.ConnectionError):
            if attempt == 1:
                raise
    response.raise_for_status()
    if response.status_code != 200:
        raise PilotRejected("Unexpected catalog response")
    return response


def _soup(session, url, *, params=None):
    return BeautifulSoup(_get(session, url, params=params).content, "html.parser")


def _russian_day(label: str, year: int) -> date:
    day, month = label.lower().split()
    return date(year, _MONTHS[month.rstrip(".")[:3]], int(day))


def _triathlon_news(session, since, until):
    # This is the same unpaginated feed the public news page requests.
    records = _get(session, tristats.BASE + "/api/news").json()
    if not isinstance(records, list) or not any(item.get("Type") == "race" for item in records):
        raise PilotRejected("TriStats catalog contains no race entries")
    for entry in records:
        if entry.get("Type") != "race" or entry.get("Country") != "RUS":
            continue
        route = entry["Url"]
        if not route.startswith("/"):
            raise PilotRejected("Invalid TriStats catalog link")
        if route.count("/") != 4 or "__" in route:
            continue
        code = "__".join(route[1:].split("/"))
        match = tristats.EVENT_CODE.fullmatch(code)
        if match:
            day = _russian_day(entry["Date"], int(match[4]))
            # Do not keep athlete names or times from the headlines in the catalog.
            yield code, day, (route, entry.get("Name"))


def _racetime_calendar(session, since, until):
    soup = _soup(session, racetime.BASE_URL + "/")
    links = soup.select("figure.media .media-header a[href]")
    if not links:
        raise PilotRejected("RaceTime calendar contains no race cards")
    for link in links:
        card = link.find_parent("figure")
        sport = card.select_one(".media-subheader > div")
        match = re.fullmatch(r"/([A-Za-z0-9_-]{1,200})/?", link["href"])
        if not match or sport is None or sport.get_text(" ", strip=True).casefold() not in racetime._SPORT:
            continue
        heading = card.find_previous(string=re.compile(r"^\s*20\d{2}\s*$"))
        day = card.select_one(".day")
        month = card.select_one(".month")
        if heading is None or day is None or month is None:
            raise PilotRejected("Missing RaceTime calendar date")
        date_label = f"{day.get_text(strip=True)} {month.get_text(strip=True)}"
        yield match[1], _russian_day(date_label, int(heading.strip())), link.get_text(" ", strip=True)


class Catalog(dict):
    error: str | None = None


def _myfinish_index(session, since, until, *, catalog):
    failures = []
    found = {}
    for label, reader in (("Ski66", _ski66_index), ("ARTA Sport", _arta_index)):
        entries = iter(reader(session, since, until))
        while True:
            try:
                code, day, metadata = next(entries)
            except StopIteration:
                break
            except (requests.RequestException, PilotRejected, ValueError, KeyError) as exc:
                failures.append((label, exc))
                break
            if code in found and day != found[code]:
                raise PilotRejected("Conflicting MyFinish event dates")
            if code not in found:
                found[code] = day
                yield code, day, metadata
    if failures:
        if not any(since <= day <= until for day in found.values()):
            raise failures[0][1]
        failed = ", ".join(label for label, _ in failures)
        catalog.error = f"MyFinish: неполный каталог ({failed}). Повторите сбор."


def _arta_index(session, since, until):
    base = "https://arta-sport.ru"
    archive = "/galereya-meropriyatiy/"
    for page in range(1, 11):
        soup = _soup(session, base + archive, params={"page": page} if page > 1 else None)
        cards = soup.select(".event-body")
        if not cards:
            raise PilotRejected("Missing ARTA Sport event cards")
        for card in cards:
            label = card.select_one(".event-date")
            start = ru_date(label.get_text(" ", strip=True)) if label else None
            link = card.select_one("h3 a[href]")
            if not start or not link or not re.fullmatch(r"/event_?[0-9]+[.]html", link["href"]):
                raise PilotRejected("Invalid ARTA Sport event card")
            day = date.fromisoformat(start)
            if since <= day <= until:
                event = _soup(session, base + link["href"])
                for anchor in event.select("a[href]"):
                    match = re.fullmatch(r"https://new[.]myfinish[.]info/([1-9][0-9]{0,17})/?", anchor["href"])
                    if match:
                        yield match[1], day, (anchor["href"], link.get_text(" ", strip=True))
        if day < since or not soup.select_one(f'a[href="{archive}?page={page + 1}"]'):
            return
    raise PilotRejected("ARTA Sport catalog pagination limit exceeded")


def _ski66_index(session, since, until):
    # Ski66 publishes dated links to MyFinish protocols for regional starts.
    for page in range(1, 11):
        soup = _soup(session, _MYFINISH_INDEX, params={"page": page} if page > 1 else None)
        dated_rows = 0
        last_day = None
        for row in soup.select("tr"):
            first = row.find("td")
            value = first.get_text(" ", strip=True) if first else ""
            if not re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", value):
                continue
            dated_rows += 1
            last_day = datetime.strptime(value, "%d.%m.%Y").date()
            for link in row.select("a[href]"):
                url = urlsplit(link["href"])
                match = re.fullmatch(r"/([1-9][0-9]{0,17})/?", url.path)
                if url.scheme == "https" and url.netloc == "new.myfinish.info" and match:
                    yield match[1], last_day, (link["href"], row.get_text(" ", strip=True))
        if not dated_rows:
            raise PilotRejected("MyFinish reference catalog contains no dated entries")
        if last_day < since or not soup.select_one(f'a[href*="page={page + 1}"]'):
            return
    raise PilotRejected("MyFinish reference catalog pagination limit exceeded")


def _myrunstats_catalog(session, since, until):
    total = None
    size = 100
    for page in range(1, 101):
        payload = _get(session, _MYRUNSTATS_EVENTS, params={"page": page, "size": size}).json()
        items, count = payload["items"], payload["total"]
        if (type(count) is not int or count < 0 or total not in (None, count)
                or payload["page"] != page or payload["size"] != size
                or not isinstance(items, list) or len(items) != min(size, max(0, count - (page - 1) * size))):
            raise PilotRejected("Incomplete or inconsistent MyRunStats catalog")
        total = count
        for item in items:
            if myrunstats.is_published_running_event(item):
                yield str(item["event_id"]), date.fromisoformat(item["event_date"]), (
                    item["event_name"], item.get("distances"),
                )
        if page * size >= total:
            return
    raise PilotRejected("MyRunStats catalog pagination limit exceeded")


def _grom_catalog(session, since, until):
    def get(_source, url):
        return _get(session, url).content.decode("utf-8")

    connector = GromConnector(get=get)
    for page in range(1, CATALOG_MAX_PAGES + 1):
        entries = connector.catalog_page(page, strict=True)
        if not entries:
            if page == 1:
                raise PilotRejected("Grom catalog contains no race cards")
            return
        for entry in entries:
            if entry["slug"]:
                if not entry["date_begin"]:
                    raise PilotRejected("Missing Grom catalog date")
                yield entry["slug"], date.fromisoformat(entry["date_begin"]), entry
        dates = [date.fromisoformat(entry["date_begin"]) for entry in entries if entry["date_begin"]]
        if dates and max(dates) < since:
            return
    raise PilotRejected("Grom catalog pagination limit exceeded")


def _ironstarsite_catalog(session, since, until):
    graph = ironstarsite.Graph(session)
    events = ironstarsite.list_events(graph, since - timedelta(days=ironstarsite.FESTIVAL_GAP_DAYS))
    for festival in ironstarsite.group_festivals(events, until):
        yield festival["code"], festival["date_end"], [event["id"] for event in festival["events"]]


def _probeg_calendar(session, since, until):
    for page in range(1, 21):
        soup = _soup(session, _PROBEG_CALENDAR, params={"date_region": 2, "page": page})
        cards = soup.select("article.calendar-item.past")
        if not cards:
            raise PilotRejected("ПроБЕГ calendar contains no past race cards")
        dates = []
        for card in cards:
            heading = card.select_one('h3 a[href^="/event/"]')
            label = card.select_one(".when-line")
            day = ru_date(label.get_text(" ", strip=True)) if label else None
            match = re.fullmatch(r"/event/([1-9][0-9]{0,17})/", heading["href"]) if heading else None
            if day is None or match is None:
                raise PilotRejected("Invalid ПроБЕГ calendar entry")
            dates.append(date.fromisoformat(day))
            protocols = sorted({link["href"] for link in card.select('a[href^="/race/"]')})
            if protocols:
                yield match[1], dates[-1], (heading.get_text(" ", strip=True), protocols)
        if min(dates) < since or not soup.select_one(f'a[href*="page={page + 1}"]'):
            return
    raise PilotRejected("ПроБЕГ calendar pagination limit exceeded")


def _orgeo_archive(session, since, until):
    for page in range(1, 31):
        path = "?redirected" if page == 1 else f"/redirected//EventView_page/{page}"
        soup = _soup(session, _ORGEO_ARCHIVE + path)
        rows = soup.select("tr.items")
        if not rows:
            raise PilotRejected("Orgeo archive contains no race cards")
        dates = []
        for row in rows:
            link = row.select_one('td.td_block > a[href^="/event/"]')
            marker = row.select_one(".icon_sport_i[title]")
            label = link.select_one("b.visible-xs-inline") if link else None
            if label is None or marker is None:
                raise PilotRejected("Invalid Orgeo archive entry")
            day_label = re.search(r"\d{2}\.\d{2}\.\d{4}", label.get_text(" ", strip=True))
            if not day_label:
                raise PilotRejected("Missing Orgeo archive date")
            day = datetime.strptime(day_label[0], "%d.%m.%Y").date()
            dates.append(day)
            code = link["href"].removeprefix("/event/").rstrip("/")
            title = link.get_text(" ", strip=True)
            if (marker["title"].casefold().startswith(("бег", "лыжные гонки", "триатлон"))
                    and not re.search(r"по техник[еи] северной ходьбы", title.casefold())):
                yield code, day, title
        if min(dates) < since or not soup.select_one(f'a[href$="EventView_page/{page + 1}"]'):
            return
    raise PilotRejected("Orgeo archive pagination limit exceeded")


def _resultszone_catalog(session, since, until):
    payload = resultszone._data(_get(session, resultszone.BASE_URL + "/").text, "events")["events"]
    if not isinstance(payload, list) or not payload:
        raise PilotRejected("Results.zone catalog contains no race cards")
    for event in payload:
        if event["sport"] in resultszone._SPORT and event.get("races"):
            yield event["slug"], date.fromisoformat(event["date_start"]), (event["name"], event["races"])


def _toplist_calendar(session, since, until):
    endpoint = toplist.BASE + "/api/calendar/"
    size = 100

    def page(offset, expected_total=None):
        data = _get(session, endpoint, params={"from": offset, "length": size}).json()
        total, races = data["total"], data["races"]
        if (type(total) is not int or not 0 <= total <= 100_000 or expected_total not in (None, total)
                or data["from"] != offset or not isinstance(races, list)
                or len(races) != min(size, max(0, total - offset))):
            raise PilotRejected("Incomplete or inconsistent TopList calendar")
        return total, races

    total, first = page(0)
    if not first:
        return
    for offset in range((total - 1) // size * size, -1, -size):
        races = page(offset, total)[1] if offset else first
        days = [date.fromisoformat(race.get("endDate") or race["beginDate"]) for race in races]
        for race, day in zip(races, days, strict=True):
            if (race.get("kindOfSport") or {}).get("id") == 10 and (race.get("resultsCount") or 0) > 0:
                yield str(race["id"]), day, (race["name"], race["resultsCount"])
        if min(days) < since:
            return


def _russialoppet_catalog(session, since, until):
    base = russialoppet.BASE
    index = _soup(session, base + "/results/")
    seasons = {int(match[1]) for link in index.select("a[href]")
               if (match := re.fullmatch(r"/results/(20\d{2})/", link["href"]))}
    if not seasons:
        raise PilotRejected("Russialoppet results index contains no seasons")
    for year in sorted(seasons & set(range(since.year, until.year + 2))):
        calendar = _soup(session, f"{base}/events/{year}/")
        dated = {}
        for event in calendar.select("article.event-row"):
            name, when = event.select_one("a.event-name"), event.select_one("time[datetime]")
            if name and when:
                dated.setdefault(norm_name(name.get_text(" ", strip=True)), []).append(date.fromisoformat(when["datetime"]))
        if not dated:
            raise PilotRejected("Russialoppet calendar contains no dated races")
        protocols = _soup(session, f"{base}/results/{year}/")
        for link in protocols.select("a.rl-results__link[href]"):
            event = re.fullmatch(rf"/results/{year}/([1-9][0-9]{{0,9}})/", link["href"])
            name = link.select_one(".rl-results__name")
            count = link.select_one(".rl-results__count")
            if event and name and count:
                title = name.get_text(" ", strip=True)
                dates = dated.get(norm_name(title), [])
                if len(dates) == 1:
                    yield f"{year}-{event[1]}", dates[0], (title, count.get_text(" ", strip=True))


def sbr_date(text, season_start, *, card=False):
    match = re.search((r"\(" if card else "") + r"(\d{1,2}) ([А-Яа-я]{3,8})\.?(?: (20\d\d))?,", text)
    if not match:
        return None
    label = match[2].lower()
    month = 5 if label == "мая" else _MONTHS.get(label[:3])
    if month is None:
        return None
    year = int(match[3]) if match[3] else season_start + (month < 7)
    return date(year, month, int(match[1]))


def _sbr_calendar(session, since, until):
    # Race IDs are already in the season calendar, alongside the local race dates.
    for year in range(since.year - (since.month < 7), until.year + (until.month >= 7)):
        url = f"https://biathlonrus.com/sorevnovaniya/rossiyskie/all/{year}-{year + 1}/"
        page = _soup(session, url)
        links = page.find_all("a", href=re.compile(r"^/sorevnovaniya/races/[0-9]+/$"))
        if not links:
            raise PilotRejected("СБР: в календаре нет ссылок на гонки, проверьте сезон")
        for link in links:
            if re.search(r"\bотмен(?:а|[её]н[аоы]?)\b", link.get_text(" ", strip=True), re.I):
                continue
            day = None
            for node in link.next_elements:
                if getattr(node, "name", None) == "a":
                    break
                if isinstance(node, str) and (day := sbr_date(node, year)):
                    break
            if day is None:
                raise PilotRejected("СБР: пропущена дата гонки")
            yield link["href"].split("/")[-2], day, link.get_text(" ", strip=True)


CATALOG_READERS = {
    SourceCode.sbr: _sbr_calendar,
    SourceCode.grom: _grom_catalog,
    SourceCode.ironstarsite: _ironstarsite_catalog,
    SourceCode.myfinish: _myfinish_index,
    SourceCode.myrunstats: _myrunstats_catalog,
    SourceCode.orgeo: _orgeo_archive,
    SourceCode.probeg: _probeg_calendar,
    SourceCode.racetime: _racetime_calendar,
    SourceCode.resultszone: _resultszone_catalog,
    SourceCode.russialoppet: _russialoppet_catalog,
    SourceCode.toplist: _toplist_calendar,
    SourceCode.tristats: _triathlon_news,
}


def catalog_changes(entries: Iterable, since: date, until: date, previous: dict[str, str] | None, *, catalog=None):
    selected = []
    if catalog is None:
        catalog = Catalog()
    for code, day, metadata in entries:
        if not re.fullmatch(EVENT_CODE_PATTERN, code):
            raise PilotRejected("Invalid event code in catalog")
        if day > until:
            continue
        encoded = json.dumps([day.isoformat(), metadata], sort_keys=True, ensure_ascii=False).encode()
        digest = hashlib.sha256(encoded).hexdigest()
        if code in catalog:
            if catalog[code] != digest:
                raise PilotRejected("Conflicting event entries in catalog")
            continue
        catalog[code] = digest
        if day >= since or (previous is not None and previous.get(code) != digest):
            selected.append(code)
    return selected, catalog


def discover_public_catalog(source, since, until, previous):
    refresh_from = min(since, until - DISCOVERY_WINDOW).date()
    try:
        with requests.Session() as session:
            session.headers.update(UA)
            catalog = Catalog()
            options = {"catalog": catalog} if source == SourceCode.myfinish else {}
            return catalog_changes(
                CATALOG_READERS[source](session, refresh_from, until.date(), **options),
                refresh_from, until.date(), previous, catalog=catalog,
            )
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise PilotRejected(f"Invalid {source} catalog") from exc
