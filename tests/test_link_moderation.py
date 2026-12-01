"""Модерация привязок: решения, алиасы, область капитана, групповые действия; БД не нужна."""

import pytest
from fastapi.testclient import TestClient

from app.api import admin_link_moderation
from app.api.auth import get_current_user
from app.core.postgres import get_session
from app.main import app
from app.modules.auth.schemas import UserOut
from app.modules.matching.moderation import Actor, ModerationError, apply_decision, to_proposal
from app.modules.matching.schemas import LinkDecision, LinkDecisionResult

CANDIDATES = [
    {"athlete_id": 11, "score": 0.82, "breakdown": {"surname": 1.0}},
    {"athlete_id": 12, "score": 0.78, "breakdown": {}},
]


def proposal(**fields):
    base = {
        "id": 5, "result_id": 50, "sport": "run", "status": "pending", "candidates": CANDIDATES,
        "full_name_raw": "Иванов Ваня", "gender": "M", "birth_year": 1985, "birth_date": None, "age": None,
        "event_year": 2026, "city": "Москва", "region": None, "club_raw": "Сбер", "created_at": "2026-12-01",
        "bib": "7", "place": 3, "time_s": 1500.0, "event_title": "Забег", "event_date": "2026-10-01",
        "race_name": "10 км", "source_url": "https://example.test",
    }
    return {**base, **fields}


class FakeRepo:
    def __init__(self, row, sber=True, linked=False, link_ok=True):
        self.row, self.sber, self.linked, self.link_ok = row, sber, linked, link_ok
        self.calls = []

    async def lock(self, proposal_id):
        return self.row

    async def athletes(self, ids):
        return {i: {"id": i} for i in ids if i in (11, 12, 99)}

    async def is_linked(self, result_id):
        return self.linked

    async def link(self, result_id, athlete_id, score, user_id):
        self.calls.append(("link", result_id, athlete_id, score))
        return self.link_ok

    async def alias(self, athlete_id, name_key, full_name, user_id):
        self.calls.append(("alias", athlete_id, name_key, full_name))

    async def create_athlete(self, row, status, year):
        self.calls.append(("create", status, year))
        return 500

    async def close(self, proposal_id, status, decision, user_id):
        self.calls.append(("close", status, decision))

    async def audit(self, user_id, action, entity_id, diff):
        self.calls.append(("audit", action))

    async def is_sber(self, club):
        return self.sber

    async def athlete_sports(self, athlete_id):
        return {99: {"ski", "run"}, 12: {"ski"}}.get(athlete_id, set())


ADMIN = Actor(1, "admin", ())


@pytest.mark.asyncio
async def test_confirm_links_best_candidate_and_adds_alias():
    repo = FakeRepo(proposal())
    result, athlete_id = await apply_decision(repo, ADMIN, 5, LinkDecision(action="confirm"))
    assert (result.status, athlete_id) == ("resolved", 11)
    assert ("link", 50, 11, 0.82) in repo.calls
    assert ("alias", 11, "ваня иванов", "Иванов Ваня") in repo.calls
    assert ("close", "resolved", "confirm") in repo.calls and ("audit", "link_confirm") in repo.calls


@pytest.mark.asyncio
async def test_confirm_rejects_athlete_outside_candidates():
    with pytest.raises(ModerationError) as error:
        await apply_decision(FakeRepo(proposal()), ADMIN, 5, LinkDecision(action="confirm", athlete_id=99))
    assert error.value.status_code == 422


@pytest.mark.asyncio
async def test_other_athlete_links_any_existing_athlete():
    repo = FakeRepo(proposal())
    _, athlete_id = await apply_decision(repo, ADMIN, 5, LinkDecision(action="other", athlete_id=99))
    assert athlete_id == 99 and ("link", 50, 99, None) in repo.calls
    with pytest.raises(ModerationError) as missing:
        await apply_decision(FakeRepo(proposal()), ADMIN, 5, LinkDecision(action="other", athlete_id=1000))
    assert missing.value.status_code == 404
    with pytest.raises(ModerationError) as empty:
        await apply_decision(FakeRepo(proposal()), ADMIN, 5, LinkDecision(action="other"))
    assert empty.value.status_code == 422


