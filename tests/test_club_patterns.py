import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.api import admin_clubs
from app.api.auth import get_current_user, require_admin
from app.core.postgres import get_session
from app.main import app
from app.modules.auth.schemas import UserOut
from app.modules.matching import club_rerun, clubs
from parser_running.normalize import DEFAULT_CLUB_PATTERNS, club_matcher, is_sber_club, translit

ADMIN = UserOut(id=1, username="root", role="admin", display_name="Root")


@pytest.mark.parametrize("name", [
    "SBERTEAM", "SBERбарнаул", "TeamSber", "СберРядом", "ПАО Сбербанк", "ПАО «Сбербанк»", "СБЕР",
    "СТТ", "stt-team", "STT", "сбт", "Стт 2", "Sber Triathlon Team",
])
def test_default_patterns_detect_sber(name):
    assert is_sber_club(name)


@pytest.mark.parametrize("name", [
    "Айсберг-Ран", "АЙСБЕРГ", 'ЦП и ЗП "Айсберг"', "Iceberg Club", "JusTTri", "Jostt", "sttation", "Динамо", "", None,
])
def test_default_patterns_reject_others(name):
    assert not is_sber_club(name)


def test_any_name_matching_is_enough_and_exclude_is_per_name():
    assert is_sber_club(None, "sberufa")
    assert not is_sber_club('ЦП и ЗП "Айсберг"', "Cp_i_zp_aysberg")
    assert is_sber_club("Айсберг", "Сбер")


def test_translit_is_case_insensitive_and_cross_alphabet():
    assert translit("СберРядом") == "sberryadom"
    assert club_matcher((("include", "substring", "СБЕР"),))(("sber",))
    assert club_matcher((("include", "substring", "sber"),))(("Сбер",))


def test_word_pattern_respects_boundaries_and_digits():
    match = club_matcher((("include", "word", "стт"),))
    assert match(("СТТ",)) and match(("стт-москва",)) and match(("Клуб СТТ 2",))
    assert not match(("Эстетт",)) and not match(("стттест",))


def test_exclude_word_and_empty_pattern_set():
    patterns = (("include", "substring", "сбер"), ("exclude", "word", "сберкот"))
    assert not club_matcher(patterns)(("Сберкот",))
    assert not club_matcher(patterns)(("Сберкот Плюс",))
    assert not is_sber_club("Сбер", patterns=())
    assert not club_matcher((("include", "substring", "  "),))(("anything",))


def test_split_clubs_reports_matched_and_near_misses():
    stats = [
        {"club": "Сбербанк", "rows": 5, "athletes": 2},
        {"club": "Айсберг", "rows": 9, "athletes": 0},
        {"club": "СБ Динамо", "rows": 3, "athletes": 1},
        {"club": "Спартак", "rows": 4, "athletes": 4},
        {"club": "СТТ", "rows": 7, "athletes": 3},
    ]
    report = clubs.split_clubs(stats, DEFAULT_CLUB_PATTERNS)
    assert [c["club"] for c in report["matched"]] == ["СТТ", "Сбербанк"]
    assert [c["club"] for c in report["near_misses"]] == ["СБ Динамо"]


class _Con:
    def __init__(self, rows):
        self.rows, self.queries = rows, 0

    def execute(self, sql, params=None):
        self.queries += 1
        return self

    def fetchall(self):
        return self.rows


def test_load_patterns_caches_until_invalidated():
    clubs.invalidate()
    con = _Con([("include", "substring", "сбер")])
    assert clubs.is_sber_club(con, "Сбер") and clubs.is_sber_club(con, "Сбер")
    assert con.queries == 1
    clubs.invalidate()
    con.rows = [("include", "substring", "динамо")]
    assert not clubs.is_sber_club(con, "Сбер") and clubs.is_sber_club(con, "Динамо")
    assert con.queries == 2
    clubs.invalidate()


class _Result:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _RerunCon:
    def __init__(self):
        self.audit, self.updates, self.linked, self.reasons = [], [], set(), []

    def cursor(self):
        outer = self

        class Cur:
            def executemany(self, sql, params):
                outer.updates.extend(params)

        return Cur()

    def execute(self, sql, params=None):
        if "FROM club_pattern" in sql:
            return _Result([("include", "substring", "сбер"), ("exclude", "substring", "айсберг")])
        if "SELECT DISTINCT club_raw" in sql:
            return _Result([("Сбербанк",), ("Айсберг-Ран",)])
        if "FROM club" in sql:
            return _Result([(1, "Сбербанк", False), (2, "Айсберг-Ран", True), (3, "Динамо", False)])
        if "ra.race_type = 'individual'" in sql:
            assert params[0] == ["Сбербанк"]
            return _Result([(10, "Иванов Иван", "M", 1990, None, "Сбербанк", None, None, 2026)])
        if "FROM result_athlete WHERE" in sql:
            return _Result([(1,)] if params[0] in self.linked else [])
        if "FROM athlete a" in sql:
            return _Result([
                (7, "Айсберг-Ран", None, ["Айсберг-Ран"]),
                (8, "Сбербанк", "club_pattern_excluded", ["Спартак"]),
                (9, "Старый", None, ["Динамо"]),
                (10, "Айсберг", "club_pattern_excluded", ["Айсберг"]),
            ])
        if "UPDATE athlete SET review_reason" in sql:
            self.reasons.append((params[0] if "= %s" in sql else None, sorted(params[-1])))
            return _Result([])
        if "INSERT INTO audit_log" in sql:
            self.audit.append((params[1], params[3]))
            return _Result([])
        raise AssertionError(sql)


