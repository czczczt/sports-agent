"""Persist validated source protocols inside the caller transaction."""

from psycopg.types.json import Jsonb

from app.core.names import norm_name
from app.modules.matching.clubs import is_sber_club
from app.modules.matching.repository import load_thresholds
from app.modules.matching.service import find_member_athlete, link_individual_result, relink_unlinked
from app.modules.relays.repository import save_members
from app.pipeline.duplicates import reconcile_duplicates
from app.pipeline.errors import PilotRejected
from app.pipeline.operator_issues import check_elevation, record_issue
from parser_running import store
from parser_running.distance_classification import classify_triathlon


def _link_athlete(con, result_id, row, event_year, thresholds=None, created=None):
    link_individual_result(con, result_id, row, event_year, thresholds, created)


def _save_members(con, result_id, members, event_year, anonymized, thresholds, created):
    save_members(con, result_id, members, anonymized,
                 lambda member: find_member_athlete(con, member, event_year, thresholds, created))


def save_race_rows(
    con, source_id: int, competition_id: int, comp: dict, race: dict, rows: list[dict],
    created: list[int] | None = None,
) -> int:
    """Upsert one race and its rows; returns race_id. Caller owns the transaction."""
    if race.get("source_discipline") == "ski-biathlon":
        race = {**race, "place_by": "official"}
    race_id = store.save_race(con, competition_id, race)
    source_class = race.get("distance_class")
    if source_class is None and race["sport"] == "triathlon":
        source_class = classify_triathlon(race.get("name_raw"), race.get("distance_km"))
    effective_elevation, effective_sport = con.execute(
        """UPDATE race SET sport_type=CASE WHEN sport_reviewed THEN sport ELSE %s END,
                  sport=CASE WHEN sport_reviewed THEN sport ELSE %s END, source_url=%s,
                  elevation_gain_m=CASE WHEN elevation_reviewed THEN elevation_gain_m
                                        ELSE COALESCE(%s, elevation_gain_m) END,
                  season=%s, series=%s,
                  source_discipline=%s, is_final_protocol=%s, source_distance_class=%s
           WHERE id=%s RETURNING elevation_gain_m, sport""",
        (race["sport"], race["sport"], race.get("url"), race.get("elevation_gain_m"),
         race.get("season"), race.get("series"), race.get("source_discipline"),
         race.get("is_final"), source_class, race_id),
    ).fetchone()
    race = {**race, "sport": effective_sport}
    check_elevation(con, source_id, competition_id, race, effective_elevation)
    thresholds = load_thresholds(con)
    clubs = store.club_ids(con, {r["club_raw"] for r in rows if r.get("club_raw")}, lambda name: is_sber_club(con, name))
    existing = con.execute("SELECT id,external_participant_id,bib,full_name_raw,gender,is_anonymized FROM result WHERE race_id=%s FOR UPDATE", (race_id,)).fetchall()
    by_pid, legacy = {}, {}
    for result in existing:
        if result[1]:
            by_pid.setdefault(result[1], []).append(result)
        else:
            legacy.setdefault((str(result[2]), norm_name(result[3]), result[4]), []).append(result)
    incoming = {str(row["external_participant_id"]) for row in rows}
    if set(by_pid) - incoming:
        raise PilotRejected("Source protocol dropped previously stored participants")
    matched_existing = set()
    for row in rows:
        pid = str(row["external_participant_id"])
        matches = by_pid.get(pid, [])
        if not matches:
            matches = legacy.pop((str(row.get("bib")), norm_name(row.get("full_name_raw")), row.get("gender")), [])
        if len(matches) > 1:
            raise PilotRejected("Ambiguous existing result")
        values = [row.get(k) for k in store.RESULT_FIELDS]
        values[0] = pid
        values[1] = str(values[1]) if values[1] is not None else None
        columns = ("club_id", *store.RESULT_COLUMNS, "source_profile_id", "position_age_group",
                   "official_time_s", "toplist_points", "splits", "shooting", "misses_total", "ski_time_s")
        params = [clubs.get(row.get("club_raw")), *values, row.get("source_profile_id"),
                  row.get("place_age_group"), row.get("official_time_s"), row.get("toplist_points"),
                  Jsonb(row["splits"]) if row.get("splits") is not None else None,
                  row.get("shooting"), row.get("misses_total"), row.get("ski_time_s")]
        if matches:
            prior = matches[0]
            if prior[5]:
                redacted = {"full_name_raw": "Участник", "bib": None, "club_id": None,
                            "club_raw": None, "city": None, "country": None, "region": None,
                            "club_source": None, "source_profile_id": None}
                params = [redacted.get(column, value) for column, value in zip(columns, params)]
            result_id = prior[0]
            matched_existing.add(result_id)
            assignments = ",".join("splits=COALESCE(%s, result.splits)" if c == "splits" else c + "=%s" for c in columns)
            con.execute(f"UPDATE result SET {assignments} WHERE id=%s", (*params, result_id))
        else:
            result_id = con.execute(f"INSERT INTO result(race_id,{','.join(columns)}) VALUES ({','.join(['%s']*(len(columns)+1))}) RETURNING id", (race_id, *params)).fetchone()[0]
        if race["race_type"] == "individual" and (not matches or not matches[0][5]):
            _link_athlete(con, result_id, {**row, "race_name": race.get("name_raw")}, int(comp["date_begin"][:4]), thresholds, created)
        if row.get("members"):
            _save_members(con, result_id, row["members"], int(comp["date_begin"][:4]),
                          bool(matches and matches[0][5]), thresholds, created)
    if {row[0] for row in existing} - matched_existing:
        raise PilotRejected("Source protocol cannot reconcile previously stored legacy participants")
    return race_id