@pytest.mark.asyncio
async def test_new_athlete_status_depends_on_sber_club_and_override():
    sber = FakeRepo(proposal(birth_year=None, age=40))
    await apply_decision(sber, ADMIN, 5, LinkDecision(action="new"))
    assert ("create", "presumed", 1986) in sber.calls
    other = FakeRepo(proposal(), sber=False)
    await apply_decision(other, ADMIN, 5, LinkDecision(action="new"))
    assert ("create", "confirmed", 1985) in other.calls
    forced = FakeRepo(proposal(), sber=False)
    await apply_decision(forced, ADMIN, 5, LinkDecision(action="new", employee_status="not_employee"))
    assert ("create", "not_employee", 1985) in forced.calls
    assert not any(call[0] == "alias" for call in sber.calls)


@pytest.mark.asyncio
async def test_reject_keeps_row_unlinked():
    repo = FakeRepo(proposal())
    result, athlete_id = await apply_decision(repo, ADMIN, 5, LinkDecision(action="reject"))
    assert (result.status, athlete_id) == ("rejected", None)
    assert not any(call[0] == "link" for call in repo.calls)
    assert ("audit", "link_reject") in repo.calls


@pytest.mark.asyncio
async def test_processed_missing_and_already_linked_proposals_are_refused():
    for row, linked, code in ((None, False, 404), (proposal(status="rejected"), False, 409), (proposal(), True, 409)):
        with pytest.raises(ModerationError) as error:
            await apply_decision(FakeRepo(row, linked=linked), ADMIN, 5, LinkDecision(action="reject"))
        assert error.value.status_code == code


@pytest.mark.asyncio
async def test_captain_is_limited_to_own_sports():
    captain = Actor(2, "captain", ("ski", "Biathlon"))
    with pytest.raises(ModerationError) as error:
        await apply_decision(FakeRepo(proposal(sport="run")), captain, 5, LinkDecision(action="reject"))
    assert error.value.status_code == 403
    await apply_decision(FakeRepo(proposal(sport="biathlon")), captain, 5, LinkDecision(action="reject"))
    assert captain.may_see("SKI") and not captain.may_see("trail")


@pytest.mark.asyncio
async def test_captain_cannot_link_to_athlete_with_starts_outside_own_sports():
    captain = Actor(2, "captain", ("ski",))
    row = proposal(sport="ski")
    with pytest.raises(ModerationError) as error:
        await apply_decision(FakeRepo(row), captain, 5, LinkDecision(action="other", athlete_id=99))
    assert error.value.status_code == 403
    result, athlete_id = await apply_decision(FakeRepo(row), captain, 5, LinkDecision(action="other", athlete_id=12))
    assert (result.status, athlete_id) == ("resolved", 12)
    await apply_decision(FakeRepo(row), ADMIN, 5, LinkDecision(action="other", athlete_id=99))


def test_proposal_output_exposes_row_fields_and_candidate_breakdown():
    athletes = {11: {"display_name": "Иванов Иван", "birth_year": 1985, "gender": "M", "city": None,
                     "employee_status": "presumed"}}
    out = to_proposal(proposal(), athletes)
    assert out.row.source_url == "https://example.test" and out.row.full_name_raw == "Иванов Ваня"
    assert [c.athlete_id for c in out.candidates] == [11]
    assert out.candidates[0].breakdown == {"surname": 1.0}


def user(role, sports=()):
    return UserOut(id=3, username=role, role=role, status="active", display_name=role, athlete_id=None,
                   captain_sports=list(sports))


@pytest.fixture
def api(monkeypatch):
    enqueued, applied = [], []

    class Repo:
        def __init__(self, session):
            pass

        async def count(self, actor, status="pending", sport=None):
            return 4

    async def fake_list(repo, actor, status, sport, limit, offset):
        return []

    async def fake_apply(repo, actor, proposal_id, decision):
        applied.append((proposal_id, decision.action))
        if proposal_id == 404:
            raise ModerationError(409, "Предложение уже обработано")
        return LinkDecisionResult(id=proposal_id, status="resolved", athlete_id=proposal_id + 1000), proposal_id + 1000

    async def fake_enqueue(ids):
        enqueued.append(ids)

    class Session:
        async def commit(self):
            pass

        async def rollback(self):
            pass

    monkeypatch.setattr(admin_link_moderation, "LinkModerationRepository", Repo)
    monkeypatch.setattr(admin_link_moderation, "list_proposals", fake_list)
    monkeypatch.setattr(admin_link_moderation, "apply_decision", fake_apply)
    monkeypatch.setattr(admin_link_moderation, "enqueue_relink", fake_enqueue)
    app.dependency_overrides[get_session] = lambda: Session()
    with TestClient(app) as client:
        yield client, enqueued, applied
    app.dependency_overrides.pop(get_session, None)
    app.dependency_overrides.pop(get_current_user, None)


