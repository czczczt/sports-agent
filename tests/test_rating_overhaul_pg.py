"""Фильтры рейтинга по возрасту, статусу и диапазону дат на всех трёх путях выдачи; former и excluded (PostgreSQL)."""

import psycopg
import pytest

ATHLETES = (
    (10, "Альфа Анна", "F", 1990, "presumed", "Клуб А", None),
    (11, "Браво Борис", "M", 1985, "confirmed", None, None),
    (12, "Чарли Чарльз", "M", 1980, "former", "Клуб Ч", None),
    (13, "Дельта Дмитрий", "M", 1990, "presumed", "Клуб Д", "now()"),
    (14, "Эхо Эдуард", "M", None, "presumed", "Лично", None),
)
POINTS = {10: 500.0, 11: 400.0, 12: 300.0, 13: 200.0, 14: 100.0}


def _seed(url, path):
    with psycopg.connect(url) as con:
        con.execute("DELETE FROM rating_score")
        con.execute("DELETE FROM rating_entry")
        for aid, name, gender, year, status, club, excluded in ATHLETES:
            con.execute(
                "INSERT INTO athlete(id, display_name, name_key, gender, birth_year, employee_status, club, starts_count, excluded_at)"
                f" VALUES (%s, %s, %s, %s, %s, %s, %s, 1, {excluded or 'NULL'})",
                (aid, name, name.lower(), gender, year, status, club),
            )
            con.execute(
                "INSERT INTO result(id, race_id, full_name_raw, gender, status, position, chip_time_s)"
                " VALUES (%s, 1, %s, %s, 'FIN', %s, 2000)",
                (aid, name, gender, aid),
            )
            con.execute("INSERT INTO result_athlete(result_id, athlete_id) VALUES (%s, %s)", (aid, aid))
            con.execute(
                "INSERT INTO rating_score(result_id, formula_version, points, breakdown_json) VALUES (%s, 'run-v1', %s, '{}')",
                (aid, POINTS[aid]),
            )
            if path == "legacy":
                con.execute(
                    "INSERT INTO rating_entry(sport, period_type, period_start, period_end, athlete_id,"
                    " formula_version, points, best_points, starts_count, rank)"
                    " VALUES ('run', 'rolling', '2025-12-01', '2026-12-01', %s, 'run-v1', %s, %s, 1, 1)",
                    (aid, POINTS[aid], POINTS[aid]),
                )
        if path == "published":
            run_id = con.execute(
                "INSERT INTO pilot_run(source_id, event_code, status, phase) VALUES (1, 'x', 'succeeded', 'done')"
                " RETURNING id"
            ).fetchone()[0]
            version_id = con.execute(
                "INSERT INTO rating_version(run_id, formula_version, period_start, period_end, athlete_count, sport)"
                " VALUES (%s, 'run-v1', '2025-12-01', '2026-12-01', 5, 'run') RETURNING id",
                (run_id,),
            ).fetchone()[0]
            for aid, name, gender, year, *_ in ATHLETES:
                con.execute(
                    "INSERT INTO rating_version_row(version_id, athlete_id, display_name, birth_year, gender,"
                    " name_key, points, best_points, starts_count, rank) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 1, 1)",
                    (version_id, aid, name, year, gender, name.lower(), POINTS[aid], POINTS[aid]),
                )
            con.execute(
                "INSERT INTO rating_publication(sport, version_id) VALUES ('run', %s)"
                " ON CONFLICT (sport) DO UPDATE SET version_id = EXCLUDED.version_id",
                (version_id,),
            )


@pytest.fixture(params=["published", "archive", "legacy"])
def rating(request, client, imported_url, session_headers):
    _seed(imported_url, request.param)
    headers = session_headers("user")
    base = "date_from=2026-10-01&date_to=2026-11-30" if request.param == "archive" else ""

    def fetch(query=""):
        res = client.get("/api/rating?" + "&".join(part for part in (base, query) if part), headers=headers)
        assert res.status_code == 200, res.text
        return res.json()

    return fetch


def ids(page):
    return [row["athlete_id"] for row in page["rows"]]


def test_default_hides_excluded_keeps_former_and_exposes_club_and_status(rating):
    page = rating()
    assert ids(page) == [10, 11, 12, 14]
    assert page["total"] == 4
    rows = {row["athlete_id"]: row for row in page["rows"]}
    assert rows[12]["employee_status"] == "former"
    assert rows[10]["employee_status"] == "presumed"
    assert rows[10]["club"] == "Клуб А"
    assert rows[11]["club"] is None
    assert rows[14]["club"] is None
    assert [row["rank"] for row in page["rows"]] == [1, 2, 3, 4]


def test_age_range_recomputes_ranks_and_drops_unknown_birth_year(rating):
    page = rating("age_from=35&age_to=45")
    assert ids(page) == [10, 11]
    assert [row["rank"] for row in page["rows"]] == [1, 2]
    assert ids(rating("age_from=40")) == [11, 12]
    assert ids(rating("age_to=36")) == [10]
    assert ids(rating("age_from=0")) == [10, 11, 12]


@pytest.mark.parametrize(
    ("employee", "expected"),
    [("all", [10, 11, 12, 14]), ("confirmed", [11]), ("active", [10, 11, 14]), ("former", [12])],
)
def test_employee_filter(rating, employee, expected):
    assert ids(rating(f"employee={employee}")) == expected


