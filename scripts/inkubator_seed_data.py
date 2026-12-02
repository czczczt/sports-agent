"""Собирает реальные протоколы для стенда тем же путём, что админский bulk-сбор, и публикует рейтинг."""
import argparse
import asyncio
import re
import sys
import time
from collections import Counter
from datetime import date, timedelta

import psycopg
import requests
from psycopg.rows import dict_row

from app.config import DATABASE_URL, normalize_postgres_url
from app.modules.bulk_collection.approval import BulkConflict, BulkPublicationFailed
from app.modules.bulk_collection.collection import create_batch
from app.modules.bulk_collection.publication_service import publish_batch, read_batch
from app.pipeline import ironstarsite
from app.pipeline.sources import SourceCode
from parser_running.grom import CATALOG_MAX_PAGES, GromConnector
from parser_running.rr_platform import RRClient

CATALOG_PAGE = 100
IRONSTAR_TITLE = re.compile(r"(?<![A-Za-z0-9])IRONSTAR(?![A-Za-z0-9])", re.I)
SOURCE_DONE = {"completed", "failed", "unsupported", "disabled"}
DRAFT_PENDING = {"queued", "running"}
STALL_WARNING_S = 90


def catalog_events(source: str) -> list[dict]:
    client = RRClient(source, cache=False)
    items, skip = [], 0
    try:
        while True:
            page = client.event_catalog_page(skip, CATALOG_PAGE)
            items.extend(page["list"])
            skip += CATALOG_PAGE
            if not page["list"] or skip >= page["totalCount"]:
                return items
    finally:
        client.s.close()


def finished_on(item: dict) -> date:
    return date.fromisoformat((item.get("endDate") or item["beginDate"])[:10])


def pick_codes(items: list[dict], discipline: str, days: int, limit: int, today: date, title=None) -> list[str]:
    since = today - timedelta(days=days)
    chosen = [
        item for item in items
        if item["disciplineCode"] == discipline and since <= finished_on(item) <= today
        and (title is None or title.search(item.get("title", "")))
    ]
    chosen.sort(key=lambda item: item["beginDate"], reverse=True)
    return [item["code"] for item in chosen[:limit]]


def grom_catalog(since: date) -> list[dict]:
    connector = GromConnector()
    entries = []
    for page in range(1, CATALOG_MAX_PAGES + 1):
        found = connector.catalog_page(page)
        entries.extend(found)
        dates = [e["date_begin"] for e in found if e["date_begin"]]
        if not found or (dates and max(dates) < since.isoformat()):
            break
    return entries


def pick_grom_slugs(entries: list[dict], days: int, limit: int, today: date) -> list[str]:
    since = today - timedelta(days=days)
    chosen = [
        e for e in entries
        if e["slug"] and e["date_begin"] and since <= date.fromisoformat(e["date_begin"]) < today
    ]
    chosen.sort(key=lambda e: e["date_begin"], reverse=True)
    return list(dict.fromkeys(e["slug"] for e in chosen))[:limit]


def irs_festivals(since: date) -> list[dict]:
    with requests.Session() as session:
        return ironstarsite.group_festivals(ironstarsite.list_events(ironstarsite.Graph(session), since),
                                            date.today())


def pick_irs_codes(festivals: list[dict], days: int, limit: int, today: date) -> list[str]:
    since = today - timedelta(days=days)
    chosen = [f for f in festivals if since <= f["date_end"] < today]
    chosen.sort(key=lambda f: f["date_begin"], reverse=True)
    return [f["code"] for f in chosen[:limit]]


