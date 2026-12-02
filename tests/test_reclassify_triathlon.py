"""План переклассификации на фейковом соединении; запись и пересчёт требуют PG и здесь не проверяются."""

from scripts import reclassify_triathlon
from scripts.reclassify_triathlon import plan


class Con:
    def execute(self, sql):
        return self

    def fetchall(self):
        return [(1, "Полужелезная дистанция", "full", 90.0), (2, "Спринт", "sprint", None),
                (3, "Сириус", "half", None), (4, "Железная дистанция", None, None)]


def test_plan_lists_only_changed_races():
    assert plan(Con()) == [(1, "Полужелезная дистанция", "full", "half"), (3, "Сириус", "half", None),
                           (4, "Железная дистанция", None, "full")]


class PublishCon:
    def __init__(self):
        self.sql = []
        self.commits = 0

    def execute(self, sql, params=None):
        self.sql.append((sql, params))
        return self

    def fetchone(self):
        return (7,)

    def commit(self):
        self.commits += 1


def test_publish_creates_run_and_publishes_triathlon_version(monkeypatch):
    calls = []

    def fake_publish(conn, run_id, **kwargs):
        calls.append((run_id, kwargs))
        return 42

    monkeypatch.setattr(reclassify_triathlon, "publish_rating", fake_publish)
    conn = PublishCon()
    assert reclassify_triathlon.publish(conn) == 42
    assert calls == [(7, {"affected_sports": {"triathlon"}, "require_running": False})]
    assert conn.sql[0][1][0].startswith("reclassify:") and conn.commits == 1
