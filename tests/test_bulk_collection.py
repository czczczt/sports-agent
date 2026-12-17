"""The bulk admin workflow through HTTP, Procrastinate and PostgreSQL."""

import asyncio

import pytest
from procrastinate import App, PsycopgConnector, RetryStrategy

BASE = "/api/admin/collection"


@pytest.fixture
def bulk_client(pilot_client, migrated_url, monkeypatch):
    from app.modules.bulk_collection import collection, publication_service

    monkeypatch.setattr(publication_service, "DATABASE_URL", migrated_url)
    monkeypatch.setattr(collection, "discover_public_catalog", lambda *_: ([], {}))
    return pilot_client


def test_bulk_collection_source_catalog_is_admin_only(bulk_client):
    response = bulk_client.get(f"{BASE}/sources")
    assert response.status_code == 401
    assert bulk_client.post("/api/auth/login", json={"username": "user", "password": "user"}).status_code == 200
    assert bulk_client.get(f"{BASE}/sources").status_code == 403
    assert bulk_client.post("/api/auth/login", json={"username": "admin", "password": "admin"}).status_code == 200

    response = bulk_client.get(f"{BASE}/sources")
    assert response.status_code == 200, response.text
    catalog = {source["code"]: source for source in response.json()}
    assert catalog and all(source["automatic"] for source in catalog.values())



def _protocol(source, code, title, seconds, *, canonical_url=None):
    site = {"resultszone": "https://results.zone", "probeg": "https://probeg.org", "grom": "https://grom.place",
            "myfinish": "https://new.myfinish.info"}
    url = f"{site[source]}/{code}"
    return {
        "competition": {
            "external_id": code, "code": code, "title": title, "date_begin": "2020-06-14",
            "place": "Екатеринбург", "sport": "run", "url": url, "canonical_url": canonical_url,
        },
        "races": [{
            "race": {
                "external_id": "5k", "name_raw": "5 км", "distance_km": 5.0, "sport": "run",
                "race_type": "individual", "is_final": True, "place_by": "gun",
                "total_count": len(seconds), "url": url,
            },
            "rows": [{
                "external_participant_id": str(position), "full_name_raw": f"Участник {position}",
                "gender": "M", "status": "FIN", "place_abs": position, "gun_time_s": time,
            } for position, time in enumerate(seconds, start=1)],
        }],
    }


def _consume_bulk_jobs(client, url, batch_id):
    from app.worker import bulk_discover_task, bulk_event_task

    async def drain():
        worker = App(connector=PsycopgConnector(conninfo=url))
        for task in (bulk_discover_task, bulk_event_task):
            worker.task(name=task.name, queue="bulk-collect", pass_context=True,
                        retry=RetryStrategy(max_attempts=3, wait=0))(task.func)
        async with worker.open_async():
            running = asyncio.create_task(worker.run_worker_async(queues=["bulk-collect"], concurrency=3))
            try:
                for _ in range(150):
                    if running.done():
                        running.result()
                        raise AssertionError("The worker exited before completing the batch")
                    response = await asyncio.to_thread(client.get, f"{BASE}/batches/{batch_id}")
                    assert response.status_code == 200, response.text
                    detail = response.json()
                    if not any(row["status"] in {"queued", "running"} for row in detail["sources"]):
                        return
                    await asyncio.sleep(0.1)
                raise AssertionError(detail)
            finally:
                running.cancel()
                await asyncio.gather(running, return_exceptions=True)

    asyncio.run(drain())


def _bulk_batch(client, url, sources, starts):
    assert client.post("/api/auth/login", json={"username": "admin", "password": "admin"}).status_code == 200
    response = client.post(f"{BASE}/batches", json={
        "sources": sources,
        "starts": [{"source": source, "event_code": code} for source, code in starts],
    })
    assert response.status_code == 202, response.text
    batch_id = response.json()["id"]
    _consume_bulk_jobs(client, url, batch_id)
    assert client.get(f"{BASE}/batches").json()[0]["id"] == batch_id
    response = client.get(f"{BASE}/batches/{batch_id}")
    assert response.status_code == 200, response.text
    return response.json()