def test_rerun_updates_clubs_links_rows_and_flags_orphans(monkeypatch):
    con = _RerunCon()
    seen = []

    def link(c, result_id, row, year):
        seen.append((result_id, row["club_raw"], year))
        c.linked.add(result_id)

    monkeypatch.setattr(club_rerun, "_link_athlete", link)
    summary = club_rerun.rerun_detector(con, user_id=5)
    assert sorted(con.updates) == [(False, 2), (True, 1)]
    assert seen == [(10, "Сбербанк", 2026)]
    assert summary == {"matching_clubs": 1, "clubs_updated": 2, "rows_linked": 1, "athletes_flagged": 2, "athletes_restored": 1}
    flagged = [entity_id for action, entity_id in con.audit if action == "club_pattern_flag"]
    assert flagged == [7, 9]
    assert con.reasons == [("club_pattern_excluded", [7, 9]), (None, [8])]
    assert con.audit[-1][0] == "club_detector_rerun"
    clubs.invalidate()


class _Session:
    async def commit(self):
        pass

    async def rollback(self):
        pass


@pytest.fixture
def http(monkeypatch):
    app.dependency_overrides[require_admin] = lambda: ADMIN
    app.dependency_overrides[get_current_user] = lambda: ADMIN
    app.dependency_overrides[get_session] = lambda: _Session()
    audit = []

    async def log_audit(self, user_id, action, entity_id, diff):
        audit.append((action, entity_id, diff))

    monkeypatch.setattr(admin_clubs.ClubPatternsRepository, "log_audit", log_audit)
    client = TestClient(app)
    client.audit = audit
    yield client
    app.dependency_overrides.clear()


def _item(pattern_id=11):
    return {"id": pattern_id, "kind": "exclude", "match": "substring", "pattern": "динамо",
            "created_by": "root", "created_at": "2026-12-01"}


def test_add_pattern_normalizes_and_audits(http, monkeypatch):
    seen = {}

    async def add(self, data, user_id):
        seen["data"] = data.model_dump()
        return 11

    async def list_patterns(self):
        return [_item()]

    monkeypatch.setattr(admin_clubs.ClubPatternsRepository, "add", add)
    monkeypatch.setattr(admin_clubs.ClubPatternsRepository, "list_patterns", list_patterns)
    resp = http.post("/api/admin/club-patterns", json={"kind": "exclude", "match": "substring", "pattern": "  Динамо "})
    assert resp.status_code == 201, resp.text
    assert seen["data"]["pattern"] == "динамо"
    assert http.audit[0][0] == "club_pattern_add" and http.audit[0][1] == 11


def test_add_pattern_rejects_blank_bad_kind_and_duplicates(http, monkeypatch):
    assert http.post("/api/admin/club-patterns", json={"kind": "include", "match": "word", "pattern": "  "}).status_code == 422
    assert http.post("/api/admin/club-patterns", json={"kind": "maybe", "match": "word", "pattern": "x"}).status_code == 422

    async def add(self, data, user_id):
        raise IntegrityError("x", {}, Exception())

    monkeypatch.setattr(admin_clubs.ClubPatternsRepository, "add", add)
    resp = http.post("/api/admin/club-patterns", json={"kind": "include", "match": "word", "pattern": "стт"})
    assert resp.status_code == 409
    assert http.audit == []


def test_delete_pattern_and_missing(http, monkeypatch):
    async def remove(self, pattern_id):
        return {"kind": "include", "match": "word", "pattern": "стт"} if pattern_id == 3 else None

    monkeypatch.setattr(admin_clubs.ClubPatternsRepository, "remove", remove)
    assert http.delete("/api/admin/club-patterns/3").status_code == 204
    assert http.audit[0][0] == "club_pattern_delete"
    assert http.delete("/api/admin/club-patterns/4").status_code == 404


