"""Публикация rating_version по каждому виду с защитой «пусто / <80%» (нужен PostgreSQL)."""
from datetime import date

import psycopg
import pytest

from app.pipeline.errors import PilotRejected
from app.pipeline.rating_publication import publish_rating


def _seed(conn, race_sport, race_id, times, *, race_extra=None):
    conn.execute("INSERT INTO source(id,name,base_url,platform) VALUES (1,'s','https://e.test','s') ON CONFLICT DO NOTHING")
    conn.execute(
        """INSERT INTO competition(id,source_id,external_id,code,name,date_begin,date_end,sport_type)
           VALUES (%s,1,%s,%s,'C',%s,%s,%s) ON CONFLICT DO NOTHING""",
        (race_id, f"e{race_id}", f"e{race_id}", date.today(), date.today(), race_sport),
    )
    conn.execute(
        """INSERT INTO race(id,competition_id,external_id,name,race_type,place_by,is_final_protocol,total_count,
                            sport,sport_type,scoring_class,distance_km_raw,elevation_gain_m)
           VALUES (%s,%s,'r','R','individual','chip',true,%s,%s,%s,'olympic',10,400)""",
        (race_id, race_id, len(times), race_sport, race_sport),
    )
    for index, (seconds, age_group) in enumerate(times):
        athlete_id = race_id * 100 + index
        conn.execute(
            "INSERT INTO athlete(id,display_name,name_key,gender) VALUES (%s,%s,%s,'M')",
            (athlete_id, f"A{athlete_id}", f"a{athlete_id}"),
        )
        result_id = conn.execute(
            """INSERT INTO result(race_id,gender,status,chip_time_s,age_group)
               VALUES (%s,'M','FIN',%s,%s) RETURNING id""",
            (race_id, seconds, age_group),
        ).fetchone()[0]
        conn.execute("INSERT INTO result_athlete(result_id,athlete_id) VALUES (%s,%s)", (result_id, athlete_id))


def _run(conn):
    return conn.execute(
        "INSERT INTO pilot_run(source_id,event_code,status,phase) VALUES (1,'x','succeeded','done') RETURNING id"
    ).fetchone()[0]


def test_publishes_each_sport_and_skips_empty_ones(migrated_url):
    with psycopg.connect(migrated_url) as conn:
        _seed(conn, "triathlon", 1, [(3600, "30-34"), (4200, "30-34"), (3000, "35-39")])
        run_id = _run(conn)
        version_id = publish_rating(conn, run_id, as_of=date.today(), require_running=False)
        published = dict(conn.execute("SELECT sport, version_id FROM rating_publication WHERE version_id IS NOT NULL").fetchall())
        assert set(published) == {"triathlon"}
        assert version_id == published["triathlon"]
        assert conn.execute(
            "SELECT formula_version, athlete_count FROM rating_version WHERE id=%s", (version_id,)
        ).fetchone() == ("triathlon-v1", 3)
        assert conn.execute("SELECT count(*) FROM rating_version_row WHERE version_id=%s", (version_id,)).fetchone() == (3,)


def test_shrunk_sport_rating_is_rejected(migrated_url):
    with psycopg.connect(migrated_url) as conn:
        _seed(conn, "triathlon", 1, [(3600, None), (3700, None), (3800, None), (3900, None), (4000, None)])
        publish_rating(conn, _run(conn), as_of=date.today(), affected_sports={"triathlon"}, require_running=False)
        conn.execute("DELETE FROM result_athlete WHERE athlete_id >= 102")
        with pytest.raises(PilotRejected, match="80%"):
            publish_rating(conn, _run(conn), as_of=date.today(), affected_sports={"triathlon"}, require_running=False)


def test_vanished_sport_rating_is_rejected(migrated_url):
    with psycopg.connect(migrated_url) as conn:
        _seed(conn, "triathlon", 1, [(3600, None)])
        publish_rating(conn, _run(conn), as_of=date.today(), affected_sports={"triathlon"}, require_running=False)
        conn.execute("DELETE FROM result_athlete")
        with pytest.raises(PilotRejected, match="empty triathlon"):
            publish_rating(conn, _run(conn), as_of=date.today(), affected_sports={"triathlon"}, require_running=False)


def test_nightly_publishes_per_sport_isolates_rejections_and_is_idempotent(migrated_url):
    from app.pipeline.rating_publication import publish_nightly

    with psycopg.connect(migrated_url) as conn:
        _seed(conn, "triathlon", 1, [(3600, None)])
        _seed(conn, "trail", 2, [(3600, None)])
        today = date.today()
        first = publish_nightly(conn, today)
        assert set(first["published"]) == {"triathlon", "trail"}
        assert set(first["skipped"]) == {"run", "ski"}
        assert publish_nightly(conn, today) == {
            "published": first["published"], "skipped": first["skipped"],
        }
        assert conn.execute("SELECT count(*) FROM rating_version").fetchone() == (2,)
        assert conn.execute(
            "SELECT count(*) FROM pilot_run WHERE event_code = %s AND kind = 'nightly' AND source_id IS NULL",
            (f"nightly:{today}",),
        ).fetchone() == (1,)

        conn.execute("DELETE FROM result_athlete WHERE athlete_id >= 200")
        tomorrow_run = publish_nightly(conn, date.fromordinal(today.toordinal() + 1))
        assert "empty trail" in tomorrow_run["skipped"]["trail"]
        assert "triathlon" in tomorrow_run["published"]


