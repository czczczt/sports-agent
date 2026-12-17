"""Эстафеты триатлона: тип команды, лидер/медиана по типу, доли участников (SPEC v1.3 §9.3)."""
import json
from datetime import date

from app.modules.rating.recalculation import recalculate_rating_sync


class FakeCursor:
    def __init__(self, rows, members):
        self.rows = rows
        self.members = members
        self.inserted_scores = []
        self.member_scores = []
        self._last = ""

    def execute(self, sql, params=None):
        self._last = " ".join(sql.split())

    def executemany(self, sql, rows):
        if "INSERT INTO rating_score" in sql:
            self.inserted_scores = list(rows)
        if "INSERT INTO relay_member_score" in sql:
            self.member_scores = list(rows)

    def fetchall(self):
        if "FROM result r JOIN race ra" in self._last:
            return self.rows
        if "FROM relay_member WHERE result_id" in self._last:
            return self.members
        return []

    def fetchone(self):
        return None


class FakeConnection:
    def __init__(self, rows, members):
        self.cursor_obj = FakeCursor(rows, members)

    def cursor(self):
        return self.cursor_obj

    def commit(self):
        pass


def _team(rid, gender, chip, age_group):
    return (
        rid, 5, "FIN", None, gender, chip, None, None, None, None,
        None, None, "triathlon", "olympic", None, False, "regular", date(2026, 6, 1), age_group, True, False,
    )


def _recalculate(members):
    rows = [
        _team(1, "M", 3600.0, "Relay.Male"),
        _team(2, "M", 4200.0, "Relay.Male"),
        _team(3, None, 3000.0, "Relay.Mix"),
        _team(4, "F", 5000.0, "Relay.Female"),
    ]
    conn = FakeConnection(rows, members)
    recalculate_rating_sync(conn, as_of=date(2026, 11, 20), commit=False, affected_sports={"triathlon"})
    team = {row[0]: row for row in conn.cursor_obj.inserted_scores}
    shares = {row[0]: row for row in conn.cursor_obj.member_scores}
    return team, shares


def test_team_leader_and_median_are_per_team_type():
    team, _ = _recalculate([])
    male = json.loads(team[1][4])
    assert (male["leader_time_s"], male["median_time_s"], male["group"], male["group_size"]) == (3600.0, 3900.0, "M", 2)
    assert male["relay"] is True and team[1][2] == 2510.0
    mixed = json.loads(team[3][4])
    assert (mixed["group"], mixed["group_size"], mixed["leader_time_s"]) == ("mix", 1, 3000.0)
    assert team[3][2] == 2500.0
    assert json.loads(team[4][4])["group"] == "F"


def test_member_share_is_team_points_times_legs_over_three():
    _, shares = _recalculate([(101, 1, 2), (102, 1, 1), (103, 3, 3)])
    assert shares[101][2] == 2510.0 * 2 / 3
    assert shares[102][2] == 2510.0 / 3
    assert shares[103][2] == 2500.0
    breakdown = json.loads(shares[101][4])
    assert breakdown["team_points"] == 2510.0
    assert breakdown["legs"] == 2
    assert breakdown["team_type"] == "M"
    assert breakdown["relay"] is True
    assert breakdown["bgr"] == 1.0 and breakdown["kdist"] == 1.0
    assert breakdown["r_max"] == 2500.0 and breakdown["b_med"] == 10.0
    assert breakdown["points"] == 2510.0 * 2 / 3

