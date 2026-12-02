"""Привязка строк и повторная привязка на фейковом репозитории; БД не нужна."""

from datetime import UTC, datetime

import pytest

from app.modules.matching import repository, service
from app.modules.matching.matcher import Candidate


class FakeRepo:
    def __init__(self, candidates=(), unlinked=(), members=()):
        self.candidates = list(candidates)
        self.unlinked = list(unlinked)
        self.members = list(members)
        self.links, self.proposals, self.dropped, self.created, self.member_links = [], [], [], [], []
        self.linked_already = set()
        self.patterns_for = None
        self.since_seen = None
        self.rejected = {}

    def load_thresholds(self, con):
        return 0.9, 0.75

    def find_candidates(self, con, info):
        return self.candidates

    def has_active_link(self, con, result_id):
        return result_id in self.linked_already

    def link_result(self, con, result_id, athlete_id, score, **kw):
        self.links.append((result_id, athlete_id, score))
        return True

    def save_proposal(self, con, result_id, scores):
        self.proposals.append((result_id, [item.athlete_id for item in scores]))
        return True

    def rejected_candidates(self, con, result_ids=None):
        return self.rejected

    def drop_pending_proposal(self, con, result_id):
        self.dropped.append(result_id)

    def create_presumed_athlete(self, con, display_name, name_key, row, year):
        self.created.append((display_name, name_key, year))
        return 900 + len(self.created)

    def athlete_name_patterns(self, con, ids):
        self.patterns_for = ids
        return ["%иван%"] if ids else []

    def unlinked_results(self, con, patterns, since=None):
        self.since_seen = since
        return self.unlinked

    def unlinked_members(self, con, patterns, since=None):
        return self.members

    def link_member(self, con, member_id, athlete_id):
        self.member_links.append((member_id, athlete_id))

    def sports_of_results(self, con, ids):
        return {"run", "biathlon"} if ids else set()


@pytest.fixture
def fake(monkeypatch):
    def install(**kwargs):
        fake_repo = FakeRepo(**kwargs)
        for name in dir(FakeRepo):
            if not name.startswith("_") and callable(getattr(fake_repo, name)):
                monkeypatch.setattr(repository, name, getattr(fake_repo, name))
        monkeypatch.setattr(service, "is_sber_club", lambda con, *names: any("сбер" in (n or "").lower() for n in names))
        return fake_repo

    return install


ROW = {"full_name_raw": "Иванов Иван", "gender": "M", "birth_year": 1985, "club_raw": None}
IVANOV = Candidate(1, "Иванов Иван", gender="M", birth_year=1985)


def test_confident_candidate_is_linked_auto(fake):
    state = fake(candidates=[IVANOV])
    assert service.link_individual_result(None, 10, ROW, 2026) == 1
    assert state.links == [(10, 1, 1.0)] and not state.proposals


def test_existing_link_is_never_overwritten(fake):
    state = fake(candidates=[IVANOV])
    state.linked_already.add(10)
    assert service.link_individual_result(None, 10, ROW, 2026) is None
    assert not state.links and not state.proposals


def test_uncertain_candidate_goes_to_moderation_without_link(fake):
    state = fake(candidates=[Candidate(1, "Иванов Иван", gender="M", birth_year=1986)])
    assert service.link_individual_result(None, 10, ROW, 2026) is None
    assert state.proposals == [(10, [1])] and not state.links and not state.created


def test_no_candidates_and_not_sber_stays_unlinked(fake):
    state = fake()
    assert service.link_individual_result(None, 10, ROW, 2026) is None
    assert state.dropped == [10] and not state.created


def test_no_candidates_with_sber_club_creates_presumed_and_links(fake):
    state = fake()
    created = []
    row = {**ROW, "club_raw": "СберРядом", "birth_year": None, "age": 41}
    assert service.link_individual_result(None, 10, row, 2026, created=created) == 901
    assert state.created == [("Иванов Иван", "иван иванов", 1985)]
    assert created == [901] and state.links == [(10, 901, None)]


def test_presumed_is_not_created_without_gender(fake):
    state = fake()
    row = {**ROW, "club_raw": "Сбер", "gender": None}
    assert service.link_individual_result(None, 10, row, 2026) is None
    assert not state.created


def test_pending_sber_row_does_not_duplicate_athlete(fake):
    state = fake(candidates=[Candidate(1, "Иванов Иван", gender="M", birth_year=1986)])
    row = {**ROW, "club_raw": "Сбер"}
    assert service.link_individual_result(None, 10, row, 2026) is None
    assert not state.created and state.proposals


def test_member_auto_link_and_creation(fake):
    fake(candidates=[IVANOV])
    assert service.find_member_athlete(None, ROW, 2026) == 1
    other = fake()
    assert service.find_member_athlete(None, {**ROW, "club_raw": "Сбер"}, 2026) == 901
    assert other.created