def test_myfinish_requires_admin_distance_before_publication(bulk_client, migrated_url, monkeypatch):
    import psycopg

    from app.modules.bulk_collection import collection

    payload = _protocol("myfinish", "9523", "Контрольный забег MyFinish", [1200, 1300])
    monkeypatch.setattr(collection, "fetch_event", lambda *_: payload)
    batch = _bulk_batch(bulk_client, migrated_url, ["myfinish"], [("myfinish", "9523")])
    event = batch["events"][0]
    race = event["races"][0]
    assert race["protocols"][0]["requires_distance_confirmation"]
    url = f"{BASE}/batches/{batch['id']}/approve"
    body = {"draft_ids": event["draft_ids"], "preview_revision": batch["preview_revision"]}
    resolution = {"race_key": race["key"], "protocol_key": race["preferred_protocol_key"]}

    response = bulk_client.post(url, json=body)
    assert response.status_code == 200 and response.json()["published_races"] == 0
    response = bulk_client.post(url, json={**body, "resolutions": [resolution]})
    assert response.status_code == 422
    with psycopg.connect(migrated_url) as conn:
        assert conn.execute("SELECT count(*) FROM race").fetchone()[0] == 0

    confirm_url = f"{BASE}/batches/{batch['id']}/confirm-distance"
    confirmation = {"protocol_key": resolution["protocol_key"], "preview_revision": batch["preview_revision"]}
    assert bulk_client.post(confirm_url, json={**confirmation, "distance_m": 0}).status_code == 422
    assert bulk_client.post(confirm_url, json={**confirmation, "distance_m": 5712}).status_code == 204
    assert bulk_client.get("/api/events").json() == []
    refreshed = bulk_client.get(f"{BASE}/batches/{batch['id']}").json()
    refreshed_protocol = refreshed["events"][0]["races"][0]["protocols"][0]
    assert refreshed_protocol["distance_m"] == 5712 and not refreshed_protocol["requires_distance_confirmation"]
    approval = {**body, "preview_revision": refreshed["preview_revision"]}
    response = bulk_client.post(url, json=approval)
    assert response.status_code == 200, response.text
    assert response.json()["published_races"] == 1
    assert bulk_client.post(url, json=approval).json() == response.json()
    with psycopg.connect(migrated_url) as conn:
        assert conn.execute("SELECT distance_m FROM race").fetchone()[0] == 5712
        assert conn.execute(
            "SELECT diff->>'confirmed_distance_m' FROM audit_log WHERE action='confirm_protocol_distance'"
        ).fetchone()[0] == "5712"
        assert conn.execute("SELECT payload->'races'->0->'race'->>'distance_km' FROM bulk_draft").fetchone()[0] == "5.0"


