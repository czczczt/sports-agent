import asyncio
from types import SimpleNamespace

from app.modules.analytics import service as analytics


class _Conn:
    async def confirmed_result_ids(self, athlete_id):
        return {1, 2}

    async def finisher_counts(self, race_ids):
        return {race_id: 100 for race_id in race_ids}


def _result(race_id, chip_time_s, team_name=None):
    return SimpleNamespace(
        status="FIN",
        result_id=race_id,
        pace_formatted="05:00 /км",
        race_id=race_id,
        norm_distance="10k",
        chip_time_s=chip_time_s,
        gun_time_s=None,
        distance_m=10000,
        distance_name="10 км",
        event_title="Старт",
        event_date="2026-05-01",
        place_abs=5,
        team_name=team_name,
    )


def test_relay_rows_do_not_leak_into_personal_metrics(monkeypatch):
    athlete = SimpleNamespace(
        display_name="Иван", birth_year=1990, gender="M", city=None, club=None
    )

    async def fake_athlete(conn, athlete_id):
        return athlete

    async def fake_results(conn, athlete_id):
        return [_result(1, 3000), _result(2, 1200, team_name="Команда")]

    monkeypatch.setattr(analytics, "get_athlete_by_id", fake_athlete)
    monkeypatch.setattr(analytics, "get_athlete_results", fake_results)

    metrics = asyncio.run(analytics.compute_athlete_metrics(_Conn(), 1))

    assert metrics["total_starts"] == 1
    assert metrics["finishes_count"] == 1
    assert [pb["time_s"] for pb in metrics["personal_bests"]] == [3000]
    assert [race["race_id"] for race in metrics["recent_races"]] == [1]


def test_unconfirmed_links_do_not_leak_into_personal_bests(monkeypatch):
    athlete = SimpleNamespace(display_name="Иван", birth_year=1990, gender="M", city=None, club=None)

    async def fake_athlete(conn, athlete_id):
        return athlete

    async def fake_results(conn, athlete_id):
        return [_result(1, 3000), _result(2, 1200)]

    class Conn(_Conn):
        async def confirmed_result_ids(self, athlete_id):
            return {1}

    monkeypatch.setattr(analytics, "get_athlete_by_id", fake_athlete)
    monkeypatch.setattr(analytics, "get_athlete_results", fake_results)

    metrics = asyncio.run(analytics.compute_athlete_metrics(Conn(), 1))

    assert [pb["time_s"] for pb in metrics["personal_bests"]] == [3000]
