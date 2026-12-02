"""Переклассификация триатлонных гонок по названию: пишет race.source_distance_class только при class_source='auto'; по умолчанию dry-run."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import DATABASE_URL, normalize_postgres_url  # noqa: E402
from app.modules.rating.calculator import SPORT_SQL  # noqa: E402
from app.pipeline.rating_publication import publish_rating  # noqa: E402
from parser_running.distance_classification import classify_triathlon  # noqa: E402

RACES_SQL = f"""
SELECT ra.id, ra.name, ra.source_distance_class, ra.distance_km_raw
FROM race ra JOIN competition c ON c.id = ra.competition_id
WHERE {SPORT_SQL} = 'triathlon' AND ra.class_source = 'auto'
ORDER BY ra.id
"""
RUN_SQL = """
INSERT INTO pilot_run(source_id, event_code, status, phase)
SELECT id, %s::text, 'succeeded', 'done' FROM source ORDER BY (name = 'ironstar') DESC, id LIMIT 1 RETURNING id
"""
UPDATE_SQL = "UPDATE race SET source_distance_class = %s WHERE id = %s AND class_source = 'auto'"


def plan(conn) -> list[tuple[int, str | None, str | None, str | None]]:
    """Гонки, у которых класс по названию отличается от сохранённого: (id, название, старый, новый)."""
    changes = []
    for race_id, name, old, distance_km in conn.execute(RACES_SQL).fetchall():
        new = classify_triathlon(name, distance_km)
        if new != old:
            changes.append((race_id, name, old, new))
    return changes


def publish(conn) -> int | None:
    """Новый прогон и публикация версии триатлона: страница рейтинга читает только опубликованные версии."""
    run_id = conn.execute(RUN_SQL, (f"reclassify:{int(time.time())}",)).fetchone()[0]
    version = publish_rating(conn, run_id, affected_sports={"triathlon"}, require_running=False)
    conn.commit()
    return version


def reclassify(conn, *, apply: bool = False) -> dict:
    changes = plan(conn)
    for race_id, name, old, new in changes:
        print(f"{race_id}\t{name}\t{old} -> {new}")
    updatable = [(race_id, new) for race_id, _, _, new in changes if new is not None]
    result = {"changed": len(changes), "skipped_unclassified": len(changes) - len(updatable), "applied": False}
    if apply and updatable:
        for race_id, new in updatable:
            conn.execute(UPDATE_SQL, (new, race_id))
        conn.commit()
        result.update(applied=True, published_version=publish(conn))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="записать классы и опубликовать пересчитанный рейтинг триатлона")
    args = parser.parse_args()
    with psycopg.connect(normalize_postgres_url(DATABASE_URL)) as conn:
        print(json.dumps(reclassify(conn, apply=args.apply), ensure_ascii=False))


if __name__ == "__main__":
    main()