def test_bulk_collection_shows_one_official_competition_before_approval(bulk_client, migrated_url, monkeypatch):
    from app.modules.bulk_collection import collection

    official_times = list(range(1200, 1500))
    mirror_times = official_times[:298]

    def external(source, event_code):
        if source == "resultszone":
            return _protocol(source, event_code, "Летний тестовый забег", official_times)
        return _protocol(source, event_code, "Летний тестовый забег", mirror_times,
                         canonical_url="https://results.zone/official")

    monkeypatch.setattr(collection, "fetch_event", external)
    batch = _bulk_batch(bulk_client, migrated_url, ["resultszone", "probeg"],
                        [("resultszone", "official"), ("probeg", "mirror")])
    [event] = batch["events"]
    assert event["participants"] == 300
    assert event["source"] == "resultszone"
    [race] = event["races"]
    assert not race["warning"] and len(race["protocols"]) == 2
    assert {p["source"]: p["participants"] for p in race["protocols"]} == {"resultszone": 300, "probeg": 298}
    assert bulk_client.get("/api/events").json() == []

    path = f"{BASE}/batches/{batch['id']}/approve"
    command = {"draft_ids": event["draft_ids"], "resolutions": [], "preview_revision": batch["preview_revision"]}
    approved = bulk_client.post(path, json=command)
    assert approved.status_code == 200, approved.text
    replay = bulk_client.post(path, json=command)
    assert replay.status_code == 200, replay.text
    assert replay.json() == approved.json()
    [published] = bulk_client.get("/api/events").json()
    [race] = published["races"]
    assert published["source_name"] == "resultszone"
    assert len(bulk_client.get(f"/api/races/{race['id']}/results?limit=500").json()) == 300

    mirror_times.append(1498)
    refresh = _bulk_batch(bulk_client, migrated_url, ["probeg"], [("probeg", "mirror")])
    [updated_event] = refresh["events"]
    assert updated_event["participants"] == 300
    assert not updated_event["is_new"]
    assert not refresh["drafts"][0]["is_new"]


def test_myfinish_distance_review_surfaces_a_published_match_with_a_different_source_length(
    bulk_client, migrated_url, monkeypatch,
):
    from app.modules.bulk_collection import collection

    def external(source, code):
        payload = _protocol(source, code, "Контрольный забег", [1200, 1300] if source == "resultszone" else [1250, 1350])
        payload["races"][0]["race"]["distance_km"] = 5.712 if source == "resultszone" else 5.0
        return payload

    monkeypatch.setattr(collection, "fetch_event", external)
    official = _bulk_batch(bulk_client, migrated_url, ["resultszone"], [("resultszone", "official")])
    assert bulk_client.post(f"{BASE}/batches/{official['id']}/approve", json={
        "draft_ids": official["events"][0]["draft_ids"], "preview_revision": official["preview_revision"],
    }).json()["published_races"] == 1

    batch = _bulk_batch(bulk_client, migrated_url, ["myfinish"], [("myfinish", "9523")])
    path = f"{BASE}/batches/{batch['id']}"
    before = batch["events"][0]["races"][0]
    assert len(before["protocols"]) == 1
    assert bulk_client.post(f"{path}/confirm-distance", json={
        "protocol_key": before["protocols"][0]["key"], "distance_m": 5712,
        "preview_revision": batch["preview_revision"],
    }).status_code == 204
    batch = bulk_client.get(path).json()
    [event] = batch["events"]
    [race] = event["races"]
    assert race["warning"]
    assert {p["source"] for p in race["protocols"]} == {"resultszone", "myfinish"}
    myfinish = next(p for p in race["protocols"] if p["source"] == "myfinish")
    response = bulk_client.post(f"{path}/approve", json={
        "draft_ids": event["draft_ids"], "preview_revision": batch["preview_revision"],
        "resolutions": [{"race_key": race["key"], "protocol_key": myfinish["key"]}],
    })
    assert response.status_code == 200, response.text
    [published] = bulk_client.get("/api/events").json()
    assert published["source_name"] == "myfinish"