def reviewed_sports(connection, source_id, competition_id):
    return dict(connection.execute(
        """SELECT r.external_id, r.sport FROM race r JOIN competition c ON c.id=r.competition_id
           WHERE c.source_id=%s AND c.external_id=%s AND r.sport_reviewed""",
        (source_id, str(competition_id)),
    ).fetchall())


def save_event(
    connection, source_id: int, event: dict, *, selected_race_ids: set[str] | None = None,
    defer_event_update: bool = False, reconcile: bool = True,
) -> int:
    """Upsert verified rows preserving result IDs and links; never commit or close."""
    con = connection
    comp = event["competition"]
    existing_competition = None
    if defer_event_update:
        existing_competition = con.execute(
            "SELECT id FROM competition WHERE source_id=%s AND external_id=%s",
            (source_id, str(comp["external_id"])),
        ).fetchone()
    if existing_competition:
        competition_id = existing_competition[0]
    else:
        competition_id = store.save_competition(con, source_id, comp)
        con.execute(
            """UPDATE competition SET primary_protocol_url = %s,
                      sport_type = %s, sport = COALESCE(%s, sport) WHERE id = %s""",
            (comp.get("canonical_url"), comp.get("sport"), comp.get("sport"), competition_id),
        )
    prior_races = {row[0] for row in con.execute(
        """SELECT external_id FROM race WHERE competition_id=%s AND superseded_by_race_id IS NULL
           AND (race_type='individual' OR sport_type IS NOT NULL)
           AND (is_final_protocol=TRUE OR (source_url IS NOT NULL AND is_final_protocol IS NULL))""",
        (competition_id,)).fetchall()}
    incoming_races = {str(item["race"]["external_id"]) for item in event["races"]}
    if prior_races - incoming_races:
        raise PilotRejected("Source event dropped previously stored final distances")
    races = [
        item for item in event["races"]
        if selected_race_ids is None or str(item["race"]["external_id"]) in selected_race_ids
    ]
    created: list[int] = []
    for item in races:
        save_race_rows(con, source_id, competition_id, comp, item["race"], item["rows"], created)
    for issue in event.get("review_items", []):
        record_issue(con, source_id, competition_id, issue["kind"], issue["external_ref"])
    if created:
        relink_unlinked(con, created)
    if reconcile:
        reconcile_duplicates(con, competition_id)
    return len(races)