def _relay(conn, race_id, sport, teams):
    conn.execute("INSERT INTO source(id,name,base_url,platform) VALUES (1,'s','https://e.test','s') ON CONFLICT DO NOTHING")
    conn.execute(
        """INSERT INTO competition(id,source_id,external_id,code,name,date_begin,date_end,sport_type)
           VALUES (%s,1,%s,%s,'C',%s,%s,%s)""",
        (race_id, f"e{race_id}", f"e{race_id}", date.today(), date.today(), sport),
    )
    conn.execute(
        """INSERT INTO race(id,competition_id,external_id,name,race_type,place_by,is_final_protocol,total_count,
                            sport,sport_type,scoring_class)
           VALUES (%s,%s,'r','R','relay','chip',true,%s,%s,%s,'olympic')""",
        (race_id, race_id, len(teams), sport, sport),
    )
    for number, (gender, seconds, members) in enumerate(teams):
        result_id = conn.execute(
            """INSERT INTO result(race_id,gender,status,chip_time_s,age_group,external_participant_id,full_name_raw)
               VALUES (%s,%s,'FIN',%s,'Relay',%s,'Team') RETURNING id""",
            (race_id, gender, seconds, f"t{race_id}-{number}"),
        ).fetchone()[0]
        for index, (athlete_id, legs) in enumerate(members):
            if athlete_id is not None:
                conn.execute(
                    "INSERT INTO athlete(id,display_name,name_key,gender) VALUES (%s,%s,%s,'M') ON CONFLICT DO NOTHING",
                    (athlete_id, f"A{athlete_id}", f"a{athlete_id}"),
                )
            conn.execute(
                """INSERT INTO relay_member(result_id,external_participant_id,legs,full_name_raw,athlete_id)
                   VALUES (%s,%s,%s,'M',%s)""",
                (result_id, f"m{index}", legs, athlete_id),
            )


def test_relay_member_shares_enter_rating_like_normal_starts(migrated_url):
    from app.modules.rating.recalculation import recalculate_rating_sync

    with psycopg.connect(migrated_url) as conn:
        _seed(conn, "triathlon", 1, [(3600, None)])
        _relay(conn, 5, "triathlon", [("M", 3600, [(501, 2), (502, 1)]), (None, 3000, [(503, 3), (None, 1)])])
        _relay(conn, 6, "ski", [("M", 3600, [(601, 3)])])
        recalculate_rating_sync(conn, as_of=date.today(), commit=False, affected_sports={"triathlon", "ski"})
        entries = dict(conn.execute(
            "SELECT athlete_id, points FROM rating_entry WHERE sport='triathlon'"
        ).fetchall())
        assert entries[100] == 2500
        assert entries[501] == pytest.approx(2500 * 2 / 3)
        assert entries[502] == pytest.approx(2500 / 3)
        assert entries[503] == 2500
        assert 601 not in dict(conn.execute("SELECT athlete_id, points FROM rating_entry").fetchall())
        assert conn.execute("SELECT count(*) FROM relay_member_score").fetchone() == (3,)
        assert conn.execute(
            "SELECT count(*) FROM rating_entry WHERE sport='triathlon' AND athlete_id=501 AND starts_count=1"
        ).fetchone() == (1,)


def test_nightly_shrink_against_previous_day_is_rejected_for_that_sport_only(migrated_url):
    from datetime import timedelta

    from app.pipeline.rating_publication import publish_nightly

    with psycopg.connect(migrated_url) as conn:
        _seed(conn, "triathlon", 1, [(3600 + n, None) for n in range(5)])
        _seed(conn, "trail", 2, [(3600 + n, None) for n in range(5)])
        today = date.today()
        assert set(publish_nightly(conn, today)["published"]) == {"triathlon", "trail"}
        conn.execute("DELETE FROM result_athlete WHERE athlete_id IN (201, 202)")
        result = publish_nightly(conn, today + timedelta(days=1))
        assert "80%" in result["skipped"]["trail"]
        assert "triathlon" in result["published"]
        assert conn.execute("SELECT count(*) FROM rating_version WHERE sport='trail'").fetchone() == (1,)


def test_manual_null_class_overrides_auto_class(migrated_url):
    from app.modules.rating.recalculation import recalculate_rating_sync

    with psycopg.connect(migrated_url) as conn:
        _seed(conn, "triathlon", 1, [(3600, None)])
        conn.execute("UPDATE race SET scoring_class = NULL, source_distance_class = 'olympic' WHERE id = 1")
        recalculate_rating_sync(conn, as_of=date.today(), commit=False, affected_sports={"triathlon"})
        assert conn.execute("SELECT points FROM rating_score").fetchone() == (2500.0,)
        conn.execute("UPDATE race SET class_source = 'manual' WHERE id = 1")
        recalculate_rating_sync(conn, as_of=date.today(), commit=False, affected_sports={"triathlon"})
        assert conn.execute("SELECT points, reason FROM rating_score").fetchone() == (None, "unclassified_distance")


def test_collect_run_requires_source_and_nightly_does_not(migrated_url):
    with psycopg.connect(migrated_url) as conn:
        conn.execute("INSERT INTO pilot_run(kind,source_id,event_code) VALUES ('nightly',NULL,'n')")
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute("INSERT INTO pilot_run(source_id,event_code) VALUES (NULL,'c')")
