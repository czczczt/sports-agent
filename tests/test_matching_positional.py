"""Позиционное сопоставление имён, честный клуб, дети; регрессии с реальных пар."""

import pytest

from app.core.names import split_fio
from app.modules.matching.matcher import Candidate, is_child_row, row_info, score_candidate
from app.modules.matching.service import _decide_row


def pair(row_name, cand_name, year=1990, **cand):
    row = row_info({"full_name_raw": row_name, "birth_year": year}, 2026, False)
    return score_candidate(row, Candidate(1, cand_name, birth_year=year, **cand))


def test_same_first_name_different_surname_is_not_candidate():
    assert pair("Пальчиков Владимир", "Сафронов Владимир") is None
    assert pair("Тарасов Михаил", "Петров Михаил") is None
    assert pair("Кареликов Евгений", "Савкин Евгений") is None


def test_similar_surname_different_first_name_is_not_candidate():
    assert pair("Жукова Анна", "Жукова Юлианна") is None


def test_whole_reversed_order_is_candidate_when_one_side_swapped():
    assert pair("Иванов Иван", "Иван Иванов").score == 1.0
    assert pair("Иван Иванов", "Иванов Иван", last_name="Иванов", first_name="Иван").score == 1.0


def test_both_sides_swapped_simultaneously_does_not_match():
    assert pair("Владимир Пальчиков", "Владимир Сафронов") is None


@pytest.mark.parametrize("short,full", [
    ("Саша", "Александр"), ("Леша", "Алексей"), ("Женя", "Евгений"), ("Миша", "Михаил"),
    ("Вова", "Владимир"), ("Дима", "Дмитрий"), ("Таня", "Татьяна"), ("Катя", "Екатерина"), ("Ваня", "Иван"),
])
def test_diminutives_are_candidates(short, full):
    assert pair(f"Иванов {short}", f"Иванов {full}") is not None


def test_translit_candidate():
    assert pair("Ivanov Ivan", "Иванов Иван").score == 1.0


def test_initial_needs_exact_surname_and_year():
    assert pair("Иванов И.", "Иванов Иван") is not None
    other_year = row_info({"full_name_raw": "Иванов И.", "birth_year": 1991}, 2026, False)
    assert score_candidate(other_year, Candidate(1, "Иванов Иван", birth_year=1990)) is None
    assert pair("Иванова И.", "Иванов Иван") is None
    no_year = row_info({"full_name_raw": "Иванов И."}, 2026, False)
    assert score_candidate(no_year, Candidate(1, "Иванов Иван", birth_year=1990)) is None


def test_club_counts_only_when_both_sides_have_it():
    row = row_info({"full_name_raw": "Иванов Иван", "birth_year": 1990, "club_raw": "Сбер"}, 2026, True)
    without = score_candidate(row, Candidate(1, "Иванов Иван", birth_year=1990))
    assert "club" not in without.breakdown and without.fields_used == 3
    with_club = score_candidate(row, Candidate(1, "Иванов Иван", birth_year=1990, club="Сбер"))
    assert with_club.breakdown["club"] == 1.0 and with_club.fields_used == 4
    assert with_club.as_json()["fields_used"] == 4
    other = score_candidate(row, Candidate(1, "Иванов Иван", birth_year=1990, club="Спартак"))
    assert other.breakdown["club"] == 0.0


def test_split_fio():
    assert split_fio("Иванов Иван Петрович") == ("Иванов", "Иван", "Петрович")
    assert split_fio("Иванов") == ("Иванов", None, None)
    assert split_fio(None) == (None, None, None)


@pytest.mark.parametrize("row,child", [
    ({"age": 10}, True),
    ({"age": 13}, False),
    ({"birth_year": 2016}, True),
    ({"birth_year": 1990}, False),
    ({"age_group": "Дети 7-8 лет"}, True),
    ({"race_name": "Детский забег"}, True),
    ({"race_name": "Kids run 500 м"}, True),
    ({"age_group": "М 9-10 лет"}, True),
    ({"age_group": "М 18-39 лет"}, False),
    ({"race_name": "Победители 10 км"}, False),
    ({}, False),
])
def test_is_child_row(row, child):
    assert is_child_row(row, 2026) is child


@pytest.fixture
def decide_env(monkeypatch):
    from app.modules.matching import repository, service

    monkeypatch.setattr(service, "is_sber_club", lambda con, *names: any("сбер" in (n or "").lower() for n in names))
    monkeypatch.setattr(repository, "find_candidates", lambda con, info: [Candidate(1, "Иванов Иван", birth_year=2016)])
    return service


KID = {"full_name_raw": "Иванов Иван", "gender": "M", "age": 10, "club_raw": None}


def test_child_without_club_gets_no_proposal(decide_env):
    assert _decide_row(None, KID, 2026, (0.9, 0.75)).action == "none"


def test_child_with_sber_club_is_still_proposed(decide_env):
    decision = _decide_row(None, {**KID, "club_raw": "Сбер"}, 2026, (0.9, 0.75))
    assert decision.action in {"auto", "pending"}