def as_user(role, sports=()):
    app.dependency_overrides[get_current_user] = lambda: user(role, sports)


def test_list_sets_page_headers_and_blocks_foreign_sport_for_captain(api):
    client, _, _ = api
    as_user("captain", ["ski"])
    ok = client.get("/api/admin/link-moderation?sport=ski")
    assert ok.status_code == 200 and ok.headers["X-Total-Count"] == "4"
    assert client.get("/api/admin/link-moderation?sport=run").status_code == 403
    assert client.get("/api/admin/link-moderation/pending-count").json() == {"pending": 4}


def test_regular_user_cannot_moderate(api):
    client, _, _ = api
    as_user("user")
    assert client.get("/api/admin/link-moderation").status_code == 403
    assert client.post("/api/admin/link-moderation/1/decision", json={"action": "reject"}).status_code == 403


def test_single_decision_enqueues_relink_for_linked_athlete(api):
    client, enqueued, _ = api
    as_user("admin")
    response = client.post("/api/admin/link-moderation/7/decision", json={"action": "confirm"})
    assert response.status_code == 200 and response.json()["athlete_id"] == 1007
    assert enqueued == [[1007]]
    assert client.post("/api/admin/link-moderation/404/decision", json={"action": "confirm"}).status_code == 409


def test_group_decision_skips_failures_and_dedupes(api):
    client, enqueued, applied = api
    as_user("admin")
    body = client.post("/api/admin/link-moderation/decisions", json={"ids": [1, 404, 1, 2], "action": "confirm"}).json()
    assert [item["id"] for item in body["applied"]] == [1, 2]
    assert body["skipped"] == [{"id": 404, "reason": "Предложение уже обработано"}]
    assert enqueued == [[1001, 1002]] and [item[0] for item in applied] == [1, 404, 2]
    assert client.post("/api/admin/link-moderation/decisions", json={"ids": [], "action": "confirm"}).status_code == 422


@pytest.mark.asyncio
async def test_already_linked_result_leaves_the_queue_and_asks_to_commit():
    repo = FakeRepo(proposal(), linked=True)
    with pytest.raises(ModerationError) as error:
        await apply_decision(repo, ADMIN, 5, LinkDecision(action="confirm"))
    assert error.value.status_code == 409 and error.value.commit is True
    assert ("close", "resolved", "already_linked") in repo.calls


@pytest.mark.asyncio
async def test_link_conflict_is_reported_as_409_without_commit():
    repo = FakeRepo(proposal(), link_ok=False)
    with pytest.raises(ModerationError) as error:
        await apply_decision(repo, ADMIN, 5, LinkDecision(action="confirm"))
    assert error.value.status_code == 409 and error.value.commit is False
    assert not any(call[0] == "close" for call in repo.calls)


def test_conflict_commit_flag_decides_between_commit_and_rollback(api, monkeypatch):
    client, _, _ = api
    events = []

    class Session:
        async def commit(self):
            events.append("commit")

        async def rollback(self):
            events.append("rollback")

    async def fake_apply(repo, actor, proposal_id, decision):
        raise ModerationError(409, "x", commit=proposal_id == 1)

    monkeypatch.setattr(admin_link_moderation, "apply_decision", fake_apply)
    app.dependency_overrides[get_session] = lambda: Session()
    as_user("admin")
    assert client.post("/api/admin/link-moderation/1/decision", json={"action": "reject"}).status_code == 409
    assert client.post("/api/admin/link-moderation/2/decision", json={"action": "reject"}).status_code == 409
    body = client.post("/api/admin/link-moderation/decisions", json={"ids": [1, 2], "action": "reject"}).json()
    assert [item["id"] for item in body["skipped"]] == [1, 2] and body["applied"] == []
    assert events == ["commit", "rollback", "commit", "rollback"]
