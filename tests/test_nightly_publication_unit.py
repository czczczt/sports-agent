"""Ночная публикация: отказ защиты одного вида не прерывает остальные (фейки, без БД)."""
from contextlib import nullcontext
from datetime import date

import app.pipeline.rating_publication as publication
from app.pipeline.errors import PilotRejected


class Result:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class Conn:
    def __init__(self):
        self.completed = []

    def execute(self, sql, params=None):
        if "SELECT id FROM pilot_run" in sql:
            return Result((77,))
        if "INSERT INTO pilot_run" in sql:
            self.inserted = sql
        if "UPDATE pilot_run" in sql:
            self.completed.append(params)
        return Result(None)

    def transaction(self):
        return nullcontext()

    def commit(self):
        pass


def test_rejected_sport_is_skipped_and_others_published(monkeypatch):
    recalculated = []

    def fake_publish(conn, run_id, *, affected_sports, **kw):
        [sport] = affected_sports
        if sport == "ski":
            raise PilotRejected("ski rating shrank below 80% of the comparable published version")
        return None if sport == "trail" else {"run": 10, "triathlon": 11}[sport]

    monkeypatch.setattr(publication, "publish_rating", fake_publish)
    monkeypatch.setattr(publication, "recalculate_rating_sync", lambda conn, **kw: recalculated.append(kw))
    conn = Conn()
    result = publication.publish_nightly(conn, date(2026, 12, 1))

    assert result["published"] == {"run": 10, "triathlon": 11}
    assert set(result["skipped"]) == {"ski", "trail"}
    assert "80%" in result["skipped"]["ski"]
    assert recalculated == [{"as_of": date(2026, 12, 1), "commit": False, "affected_sports": {"ski"}}]
    assert conn.completed == [(2, 10, 77)]
    assert "VALUES ('nightly',NULL," in conn.inserted
    assert "ON CONFLICT (event_code) WHERE kind = 'nightly' DO NOTHING" in conn.inserted


def test_comparable_count_ignores_period():
    from app.modules.rating.publication_repository import RatingPublicationRepository

    executed = []

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, sql, params):
            executed.append((" ".join(sql.split()), params))

        def fetchone(self):
            return (42,)

    class Connection:
        def cursor(self):
            return Cursor()

    assert RatingPublicationRepository(Connection()).comparable_count(7, "trail-v1") == 42
    sql, params = executed[0]
    assert "period" not in sql and params == (7, "trail-v1")


def test_repeat_publish_returns_version_of_requested_sport(monkeypatch):
    class Repo:
        def __init__(self, connection):
            pass

        def previous_version(self, sport):
            return None

        def existing_versions(self, run_id):
            return {"triathlon": 1, "trail": 2}

    def no_recalc(*args, **kwargs):
        raise AssertionError("repeat publication must not recalculate")

    monkeypatch.setattr(publication, "RatingPublicationRepository", Repo)
    monkeypatch.setattr(publication, "recalculate_rating_sync", no_recalc)

    assert publication.publish_rating(Conn(), 77, affected_sports={"trail"}, require_running=False) == 2
    assert publication.publish_rating(Conn(), 77, affected_sports={"triathlon"}, require_running=False) == 1
