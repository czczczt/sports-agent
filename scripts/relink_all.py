"""Разовая полная повторная привязка всех несвязанных результатов и пересчёт рейтинга затронутых видов."""
import json

import psycopg

from app.config import DATABASE_URL, normalize_postgres_url
from app.modules.matching.service import rating_groups, relink_unlinked
from app.modules.rating.recalculation import recalculate_rating_sync


def relink_all(conn) -> dict:
    stats = relink_unlinked(conn)
    conn.commit()
    groups = rating_groups(stats.sports)
    if groups:
        recalculate_rating_sync(conn, affected_sports=groups)
    return {**stats.as_dict(), "recalculated": sorted(groups)}


def main() -> None:
    with psycopg.connect(normalize_postgres_url(DATABASE_URL)) as conn:
        print(json.dumps(relink_all(conn), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