def test_member_with_uncertain_candidate_is_left_unlinked(fake):
    fake(candidates=[Candidate(1, "Иванов Иван", gender="M", birth_year=1986)])
    assert service.find_member_athlete(None, {**ROW, "club_raw": "Сбер"}, 2026) is None


def record(result_id, name="Иванов Иван", year=1985):
    return (result_id, name, "M", None, year, None, None, None, None, 2026, None, None)


def test_relink_links_proposes_and_reports_sports(fake):
    state = fake(candidates=[IVANOV], unlinked=[record(1), record(2, year=1986), record(3, "Петров Пётр", 1980)])
    stats = service.relink_unlinked(None, [5])
    assert state.patterns_for == [5]
    assert (stats.checked, stats.linked) == (3, 1)
    assert state.links[0][:2] == (1, 1)
    assert stats.sports == {"run", "biathlon"}
    assert 3 in state.dropped


def test_relink_counts_new_proposals_and_relay_members(fake):
    state = fake(
        candidates=[Candidate(1, "Иванов Иван", gender="M", birth_year=1986)],
        unlinked=[record(1)],
        members=[(70, "Иванов Иван", "M", 1985, None, 2026)],
    )
    stats = service.relink_unlinked(None, [5])
    assert stats.pending == 1 and stats.linked == 0
    assert stats.relay_linked == 0 and not state.member_links

    state = fake(candidates=[IVANOV], members=[(70, "Иванов Иван", "M", 1985, None, 2026)])
    stats = service.relink_unlinked(None, [5])
    assert stats.relay_linked == 1 and state.member_links == [(70, 1)]


def test_relink_never_creates_athletes(fake):
    state = fake(unlinked=[(1, "Иванов Иван", "M", None, 1985, None, None, None, "Сбер", 2026, None, None)])
    service.relink_unlinked(None, [5])
    assert not state.created


def test_relink_without_name_patterns_does_nothing(fake):
    state = fake(unlinked=[record(1)])
    stats = service.relink_unlinked(None, [])
    assert stats.checked == 0 and not state.links


def test_rating_groups_merge_biathlon_into_ski():
    assert service.rating_groups({"run", "biathlon", "ski", "mystery"}) == {"run", "ski"}


def test_nightly_relink_scans_recent_rows_and_new_athletes(fake):
    class Con:
        def execute(self, sql, params=None):
            class Cursor:
                def fetchall(self_inner):
                    return [(5,)]

            return Cursor()

    state = fake(candidates=[IVANOV], unlinked=[record(1)])
    now = datetime(2026, 12, 1, tzinfo=UTC)
    stats = service.nightly_relink(Con(), now)
    assert state.since_seen == now - service.NIGHTLY_LOOKBACK
    assert stats.linked == 2 and stats.sports == {"run", "biathlon"}


def test_individual_row_without_birth_data_goes_to_moderation_not_link(fake):
    state = fake(candidates=[IVANOV])
    row = {"full_name_raw": "Иванов Иван", "gender": "M", "club_raw": None}
    assert service.link_individual_result(None, 10, row, 2026) is None
    assert state.proposals == [(10, [1])] and not state.links


def test_relay_member_without_birth_year_is_skipped_and_counted(fake):
    state = fake(
        candidates=[IVANOV],
        members=[(70, "Иванов Иван", "M", None, None, 2026), (71, "Иванов Иван", "M", 1985, None, 2026)],
    )
    stats = service.relink_unlinked(None, [5])
    assert state.member_links == [(71, 1)]
    assert (stats.relay_linked, stats.relay_skipped_no_birth) == (1, 1)
    assert stats.as_dict()["relay_skipped_no_birth"] == 1


def test_candidate_rejected_by_moderator_is_never_auto_linked_again(fake):
    state = fake(candidates=[IVANOV])
    state.rejected = {10: {1}}
    assert service.link_individual_result(None, 10, ROW, 2026) is None
    assert not state.links and not state.proposals


def test_rejected_result_with_sber_club_does_not_spawn_new_presumed(fake):
    state = fake(candidates=[IVANOV])
    state.rejected = {10: {1}}
    assert service.link_individual_result(None, 10, {**ROW, "club_raw": "Сбер"}, 2026) is None
    assert not state.created


def test_rejected_athlete_is_skipped_by_relink_but_new_candidate_is_proposed(fake):
    newcomer = Candidate(2, "Иванов Иван", gender="M", birth_year=1985)
    state = fake(candidates=[IVANOV, newcomer], unlinked=[record(10), record(11)])
    state.rejected = {10: {1}}
    stats = service.relink_unlinked(None, [5])
    assert state.links == [(10, 2, 1.0)]
    assert state.proposals == [(11, [1, 2])]
    assert stats.checked == 2