def discover_starts(args, today: date) -> dict[SourceCode, list[str]]:
    starts = {}
    if args.tri_max:
        starts[SourceCode.ironstar] = pick_codes(
            catalog_events("russiarunning"), "triathlon", args.tri_days, args.tri_max, today, IRONSTAR_TITLE,
        )
    if args.running_max and not args.no_russiarunning:
        starts[SourceCode.russiarunning] = pick_codes(
            catalog_events("russiarunning"), "run", args.running_days, args.running_max, today,
        )
    if args.timerman_max:
        starts[SourceCode.timerman] = pick_codes(
            catalog_events("timerman"), "run", args.timerman_days, args.timerman_max, today,
        )
    if args.irs_max:
        starts[SourceCode.ironstarsite] = pick_irs_codes(
            irs_festivals(today - timedelta(days=args.irs_days)), args.irs_days, args.irs_max, today)
    if args.grom_max:
        starts[SourceCode.grom] = pick_grom_slugs(
            grom_catalog(today - timedelta(days=args.grom_days)), args.grom_days, args.grom_max, today)
    return starts


def source_states(conn, batch_id: int) -> list[dict]:
    return conn.execute(
        """SELECT s.name, b.status, b.error FROM bulk_source b JOIN source s ON s.id = b.source_id
           WHERE b.batch_id = %s ORDER BY s.name""",
        (batch_id,),
    ).fetchall()


def draft_states(conn, batch_id: int) -> Counter:
    rows = conn.execute("SELECT status FROM bulk_draft WHERE batch_id = %s", (batch_id,)).fetchall()
    return Counter(row["status"] for row in rows)


def wait_for_collection(batch_id: int, timeout_s: int, poll_s: float) -> None:
    started = time.monotonic()
    warned = False
    while True:
        with psycopg.connect(normalize_postgres_url(DATABASE_URL), row_factory=dict_row) as conn:
            sources, drafts = source_states(conn, batch_id), draft_states(conn, batch_id)
        if all(source["status"] in SOURCE_DONE for source in sources) and not DRAFT_PENDING & drafts.keys():
            return
        elapsed = time.monotonic() - started
        if elapsed > timeout_s:
            raise TimeoutError(f"сбор пакета {batch_id} не завершился за {timeout_s} с: {dict(drafts)}")
        if not warned and elapsed > STALL_WARNING_S and set(drafts) == {"queued"}:
            print("предупреждение: ни один черновик не взят в работу, проверьте контейнер worker", file=sys.stderr)
            warned = True
        time.sleep(poll_s)


def publish_ready(batch_id: int) -> dict | None:
    preview = read_batch(batch_id)
    ready = [draft["id"] for draft in preview["drafts"] if draft["status"] == "ready"]
    if not ready:
        return None
    duplicates = sum(1 for event in preview["events"] for race in event["races"] if race["warning"])
    result = publish_batch(batch_id, ready, [], preview["preview_revision"], None)
    return {**result, "suspected_duplicates_skipped": duplicates}


def collection_report(conn, batch_id: int) -> list[str]:
    lines = []
    for source in source_states(conn, batch_id):
        lines.append(f"  источник {source['name']}: {source['status']}" + (f" ({source['error']})" if source["error"] else ""))
    for status, count in sorted(draft_states(conn, batch_id).items()):
        lines.append(f"  черновиков {status}: {count}")
    failed = conn.execute(
        """SELECT s.name, d.event_code, d.error FROM bulk_draft d JOIN source s ON s.id = d.source_id
           WHERE d.batch_id = %s AND d.status = 'failed' ORDER BY d.id""",
        (batch_id,),
    ).fetchall()
    lines.extend(f"  не собран {row['name']}/{row['event_code']}: {row['error']}" for row in failed)
    return lines


