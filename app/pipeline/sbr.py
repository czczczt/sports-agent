"""Official individual biathlon results from the Russian Biathlon Union."""

import re
from io import BytesIO

import pdfplumber
import requests

from app.pipeline.catalogs import _soup, sbr_date
from app.pipeline.errors import PilotRejected
from parser_biathlon.parse_protocol import parse_pages
from parser_running.request_pacing import pace_request

BASE = "https://biathlonrus.com"


def _pages(session, url):
    pace_request(url)
    with session.get(url, timeout=(5, 30), allow_redirects=False, stream=True) as response:
        if response.status_code != 200:
            raise PilotRejected(f"СБР: HTTP {response.status_code}, повторите загрузку")
        data = bytearray()
        for block in response.iter_content(65536):
            data.extend(block)
            if len(data) > 8 * 1024 * 1024:
                raise PilotRejected("СБР: PDF больше 8 МБ, нужен ручной импорт")
    try:
        with pdfplumber.open(BytesIO(data)) as pdf:
            if not 1 <= len(pdf.pages) <= 100:
                raise PilotRejected("СБР: неверное число страниц PDF")
            return [page.extract_text().splitlines() for page in pdf.pages]
    except PilotRejected:
        raise
    except Exception as exc:
        raise PilotRejected("СБР: PDF не читается, проверьте оригинал") from exc


def fetch_event(event_code: str) -> dict:
    if not re.fullmatch(r"[1-9][0-9]{0,15}", event_code):
        raise PilotRejected("СБР: неверный код гонки")
    card = f"{BASE}/sorevnovaniya/races/{event_code}/"
    with requests.Session() as session:
        page = _soup(session, card)
        paths = {a["href"].removeprefix(BASE) for a in page.select("a[href]")
                 if a.get_text(" ", strip=True).lower() == "итоговый протокол"}
        if not paths:
            raise PilotRejected("СБР: дождитесь итогового протокола")
        if len(paths) != 1 or not re.fullmatch(r"/upload/(?:[\w-]+/)+[\w.-]+\.pdf", next(iter(paths)), re.I):
            raise PilotRejected("СБР: проверьте версию итогового PDF для ручного импорта")
        url = BASE + paths.pop()
        pages = _pages(session, url)

    for number, lines in enumerate(pages, 1):
        if not lines or not lines[-1].endswith(f"Страница {number}/{len(pages)}"):
            raise PilotRejected(f"СБР: проверьте страницу {number}, скан требует ручного импорта")
        if "окончательные результаты" not in [line.lower() for line in lines[:12]]:
            raise PilotRejected("СБР: дождитесь окончательных результатов")
    try:
        parsed = parse_pages(pages, event_code, "", url)
    except ValueError as exc:
        raise PilotRejected("СБР: проверьте время и формат полей в PDF") from exc
    race = parsed.race
    if (not race.race_date or not race.gender or not race.distance_km
            or race.discipline not in {"individual", "sprint", "mass_start"}
            or any(race.discipline_raw not in lines[:12] for lines in pages)):
        raise PilotRejected("СБР: проверьте заголовок и формат гонки, нужен ручной импорт")
    season = race.race_date.year - (race.race_date.month < 7)
    card_text = " ".join(page.stripped_strings).upper()
    if sbr_date(card_text, season, card=True) != race.race_date or race.discipline_raw.upper() not in card_text:
        raise PilotRejected("СБР: проверьте дату и название гонки в карточке и PDF")
    if (parsed.unparsed_lines or not all(parsed.checks().values())
            or not {"ВСЕГО", "ФИН", "НС", "НФ", "ДСКВ", "КРУГ"} <= parsed.footer_counts.keys()):
        raise PilotRejected("СБР: проверьте число строк, места, время и стрельбу по оригиналу")
    rows = []
    for r in parsed.results:
        if not r.last_name or not r.first_name or r.status == "LAP":
            raise PilotRejected(f"СБР: проверьте ФИО и статус номера {r.bib} вручную")
        if r.status == "FIN":
            expected = 2 if race.discipline == "sprint" else 4
            if len(r.shooting) != expected or max(r.shooting) > 5:
                raise PilotRejected(f"СБР: проверьте стрельбу номера {r.bib}")
            if r.place != len(rows) + 1 and (not rows or r.place != rows[-1]["place_gender"]
                                           or r.time_s != rows[-1]["official_time_s"]):
                raise PilotRejected(f"СБР: проверьте место номера {r.bib}")
        rows.append({
            "external_participant_id": str(r.bib), "bib": str(r.bib),
            "full_name_raw": " ".join(filter(None, (r.last_name, r.first_name, r.middle_name))),
            "gender": race.gender, "birth_year": r.birth_year, "status": r.status,
            "place_abs": r.place, "place_gender": r.place,
            "official_time_s": r.time_s, "gun_time_s": None, "chip_time_s": None,
            "shooting": r.shooting, "misses_total": r.misses_total, "ski_time_s": r.ski_time_s,
        })
    return {
        "competition": {
            "external_id": event_code, "code": event_code, "sport": "ski", "url": card,
            "title": f"{race.competition} — {race.discipline_raw}", "date_begin": race.race_date.isoformat(),
        },
        "races": [{"race": {
            "external_id": event_code, "name_raw": race.discipline_raw, "sport": "ski",
            "source_discipline": "ski-biathlon", "distance_km": race.distance_km,
            "race_type": "individual", "is_final": True, "place_by": "official",
            "url": url, "total_count": parsed.footer_counts["ВСЕГО"],
        }, "rows": rows}],
    }
