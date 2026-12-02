"""Заполняет пустые last_name/first_name/middle_name из display_name как 'Фамилия Имя [Отчество]'; по умолчанию dry-run."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import DATABASE_URL, normalize_postgres_url  # noqa: E402
from app.core.names import split_fio  # noqa: E402

SELECT_SQL = """
SELECT id, display_name FROM athlete
WHERE COALESCE(btrim(last_name), '') = '' AND COALESCE(btrim(first_name), '') = ''
  AND COALESCE(btrim(display_name), '') <> ''
ORDER BY id
"""
UPDATE_SQL = """
UPDATE athlete SET last_name = %s, first_name = %s, middle_name = COALESCE(NULLIF(btrim(middle_name), ''), %s)
WHERE id = %s AND COALESCE(btrim(last_name), '') = '' AND COALESCE(btrim(first_name), '') = ''
"""


def backfill(dsn: str, *, apply: bool = False) -> dict[str, int]:
    """Возвращает счётчики: найдено, обновлено, пропущено (однословное имя)."""
    counts = {"found": 0, "updated": 0, "skipped_single_word": 0}
    with psycopg.connect(normalize_postgres_url(dsn)) as conn:
        for athlete_id, display_name in conn.execute(SELECT_SQL).fetchall():
            counts["found"] += 1
            last, first, middle = split_fio(display_name)
            if first is None:
                counts["skipped_single_word"] += 1
                continue
            if apply:
                counts["updated"] += conn.execute(UPDATE_SQL, (last, first, middle, athlete_id)).rowcount
            else:
                counts["updated"] += 1
        if apply:
            conn.commit()
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="записать изменения (без флага только подсчёт)")
    args = parser.parse_args()
    counts = backfill(DATABASE_URL, apply=args.apply)
    print(("APPLY" if args.apply else "DRY-RUN"), counts)


if __name__ == "__main__":
    main()