def test_bulk_collection_defers_conflict_and_publishes_other_competition(bulk_client, migrated_url, monkeypatch):
    from app.modules.bulk_collection import collection

    def external(source, event_code):
        if event_code == "different":
            return _protocol(source, event_code, "Другой тестовый старт", [1500])
        if source == "resultszone":
            return _protocol(source, event_code, "Летний тестовый забег", [1200, 1300])
        return _protocol(source, event_code, "Летний тестовый забег", [1250, 1350, 1450])

    monkeypatch.setattr(collection, "fetch_event", external)
    batch = _bulk_batch(bulk_client, migrated_url, ["resultszone", "grom"],
                        [("resultszone", "official"), ("grom", "conflict"), ("grom", "different")])
    events = {event["title"]: event for event in batch["events"]}
    disputed = events["Летний тестовый забег"]
    separate = events["Другой тестовый старт"]
    [race] = disputed["races"]
    assert race["warning"]
    assert {p["source"]: p["participants"] for p in race["protocols"]} == {"resultszone": 2, "grom": 3}
    assert all(p["url"] and p["is_final"] is True for p in race["protocols"])
    assert bulk_client.get("/api/events").json() == []

    path = f"{BASE}/batches/{batch['id']}"
    result = bulk_client.post(f"{path}/approve", json={
        "draft_ids": separate["draft_ids"] + disputed["draft_ids"],
        "resolutions": [], "preview_revision": batch["preview_revision"],
    })
    assert result.status_code == 200, result.text
    assert set(result.json()["pending_draft_ids"]) == set(disputed["draft_ids"])
    assert [event["title"] for event in bulk_client.get("/api/events").json()] == ["Другой тестовый старт"]

    stale = bulk_client.post(f"{path}/approve", json={
        "draft_ids": disputed["draft_ids"], "resolutions": [],
        "preview_revision": batch["preview_revision"],
    })
    assert stale.status_code == 409, stale.text
    assert [event["title"] for event in bulk_client.get("/api/events").json()] == ["Другой тестовый старт"]

    preview = bulk_client.get(path).json()
    disputed = next(event for event in preview["events"] if event["title"] == "Летний тестовый забег")
    [race] = disputed["races"]
    official = next(p for p in race["protocols"] if p["source"] == "resultszone")
    result = bulk_client.post(f"{path}/approve", json={
        "draft_ids": disputed["draft_ids"], "preview_revision": preview["preview_revision"],
        "resolutions": [{"race_key": race["key"], "protocol_key": official["key"]}],
    })
    assert result.status_code == 200, result.text
    published = {event["title"]: event for event in bulk_client.get("/api/events").json()}
    [race] = published["Летний тестовый забег"]["races"]
    assert len(bulk_client.get(f"/api/races/{race['id']}/results").json()) == 2



def test_bulk_collection_catalog_continues_after_failed_source(bulk_client, migrated_url, monkeypatch):
    from datetime import UTC, datetime, timedelta

    from app.modules.bulk_collection import collection
    from app.pipeline.errors import PilotRejected
    from parser_running.rr_platform import RRClient

    now = datetime.now(UTC).replace(second=0, microsecond=0)
    catalog = [
        {"id": "recent", "code": "recent", "disciplineCode": "run", "beginDate": (now - timedelta(days=3)).isoformat()},
        {"id": "old", "code": "old", "disciplineCode": "run", "beginDate": (now - timedelta(days=45)).isoformat()},
    ]
    monkeypatch.setattr(RRClient, "event_catalog_page",
                        lambda self, skip, take: {"totalCount": len(catalog), "list": catalog[skip:skip + take]})

    def external(source, event_code):
        if source == "orgeo":
            raise PilotRejected("Only live results")
        event = _protocol("resultszone", event_code, "Тестовый старт " + event_code, [1200])
        event["competition"]["url"] = "https://results.russiarunning.com/event/" + event_code
        return event

    monkeypatch.setattr(collection, "fetch_event", external)
    batch = _bulk_batch(bulk_client, migrated_url, ["russiarunning", "orgeo"], [("orgeo", "live")])
    assert {row["code"]: row["status"] for row in batch["sources"]} == {
        "orgeo": "failed", "russiarunning": "completed",
    }
    assert [row["title"] for row in batch["events"]] == ["Тестовый старт recent"]

    catalog[1]["title"] = "В каталоге изменились данные старта"
    subsequent = _bulk_batch(bulk_client, migrated_url, ["russiarunning"], [])
    assert [row["title"] for row in subsequent["events"]] == ["Тестовый старт old"]