def test_filters_combine_with_gender_and_search(rating):
    assert ids(rating("employee=active&gender=M")) == [11, 14]
    assert ids(rating("age_from=35&gender=M")) == [11, 12]
    assert ids(rating("search=Чарли")) == [12]


def test_me_row_respects_filters(client, imported_url, session_headers, rating):
    headers = session_headers("user")
    res = client.get("/api/rating?athlete_id=12&employee=former", headers=headers)
    assert res.status_code == 200
    me = res.json()["me_row"]
    assert me is None or me["athlete_id"] == 12


def test_archive_range_has_no_rank_delta(client, imported_url, session_headers):
    _seed(imported_url, "archive")
    res = client.get(
        "/api/rating?date_from=2026-10-01&date_to=2026-11-30", headers=session_headers("user")
    )
    assert res.status_code == 200
    page = res.json()
    assert page["period_start"] == "2026-10-01" and page["period_end"] == "2026-11-30"
    assert all(row["rank_delta"] is None for row in page["rows"])


def test_date_range_outside_results_is_empty(client, imported_url, session_headers):
    _seed(imported_url, "archive")
    res = client.get("/api/rating?date_from=2025-01-01&date_to=2025-03-01", headers=session_headers("user"))
    assert res.json()["rows"] == []


def test_admin_can_exclude_and_restore(client, imported_url, session_headers):
    _seed(imported_url, "published")
    admin, user = session_headers("admin"), session_headers("user")
    first = client.post("/api/admin/athletes/10/exclude", headers=admin)
    assert first.status_code == 200, first.text
    assert first.json()["athlete_id"] == 10 and first.json()["excluded_at"]
    with psycopg.connect(imported_url) as con:
        excluded_by = con.execute("SELECT excluded_by FROM athlete WHERE id=10").fetchone()[0]
        admin_id = con.execute("SELECT id FROM app_user WHERE username='admin'").fetchone()[0]
    assert excluded_by == admin_id
    again = client.post("/api/admin/athletes/10/exclude", headers=admin)
    assert again.json()["excluded_at"] == first.json()["excluded_at"]
    assert 10 not in ids(client.get("/api/rating", headers=user).json())
    detail = client.get("/api/admin/athletes/10", headers=admin).json()
    assert detail["excluded_at"] == first.json()["excluded_at"]
    listed = client.get("/api/admin/athletes?limit=200", headers=admin).json()
    assert next(a for a in listed if a["id"] == 10)["excluded_at"]

    restored = client.post("/api/admin/athletes/10/restore", headers=admin)
    assert restored.status_code == 200 and restored.json()["excluded_at"] is None
    assert 10 in ids(client.get("/api/rating", headers=user).json())
    assert client.get("/api/admin/athletes/10", headers=admin).json()["excluded_at"] is None


def test_exclude_is_admin_only_and_404_for_unknown(client, imported_url, session_headers):
    _seed(imported_url, "published")
    for role in ("captain", "user"):
        assert client.post("/api/admin/athletes/10/exclude", headers=session_headers(role)).status_code == 403
        assert client.post("/api/admin/athletes/10/restore", headers=session_headers(role)).status_code == 403
    assert client.post("/api/admin/athletes/99999/exclude", headers=session_headers("admin")).status_code == 404
    with psycopg.connect(imported_url) as con:
        assert con.execute("SELECT excluded_at FROM athlete WHERE id=10").fetchone()[0] is None


def test_former_profile_is_open_excluded_is_404_for_user(client, imported_url, session_headers):
    _seed(imported_url, "published")
    user, admin = session_headers("user"), session_headers("admin")
    for endpoint in ("summary", "results"):
        assert client.get(f"/api/athletes/12/{endpoint}", headers=user).status_code == 200
        assert client.get(f"/api/athletes/13/{endpoint}", headers=user).status_code == 404
        assert client.get(f"/api/athletes/13/{endpoint}", headers=admin).status_code == 200
    assert client.get("/api/athletes/13/summary", headers=admin).json()["athlete"]["excluded_at"]


def test_excluded_athlete_hidden_from_athlete_search(client, imported_url, session_headers):
    _seed(imported_url, "published")
    found = client.get("/api/athletes/search?last_name=Дельта", headers=session_headers("user")).json()
    assert found == []
    found = client.get("/api/athletes/search?last_name=Чарли", headers=session_headers("user")).json()
    assert [row["id"] for row in found] == [12]


def test_former_status_blocks_login_and_revokes_sessions(client, imported_url, session_headers):
    admin = session_headers("admin")
    with psycopg.connect(imported_url) as con:
        con.execute("UPDATE app_user SET athlete_id=1 WHERE username='user'")
    user = session_headers("user")
    assert client.get("/api/auth/me", headers=user).status_code == 200
    res = client.patch("/api/admin/athletes/1", json={"employee_status": "former"}, headers=admin)
    assert res.status_code == 200, res.text
    with psycopg.connect(imported_url) as con:
        assert con.execute("SELECT status FROM app_user WHERE username='user'").fetchone()[0] == "blocked"
        assert con.execute("SELECT excluded_at FROM athlete WHERE id=1").fetchone()[0] is None
    assert client.get("/api/auth/me", headers=user).status_code in (401, 403)
    assert client.post("/api/auth/login", json={"username": "user", "password": "user"}).status_code == 403
