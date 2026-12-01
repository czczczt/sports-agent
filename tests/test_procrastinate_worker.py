import pytest

from app.worker import collect_source_task, enqueue_recipe_repair, procrastinate_app


def test_procrastinate_app_task_registration():
    tasks = procrastinate_app.tasks
    assert "app.worker.rebuild_rating_task" in tasks
    assert "app.worker.collect_source_task" in tasks
    assert "app.worker.daily_cleanup_raw_task" in tasks
    assert "app.worker.recipe_repair_task" in tasks

    # Check queue assignments per SPEC v1.3 §4.1, §4.2
    assert tasks["app.worker.rebuild_rating_task"].queue == "rebuild"
    assert tasks["app.worker.collect_source_task"].queue == "collect"
    assert tasks["app.worker.daily_cleanup_raw_task"].queue == "maintenance"
    assert tasks["app.worker.recipe_repair_task"].queue == "agent"


@pytest.mark.asyncio
async def test_collect_source_task_delegates_to_recipe_collector(monkeypatch):
    async def collect(source_id, enqueue):
        assert source_id == 42
        assert enqueue is enqueue_recipe_repair
        return {"source_id": source_id, "status": "no_recipe", "protocols": 0}

    monkeypatch.setattr("app.worker.collect_source", collect)
    res = await collect_source_task(source_id=42)
    assert res == {"source_id": 42, "status": "no_recipe", "protocols": 0}


def test_nightly_rating_task_is_periodic_and_publishes(monkeypatch):
    from app.modules.matching.service import RelinkStats
    from app.worker import nightly_rating_task

    assert procrastinate_app.tasks["app.worker.nightly_rating_task"].queue == "rebuild"
    periodic = [p for p in procrastinate_app.periodic_registry.periodic_tasks.values()
                if p.task.name == "app.worker.nightly_rating_task"]
    assert [p.cron for p in periodic] == ["30 2 * * *"]

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def commit(self):
            calls.append("commit")

    calls = []
    monkeypatch.setattr("psycopg.connect", lambda *a, **k: Conn())
    monkeypatch.setattr(
        "app.modules.matching.service.nightly_relink",
        lambda conn: calls.append("relink") or RelinkStats(),
    )
    monkeypatch.setattr(
        "app.pipeline.rating_publication.publish_nightly",
        lambda conn: {"published": {"run": 1}, "skipped": {"ski": "no rated athletes"}},
    )
    import asyncio

    assert asyncio.run(nightly_rating_task(timestamp=0)) == {
        "published": {"run": 1}, "skipped": {"ski": "no rated athletes"},
    }
    assert calls == ["relink", "commit"]


def test_nightly_relink_failure_does_not_block_publication(monkeypatch):
    import asyncio

    import psycopg

    from app.worker import nightly_rating_task

    calls = []

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def rollback(self):
            calls.append("rollback")

    def broken(conn):
        raise psycopg.OperationalError("boom")

    monkeypatch.setattr("psycopg.connect", lambda *a, **k: Conn())
    monkeypatch.setattr("app.modules.matching.service.nightly_relink", broken)
    monkeypatch.setattr(
        "app.pipeline.rating_publication.publish_nightly",
        lambda conn: calls.append("publish") or {"published": {}, "skipped": {}},
    )
    assert asyncio.run(nightly_rating_task(timestamp=0)) == {"published": {}, "skipped": {}}
    assert calls == ["rollback", "publish"]