def test_bulk_discovers_tristats_racetime_and_myfinish_without_known_codes(bulk_client, migrated_url, monkeypatch):
    from app.modules.bulk_collection import collection

    codes = {"tristats": "ironstar__sirius__half__2026", "racetime": "TestClassicRace", "myfinish": "9523"}
    discovered = []

    def catalog(source, since, until, previous):
        discovered.append(source)
        return [codes[source]], {codes[source]: "fixture"}

    monkeypatch.setattr(collection, "discover_public_catalog", catalog)
    monkeypatch.setattr(collection, "fetch_event", lambda source, code: _protocol("grom", code, source, [1200]))
    batch = _bulk_batch(bulk_client, migrated_url, list(codes), [])
    assert set(discovered) == set(codes)
    assert {row["source"]: row["event_code"] for row in batch["drafts"]} == codes
    assert all(row["status"] == "completed" for row in batch["sources"])
    assert bulk_client.get("/api/events").json() == []


def test_catalog_failure_does_not_skip_explicitly_requested_start(bulk_client, migrated_url, monkeypatch):
    from app.modules.bulk_collection import collection
    from app.pipeline.errors import PilotRejected

    def unavailable(*_):
        raise PilotRejected("Каталог временно недоступен")

    monkeypatch.setattr(collection, "discover_public_catalog", unavailable)
    monkeypatch.setattr(collection, "fetch_event", lambda source, code: _protocol("grom", code, source, [1200]))
    batch = _bulk_batch(bulk_client, migrated_url, ["myfinish"], [("myfinish", "9523")])
    assert batch["sources"][0]["status"] == "failed"
    [draft] = batch["drafts"]
    assert draft["event_code"] == "9523" and draft["status"] == "ready"


def test_bulk_collection_recovers_from_unstorable_payload(migrated_url, monkeypatch):
    import psycopg

    import app.modules.runs.service as service
    from app.modules.bulk_collection import collection

    monkeypatch.setattr(service, "DATABASE_URL", migrated_url)
    event = _protocol("resultszone", "nul", "Private\0payload", [1200])
    monkeypatch.setattr(collection, "fetch_event", lambda source, event_code: event)
    with psycopg.connect(migrated_url) as db:
        source_id = db.execute(
            "INSERT INTO source(name,base_url,platform) VALUES ('resultszone','https://example.test','resultszone') RETURNING id"
        ).fetchone()[0]
        batch_id = db.execute("INSERT INTO bulk_batch DEFAULT VALUES RETURNING id").fetchone()[0]
        db.execute(
            "INSERT INTO bulk_source(batch_id,source_id,status,is_automatic) VALUES (%s,%s,'queued',false)",
            (batch_id, source_id),
        )
        draft_id = db.execute(
            "INSERT INTO bulk_draft(batch_id,source_id,event_code,status) VALUES (%s,%s,'nul','queued') RETURNING id",
            (batch_id, source_id),
        ).fetchone()[0]

    asyncio.run(collection.collect_draft(draft_id, final_attempt=True))

    with psycopg.connect(migrated_url) as db:
        draft = db.execute("SELECT status,error,payload FROM bulk_draft WHERE id=%s", (draft_id,)).fetchone()
        source = db.execute(
            "SELECT status,error FROM bulk_source WHERE batch_id=%s AND source_id=%s", (batch_id, source_id)
        ).fetchone()
    assert draft[0] == "failed" and draft[2] is None
    assert "Private" not in draft[1]
    assert source[0] == "failed" and "Private" not in source[1]



