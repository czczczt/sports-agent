"""Publish immutable per-sport ratings within the caller's transaction."""
import logging
from datetime import date

from app.modules.rating.calculator import RATING_SPORTS, SPORT_FORMULA_VERSIONS
from app.modules.rating.publication_repository import RatingPublicationRepository
from app.modules.rating.recalculation import recalculate_rating_sync
from app.modules.runs.repository import complete
from app.pipeline.errors import PilotRejected

logger = logging.getLogger(__name__)


def refresh_archive_scores(connection, as_of, archived_sports, current_sports):
    """Past seasons read scores directly and must not replace rolling snapshots."""
    sports = (archived_sports - current_sports) & {"ski", "trail"}
    if sports:
        recalculate_rating_sync(connection, as_of=as_of, commit=False, scores_only=True, affected_sports=sports)


def publish_rating(
    connection, run_id: int, *, as_of: date | None = None, affected_sports: set[str] | None = None,
    require_running: bool = True,
) -> int | None:
    """Публикует версию по каждому пересчитанному виду; возвращает id версии бега, иначе первой опубликованной."""
    repository = RatingPublicationRepository(connection)
    sports = [sport for sport in RATING_SPORTS if affected_sports is None or sport in affected_sports]
    previous = {sport: repository.previous_version(sport) for sport in sports}
    existing = {sport: version for sport, version in repository.existing_versions(run_id).items() if sport in sports}
    sports = [sport for sport in sports if sport not in existing]
    if existing and not sports:
        return existing.get("run") or next(iter(existing.values()))
    legacy = {sport: repository.legacy_entries(sport, SPORT_FORMULA_VERSIONS[sport]) for sport in sports}
    summary = recalculate_rating_sync(
        connection, as_of=as_of, commit=False, affected_sports=set(sports) if existing else affected_sports,
    )
    published: dict[str, int] = {}
    for sport in sports:
        count = summary["sports"][sport]["athletes_rated"]
        formula_version = summary["sports"][sport]["formula_version"]
        if not count:
            if not (require_running and sport == "run") and previous[sport] is None and not legacy[sport]:
                continue
            raise PilotRejected(f"Cannot publish an empty {sport} rating")
        comparable = repository.comparable_count(previous[sport], formula_version)
        if (
            comparable is None
            and previous[sport] is None
            and legacy[sport]
            and legacy[sport][:2] == (summary["period_start"], summary["period_end"])
        ):
            comparable = legacy[sport][2]
        if comparable is not None and count * 5 < comparable * 4:
            raise PilotRejected(f"{sport} rating shrank below 80% of the comparable published version")
        published[sport] = repository.publish(run_id, sport, formula_version, summary, count)
    return published.get("run") or next(iter(published.values()), None)


def publish_nightly(connection, as_of: date | None = None) -> dict[str, dict]:
    """Ночной пересчёт и публикация по видам: отказ защиты одного вида не мешает остальным; повтор за день идемпотентен."""
    as_of = as_of or date.today()
    code = f"nightly:{as_of.isoformat()}"
    result: dict[str, dict] = {"published": {}, "skipped": {}}
    connection.execute(
        "INSERT INTO pilot_run(kind,source_id,event_code,status,phase) "
        "VALUES ('nightly',NULL,%s,'succeeded','done') "
        "ON CONFLICT (event_code) WHERE kind = 'nightly' DO NOTHING",
        (code,),
    )
    run_id = connection.execute(
        "SELECT id FROM pilot_run WHERE kind = 'nightly' AND event_code = %s", (code,),
    ).fetchone()[0]
    for sport in RATING_SPORTS:
        try:
            with connection.transaction():
                version_id = publish_rating(
                    connection, run_id, as_of=as_of, affected_sports={sport}, require_running=False,
                )
        except PilotRejected as exc:
            logger.warning("Nightly publication of %s skipped: %s", sport, exc)
            result["skipped"][sport] = str(exc)
            recalculate_rating_sync(connection, as_of=as_of, commit=False, affected_sports={sport})
            continue
        if version_id is None:
            result["skipped"][sport] = "no rated athletes"
        else:
            result["published"][sport] = version_id
    published = result["published"]
    complete(connection, run_id, len(published), published.get("run") or next(iter(published.values()), None))
    connection.commit()
    return result