def database_report(conn) -> list[str]:
    lines = ["Данные в базе по источникам (события / дистанции / строки протоколов):"]
    rows = conn.execute(
        """SELECT s.name, count(DISTINCT c.id) AS events, count(DISTINCT ra.id) AS races, count(r.id) AS results
           FROM source s JOIN competition c ON c.source_id = s.id
           LEFT JOIN race ra ON ra.competition_id = c.id AND ra.superseded_by_race_id IS NULL
           LEFT JOIN result r ON r.race_id = ra.id
           GROUP BY s.name ORDER BY s.name""",
    ).fetchall()
    lines.extend(f"  {row['name']}: {row['events']} / {row['races']} / {row['results']}" for row in rows)
    employees = conn.execute(
        """SELECT a.employee_status, count(DISTINCT a.id) AS athletes
           FROM athlete a JOIN result_athlete l ON l.athlete_id = a.id
           GROUP BY a.employee_status ORDER BY a.employee_status""",
    ).fetchall()
    lines.append("Спортсмены с результатами по статусу сотрудника (presumed = предполагаемые сотрудники Сбера):")
    lines.extend(f"  {row['employee_status']}: {row['athletes']}" for row in employees)
    versions = conn.execute(
        """SELECT p.sport, v.id, v.athlete_count, v.published_at
           FROM rating_publication p JOIN rating_version v ON v.id = p.version_id ORDER BY p.sport""",
    ).fetchall()
    lines.append("Опубликованные версии рейтинга:")
    lines.extend(
        f"  {row['sport']}: версия {row['id']}, спортсменов {row['athlete_count']}, {row['published_at']:%Y-%m-%d %H:%M}"
        for row in versions
    )
    if not versions:
        lines.append("  нет")
    return lines


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tri-days", type=int, default=365, help="окно финиша IRONSTAR-событий, дней")
    parser.add_argument("--tri-max", type=int, default=20, help="максимум IRONSTAR-событий, 0 отключает")
    parser.add_argument("--running-days", type=int, default=90, help="окно финиша забегов russiarunning, дней")
    parser.add_argument("--running-max", type=int, default=20, help="максимум забегов russiarunning, 0 отключает")
    parser.add_argument("--timerman-days", type=int, default=90, help="окно финиша забегов timerman, дней")
    parser.add_argument("--timerman-max", type=int, default=20, help="максимум событий timerman, 0 отключает")
    parser.add_argument("--irs-days", type=int, default=365, help="окно финиша фестивалей iron-star.com, дней")
    parser.add_argument("--irs-max", type=int, default=40, help="максимум фестивалей iron-star.com, 0 отключает")
    parser.add_argument("--grom-days", type=int, default=365, help="окно финиша стартов grom.place, дней")
    parser.add_argument("--grom-max", type=int, default=40, help="максимум стартов grom.place, 0 отключает")
    parser.add_argument("--no-russiarunning", action="store_true", help="не включать автообнаружение russiarunning")
    parser.add_argument("--timeout", type=int, default=3600, help="потолок ожидания сбора, секунд")
    parser.add_argument("--poll", type=float, default=5.0, help="период опроса, секунд")
    parser.add_argument("--dry-run", action="store_true", help="только показать найденные коды событий")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    starts = discover_starts(args, date.today())
    for source, codes in starts.items():
        print(f"{source.value}: {len(codes)} событий: {' '.join(codes) or '-'}")
    if args.dry_run:
        return 0
    sources = [source for source, codes in starts.items() if codes]
    if not args.no_russiarunning:
        sources.append(SourceCode.russiarunning)
    if not sources:
        print("нечего собирать")
        return 0
    batch_id = asyncio.run(create_batch(sources, starts))
    print(f"пакет {batch_id}: сбор поставлен в очередь worker")
    try:
        wait_for_collection(batch_id, args.timeout, args.poll)
        published = publish_ready(batch_id)
    except (TimeoutError, BulkConflict, BulkPublicationFailed, ValueError) as exc:
        print(f"ошибка: {exc}", file=sys.stderr)
        return 1
    print("Публикация:", published or "нет проверенных черновиков для утверждения")
    with psycopg.connect(normalize_postgres_url(DATABASE_URL), row_factory=dict_row) as conn:
        print(f"Сбор пакета {batch_id}:")
        print("\n".join(collection_report(conn, batch_id)))
        print("\n".join(database_report(conn)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