def test_bulk_approval_rebuilds_running_rating_once_per_package(bulk_client, migrated_url, monkeypatch):
    from datetime import date, timedelta

    import psycopg

    from app.modules.bulk_collection import collection

    start_date = date.today() - timedelta(days=1)
    titles = {"one": "Лесная дистанция", "two": "Городской стадион"}

    def external(source, event_code):
        event = _protocol(source, event_code, titles[event_code], [1200])
        event["competition"]["date_begin"] = start_date.isoformat()
        event["races"][0]["rows"][0].update({"club_raw": "Сбер", "birth_year": 1990})
        return event

    monkeypatch.setattr(collection, "fetch_event", external)
    with psycopg.connect(migrated_url) as db:
        db.execute(
            "INSERT INTO rating_norm(year,distance_class,gender,value,unit) VALUES (%s,'5000m','M',1200,'s')",
            (start_date.year,),
        )
    batch = _bulk_batch(bulk_client, migrated_url, ["resultszone"],
                        [("resultszone", "one"), ("resultszone", "two")])
    before = bulk_client.get("/api/rating").json()
    assert before["total"] == 0

    path = f"{BASE}/batches/{batch['id']}/approve"
    command = {"draft_ids": [draft for event in batch["events"] for draft in event["draft_ids"]],
               "resolutions": [], "preview_revision": batch["preview_revision"]}
    published = bulk_client.post(path, json=command)
    assert published.status_code == 200, published.text
    result = published.json()
    assert result["rating_version_id"] is not None
    assert result["published_races"] == 2
    current = bulk_client.get("/api/rating").json()
    assert current["version_id"] == result["rating_version_id"]
    [athlete] = current["rows"]
    assert athlete["starts_count"] == 2 and athlete["points"] == 2000

    replay = bulk_client.post(path, json=command)
    assert replay.status_code == 200 and replay.json() == result
    assert bulk_client.get("/api/rating").json() == current


def test_trail_preview_distinguishes_zero_and_missing_elevation(bulk_client, migrated_url, monkeypatch):
    from datetime import date

    from app.modules.bulk_collection import collection

    payload = _protocol("resultszone", "forest", "Лесной трейл", [3600])
    payload["competition"].update(sport="trail", date_begin=date.today().isoformat())
    [short] = payload["races"]
    short["race"].update(sport="trail", elevation_gain_m=0)
    [long] = _protocol("resultszone", "forest", "Лесной трейл", [3600])["races"]
    long["race"].update(sport="trail", external_id="10k", name_raw="10 км", distance_km=10)
    long["rows"][0].update(club_raw="Сбер", birth_year=1990)
    payload["races"].append(long)
    monkeypatch.setattr(collection, "fetch_event", lambda *_: payload)
    batch = _bulk_batch(bulk_client, migrated_url, ["resultszone"], [("resultszone", "forest")])
    [event] = batch["events"]
    protocols = {race["distance_m"]: race["protocols"][0] for race in event["races"]}
    assert protocols[5000]["elevation_gain_m"] == 0
    assert protocols[10000]["elevation_gain_m"] is None
    response = bulk_client.post(f"{BASE}/batches/{batch['id']}/approve", json={
        "draft_ids": event["draft_ids"], "preview_revision": batch["preview_revision"],
    })
    assert response.status_code == 200, response.text
    [published] = bulk_client.get("/api/events").json()
    race = next(r for r in published["races"] if r["distance_m"] == 10000)
    [result] = bulk_client.get(f"/api/races/{race['id']}/results").json()
    assert result["points"] is None
    race_path = f"/api/races/{race['id']}"
    page = bulk_client.get(race_path).json()
    assert page["race"]["sport"] == "trail"
    assert page["race"]["elevation_gain_m"] is None
    url = f"/api/admin/races/{race['id']}"
    for invalid in (-1, "NaN", "Infinity"):
        assert bulk_client.patch(url, json={"elevation_gain_m": invalid}).status_code == 422
    corrected = bulk_client.patch(url, json={"elevation_gain_m": 500, "sport": "trail"})
    assert corrected.status_code == 202, corrected.text
    job_url = f"{url}/corrections/{corrected.json()['job_id']}"
    assert bulk_client.get(job_url).json()["status"] == "todo"
    assert bulk_client.get(race_path).json()["race"]["elevation_gain_m"] is None

    from app import worker

    monkeypatch.setattr(worker, "DATABASE_URL", migrated_url)

    async def consume():
        jobs = App(connector=PsycopgConnector(conninfo=migrated_url))
        task = worker.correct_trail_task
        jobs.task(name=task.name, queue="rebuild")(task.func)
        async with jobs.open_async():
            await jobs.run_worker_async(queues=["rebuild"], wait=False)

    asyncio.run(consume())
    status = bulk_client.get(job_url).json()
    assert status["status"] == "succeeded", status
    assert status["race"]["elevation_gain_m"] == 500
    [athlete] = bulk_client.get("/api/rating?sport=trail").json()["rows"]
    assert athlete["points"] == 150
    assert bulk_client.get(race_path).json()["race"]["elevation_gain_m"] == 500

    # A corrected source must not silently overwrite the reviewed D+.
    long["race"].update(elevation_gain_m=200, distance_km=11, sport="run")
    refreshed = _bulk_batch(bulk_client, migrated_url, ["resultszone"], [("resultszone", "forest")])
    [changed] = refreshed["events"]
    [protocol] = next(r["protocols"] for r in changed["races"] if r["distance_m"] == 11000)
    assert protocol["sport"] == "trail" and protocol["sport_reviewed"]
    assert protocol["elevation_gain_m"] == 500
    response = bulk_client.post(f"{BASE}/batches/{refreshed['id']}/approve", json={
        "draft_ids": changed["draft_ids"], "preview_revision": refreshed["preview_revision"],
    })
    assert response.status_code == 200, response.text
    [athlete] = bulk_client.get("/api/rating?sport=trail").json()["rows"]
    assert athlete["points"] == 160
    # Another edit submitted after enqueue invalidates this correction.
    pending = bulk_client.patch(url, json={"elevation_gain_m": 800})
    assert pending.status_code == 202
    pending_url = f"{url}/corrections/{pending.json()['job_id']}"
    assert bulk_client.patch(url, json={"is_rl_series": False}).status_code == 200
    asyncio.run(consume())
    assert bulk_client.get(pending_url).json()["status"] == "failed"
    assert bulk_client.get(race_path).json()["race"]["elevation_gain_m"] == 500
    assert bulk_client.get("/api/rating?sport=trail").json()["rows"] == [athlete]
    assert bulk_client.post("/api/auth/login", json={"username": "user", "password": "user"}).status_code == 200
    assert bulk_client.get(pending_url).status_code == 403