def test_report_endpoint_uses_current_patterns(http, monkeypatch):
    async def club_stats(self):
        return [{"club": "Сбербанк", "rows": 2, "athletes": 1}, {"club": "СБ Север", "rows": 1, "athletes": 0}]

    async def triples(self):
        return list(DEFAULT_CLUB_PATTERNS)

    monkeypatch.setattr(admin_clubs.ClubPatternsRepository, "club_stats", club_stats)
    monkeypatch.setattr(admin_clubs.ClubPatternsRepository, "pattern_triples", triples)
    body = http.get("/api/admin/club-patterns/report").json()
    assert body["matched"] == [{"club": "Сбербанк", "rows": 2, "athletes": 1}]
    assert body["near_misses"] == [{"club": "СБ Север", "rows": 1, "athletes": 0}]


def test_rerun_enqueue_and_conflict(http, monkeypatch):
    from contextlib import asynccontextmanager

    from procrastinate.exceptions import AlreadyEnqueued

    import app.worker as worker

    deferred = []

    class Configured:
        def __init__(self, fail):
            self.fail = fail

        async def defer_async(self, **kw):
            if self.fail:
                raise AlreadyEnqueued("dup")
            deferred.append(kw)

    class Conn:
        @asynccontextmanager
        async def transaction(self):
            yield

    @asynccontextmanager
    async def fake_connection():
        yield Conn()

    state = {"fail": False}
    monkeypatch.setattr(admin_clubs, "connection", fake_connection)
    monkeypatch.setattr(worker.rerun_club_detector_task, "configure", lambda **kw: Configured(state["fail"]))
    assert http.post("/api/admin/club-patterns/rerun").status_code == 202
    assert deferred == [{"user_id": 1}]
    state["fail"] = True
    assert http.post("/api/admin/club-patterns/rerun").status_code == 409


def test_rerun_status(http, monkeypatch):
    async def rerun_status(self):
        return {"job_status": "succeeded", "finished_at": "2026-12-01", "summary": {"rows_linked": 2}}

    monkeypatch.setattr(admin_clubs.ClubPatternsRepository, "rerun_status", rerun_status)
    assert http.get("/api/admin/club-patterns/rerun").json()["summary"] == {"rows_linked": 2}


def test_club_pattern_routes_are_admin_only():
    app.dependency_overrides[get_current_user] = lambda: UserOut(id=2, username="c", role="captain", display_name="C")
    app.dependency_overrides[get_session] = lambda: _Session()
    try:
        client = TestClient(app)
        assert client.get("/api/admin/club-patterns").status_code == 403
        assert client.post("/api/admin/club-patterns/rerun").status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_rr_connector_uses_db_patterns_for_club_enrichment():
    from parser_running.rr_platform import RRConnector

    event = {"id": 1, "races": [{"id": 5, "name": "10 км", "distance": 10, "filters": {"raceClubs": [
        {"code": "dyn", "title": "Динамо"}, {"code": "ice", "title": "Айсберг"}]}}]}
    default = RRConnector("russiarunning")
    assert default.races({}, event=event)[0]["_sber_clubs"] == []
    custom = RRConnector("russiarunning", patterns=(("include", "substring", "динамо"),))
    assert custom.races({}, event=event)[0]["_sber_clubs"] == [("dyn", "Динамо")]


def test_sources_pass_db_patterns_to_rr_adapter(monkeypatch):
    import app.pipeline.russia_running as rr
    from app.pipeline import sources

    seen = {}
    monkeypatch.setattr(clubs, "fetch_patterns", lambda: (("include", "word", "рр"),))
    monkeypatch.setattr(rr, "fetch_event", lambda code, **kw: seen.update(code=code, **kw) or {"ok": True})
    assert sources.fetch_event("russiarunning", "ev1") == {"ok": True}
    assert seen == {"code": "ev1", "source": "russiarunning", "patterns": (("include", "word", "рр"),)}


@pytest.mark.parametrize("body, fragment", [
    ({"kind": "include", "match": "substring", "pattern": "сб"}, "минимум 3"),
    ({"kind": "exclude", "match": "substring", "pattern": " ab "}, "минимум 3"),
    ({"kind": "include", "match": "word", "pattern": "с"}, "минимум 2"),
    ({"kind": "include", "match": "word", "pattern": "ьъ"}, "транслитерации"),
    ({"kind": "include", "match": "substring", "pattern": "ььь"}, "транслитерации"),
])
def test_add_pattern_rejects_too_short_or_empty_translit(http, body, fragment):
    resp = http.post("/api/admin/club-patterns", json=body)
    assert resp.status_code == 422
    assert fragment in resp.text
    assert http.audit == []


def test_add_pattern_accepts_minimum_lengths(http, monkeypatch):
    async def add(self, data, user_id):
        return 11

    async def list_patterns(self):
        return [_item()]

    monkeypatch.setattr(admin_clubs.ClubPatternsRepository, "add", add)
    monkeypatch.setattr(admin_clubs.ClubPatternsRepository, "list_patterns", list_patterns)
    assert http.post("/api/admin/club-patterns", json={"kind": "include", "match": "substring", "pattern": "abc"}).status_code == 201
    assert http.post("/api/admin/club-patterns", json={"kind": "include", "match": "word", "pattern": "тт"}).status_code == 201