@pytest.fixture
def sbr_pages(migrated_url, monkeypatch):
    from datetime import datetime
    from pathlib import Path

    import psycopg
    import requests

    from app.modules.bulk_collection import collection, publication_service

    class CollectionClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2025, 11, 30, tzinfo=tz)

    monkeypatch.setattr(collection, "datetime", CollectionClock)
    monkeypatch.setattr(publication_service, "DATABASE_URL", migrated_url)
    with psycopg.connect(migrated_url) as db:
        db.execute("""INSERT INTO athlete(display_name, name_key, gender, birth_year, employee_status)
                      VALUES ('Второв Иван Александрович','второв иван александрович','M',2000,'confirmed')""")

    base = "https://biathlonrus.com"
    card = "/sorevnovaniya/races/2722914/"
    pdf = "/upload/iblock/test/20251129_M_Sprint_RS.pdf"
    pages = {
        base + "/sorevnovaniya/rossiyskie/all/2025-2026/": f"""
            <a href="{card}">Спринт 10 км Мужчины</a>
            <div>29 Ноя 2025, 09:00 UTC+3 (Moscow)</div>""".encode(),
        base + card: f"""
            <h1>Спринт 10 км Мужчины, Мужчины (29 Ноя 2025, 09:00)</h1>
            <a href="{pdf}">Итоговый протокол</a>""".encode(),
        # Shortened anonymised sprint with ten finishers and a DNF.
        base + pdf: Path("tests/fixtures/sbr_ten.pdf").read_bytes(),
    }

    def get(self, url, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response._content = pages[url]
        response._content_consumed = True
        return response

    monkeypatch.setattr(requests.Session, "get", get)
    return pages, base, pdf


def test_sbr_single_archive_updates_season_only(pilot_client, migrated_url, monkeypatch, sbr_pages):
    from app.pipeline import pilot
    from app.worker import pilot_collect_task

    class ArchiveDate(pilot.date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 17)

    monkeypatch.setattr(pilot, "date", ArchiveDate)
    monkeypatch.setattr(pilot, "DATABASE_URL", migrated_url)
    client = pilot_client
    assert client.post("/api/auth/login", json={"username": "admin", "password": "admin"}).status_code == 200
    response = client.post("/api/v1/runs", json={"kind": "collect", "source": "sbr", "event_code": "2722914"})
    assert response.status_code == 202

    async def consume():
        worker = App(connector=PsycopgConnector(conninfo=migrated_url))
        worker.task(name=pilot_collect_task.name, queue="collect", pass_context=True)(pilot_collect_task.func)
        async with worker.open_async():
            await worker.run_worker_async(queues=["collect"], wait=False)

    asyncio.run(consume())
    status = client.get(f"/api/v1/runs/{response.json()['run_id']}").json()
    assert status["status"] == "succeeded", status
    assert status["rating_version_id"] is None
    [athlete] = client.get("/api/rating?sport=ski&period=ski_2025_26").json()["rows"]
    assert athlete["points"] == 90


def test_sbr_collection_scores_official_result_once(pilot_client, migrated_url, sbr_pages):
    pages, base, pdf = sbr_pages
    client = pilot_client
    batch = _bulk_batch(client, migrated_url, ["sbr"], [])
    assert {"code": "sbr", "label": "СБР", "automatic": True, "enabled": True} in client.get(
        f"{BASE}/sources"
    ).json()
    assert len(batch["events"]) == 1, batch["drafts"]
    [event] = batch["events"]
    assert event["participants"] == 11
    [protocol] = event["races"][0]["protocols"]
    assert protocol["status_counts"] == {"FIN": 10, "DNF": 1, "DNS": 0, "DSQ": 0}
    assert protocol["source_discipline"] == "ski-biathlon"
    sample = protocol["official_samples"][1]
    assert set(sample) == {"place", "official_time_s", "shooting"}
    assert sample["place"] == 2 and sample["official_time_s"] == 1639.5
    assert client.get("/api/events").json() == []
    path = f"{BASE}/batches/{batch['id']}/approve"
    command = {"draft_ids": event["draft_ids"], "preview_revision": batch["preview_revision"]}
    response = client.post(path, json=command)
    assert response.status_code == 200, response.text
    [published] = client.get("/api/events").json()
    [race] = published["races"]
    results_path = f"/api/races/{race['id']}/results"
    results = client.get(results_path).json()
    assert results[1]["place_gender"] == 2 and results[1]["official_time_s"] == 1639.5
    assert results[-1]["status"] == "DNF" and results[-1]["points"] is None
    assert len(results) == 11
    distribution = client.get(f"/api/races/{race['id']}/competition").json()
    assert distribution["total_finishers"] == 10 and distribution["min_time_s"] == 1618.4
    rating_path = "/api/rating?sport=ski&period=ski_2025_26"
    [athlete] = client.get(rating_path).json()["rows"]
    assert athlete["points"] == 90


    assert client.post(path, json=command).json() == response.json()
    repeat = _bulk_batch(client, migrated_url, ["sbr"], [])
    assert repeat["events"] == []
    [draft] = repeat["drafts"]
    assert draft["status"] == "unchanged"

    pages[base + pdf] = b"%PDF-1.4 truncated"
    damaged = _bulk_batch(client, migrated_url, ["sbr"], [])
    assert damaged["events"] == []
    [failed] = damaged["drafts"]
    assert failed["status"] == "failed"
    assert "PDF" in failed["error"]
    assert client.get("/api/events").json() == [published]
    assert client.get(results_path).json() == results
    assert client.get(rating_path).json()["rows"] == [athlete]
