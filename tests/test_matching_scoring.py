"""Оценка соответствия строки и спортсмена: веса, перенормировка, жёсткие отказы, пороги, ±1 год."""

from datetime import date

import pytest

from app.modules.matching.matcher import (
    Candidate,
    decide,
    fold,
    name_similarity,
    rank_candidates,
    row_info,
    score_candidate,
    search_keys,
    to_cyrillic,
)

EVENT_YEAR = 2026


def row(name="Иванов Иван", sber=False, **fields):
    return row_info({"full_name_raw": name, **fields}, EVENT_YEAR, sber)


def athlete(athlete_id=1, name="Иванов Иван", **fields):
    return Candidate(athlete_id, name, **fields)


def test_transliteration_makes_latin_and_cyrillic_equal():
    assert to_cyrillic("Aleksandr") == "александр"
    assert fold("Yuriy") == fold("Юрий")
    assert name_similarity("Sergey", "Сергей") == 1.0
    assert name_similarity("Shchukin", "Щукин") == 1.0
    assert name_similarity(None, "Иван") is None


def test_search_keys_cover_script_and_word_order():
    assert search_keys("Ivanov Ivan") == ["ivan ivanov", "иван иванов"]
    assert search_keys("Иван Иванов") == ["иван иванов"]


def test_swapped_first_and_last_name_scores_full():
    score = score_candidate(row("Иван Иванов", birth_year=1985), athlete(birth_year=1985))
    assert score.score == 1.0


def test_latin_row_matches_cyrillic_athlete():
    assert score_candidate(row("Ivanov Ivan", birth_year=1985), athlete(birth_year=1985)).score == 1.0


def test_weights_are_renormalized_over_present_fields():
    score = score_candidate(row(birth_year=1985), athlete(birth_year=1985))
    assert score.breakdown == {"surname": 1.0, "first_name": 1.0, "birth": 1.0}
    assert score.score == 1.0
    typo = score_candidate(row("Иванов Ивам", birth_year=1985), athlete(birth_year=1985))
    expected = (0.40 + 0.25 * typo.breakdown["first_name"] + 0.20) / 0.85
    assert typo.score == pytest.approx(expected)


def test_patronymic_city_and_club_participate_only_when_present_on_both_sides():
    full = score_candidate(
        row("Иванов Иван Петрович", sber=True, city="Москва", birth_year=1985, club_raw="Сбер"),
        athlete(name="Иванов Иван Петрович", city="москва", birth_year=1985, club="Сбер"),
    )
    assert set(full.breakdown) == {"surname", "first_name", "patronymic", "birth", "city", "club"}
    wrong_city = score_candidate(row(city="Казань", birth_year=1985), athlete(city="Москва", birth_year=1985))
    assert wrong_city.breakdown["city"] == 0.0
    assert wrong_city.score == pytest.approx((0.4 + 0.25 + 0.2) / 0.9)
    no_city = score_candidate(row(city="Казань", birth_year=1985), athlete(birth_year=1985))
    assert "city" not in no_city.breakdown


def test_different_known_gender_is_hard_reject():
    assert score_candidate(row(gender="F", birth_year=1985), athlete(gender="M", birth_year=1985)) is None
    assert score_candidate(row(gender="F", birth_year=1985), athlete(gender=None, birth_year=1985)) is not None


def test_birth_year_difference_over_one_is_hard_reject():
    assert score_candidate(row(birth_year=1990), athlete(birth_year=1985)) is None
    assert score_candidate(row(birth_year=1986), athlete(birth_year=1985)).breakdown["birth"] == 0.5


def test_birth_component_values():
    exact = score_candidate(row(birth_date="1985-03-04"), athlete(birth_date=date(1985, 3, 4)))
    assert exact.breakdown["birth"] == 1.0
    other_day = score_candidate(row(birth_date="1985-03-05"), athlete(birth_date=date(1985, 3, 4)))
    assert other_day.breakdown["birth"] == 0.5
    year_vs_date = score_candidate(row(birth_year=1985), athlete(birth_date=date(1985, 3, 4)))
    assert year_vs_date.breakdown["birth"] == 1.0
    in_interval = score_candidate(row(age=41), athlete(birth_year=1985))
    assert in_interval.breakdown["birth"] == 0.8
    assert score_candidate(row(age=41), athlete(birth_year=1982)) is None


def test_age_derived_year_outside_the_interval_is_hard_reject():
    assert score_candidate(row(age=41), athlete(birth_year=1983)) is None
    assert score_candidate(row(age=41), athlete(birth_year=1986)) is None


def test_sql_year_window_is_exact_for_age_and_widened_for_explicit_year():
    assert row(age=41).year_window == (1984, 1985)
    assert row(birth_year=1985).year_window == (1984, 1986)
    assert row(birth_date="1985-03-04").year_window == (1984, 1986)
    assert row().year_window is None


def test_age_interval_lower_end_is_tolerant_and_needs_unique_candidate():
    only = athlete(1, birth_year=1984)
    scores = rank_candidates(row(age=41), [only])
    assert scores[0].tolerant
    assert decide(row(age=41), scores).action == "auto"
    twin = athlete(2, birth_year=1985)
    both = rank_candidates(row(age=41), [only, twin])
    decision = decide(row(age=41), both)
    assert decision.action == "pending" and len(decision.candidates) == 2


def test_exact_age_year_is_not_tolerant():
    scores = rank_candidates(row(age=41), [athlete(birth_year=1985)])
    assert not scores[0].tolerant
    assert decide(row(age=41), scores).action == "auto"


def test_explicit_year_off_by_one_is_never_auto():
    info = row("Иванов Иван Петрович", sber=True, city="Москва", birth_year=1986, club_raw="Сбер")
    candidate = athlete(name="Иванов Иван Петрович", city="Москва", birth_year=1985, club="Сбер")
    score = score_candidate(info, candidate)
    assert score.score >= 0.9 and score.year_off
    assert decide(info, [score]).action == "pending"


def test_thresholds_split_auto_pending_and_ignore():
    info = row(birth_year=1985)
    scores = rank_candidates(info, [athlete(birth_year=1985)])
    assert decide(info, scores, auto=0.9, review=0.75).action == "auto"
    assert decide(info, scores, auto=1.1, review=0.75).action == "pending"
    assert decide(info, scores, auto=1.1, review=1.05).action == "none"
    weak = rank_candidates(row("Иванов Пётр", birth_year=1985), [athlete(birth_year=1985)])
    assert decide(info, weak).action == "none"


def test_full_namesakes_without_birth_data_never_auto():
    info = row()
    scores = rank_candidates(info, [athlete(1, birth_year=1985), athlete(2, birth_year=1990)])
    decision = decide(info, scores)
    assert decision.action == "pending"
    assert [item.athlete_id for item in decision.candidates] == [1, 2]


def test_row_without_any_birth_data_is_never_auto_even_for_single_perfect_candidate():
    scores = rank_candidates(row(), [athlete(birth_year=1985)])
    assert scores[0].score == 0.85
    decision = decide(row(), scores)
    assert decision.action == "pending" and decision.best.athlete_id == 1


def test_two_confident_candidates_go_to_moderation():
    info = row(birth_year=1985)
    scores = rank_candidates(info, [athlete(1, birth_year=1985), athlete(2, birth_year=1985)])
    assert decide(info, scores).action == "pending"


def test_exact_year_beats_off_by_one_namesake():
    info = row(birth_year=1985)
    scores = rank_candidates(info, [athlete(1, birth_year=1986), athlete(2, birth_year=1985)])
    assert scores[0].athlete_id == 2
    assert decide(info, scores).action == "auto"


def test_alias_name_is_used_for_scoring():
    alias_owner = Candidate(1, "Иванов Иван", birth_year=1985, aliases=("Иванов Ваня",))
    assert score_candidate(row("Иванов Ваня", birth_year=1985), alias_owner).score == 1.0


def test_rank_candidates_keeps_top_five_descending():
    people = [athlete(i, name=f"Иванов Иван{'а' * i}" if i < 3 else "Иванов Иван", birth_year=1985 if i < 5 else 1986) for i in range(8)]
    scores = rank_candidates(row(birth_year=1985), people)
    assert len(scores) == 5
    assert [item.score for item in scores] == sorted((item.score for item in scores), reverse=True)


def test_row_info_derives_year_interval_only_without_explicit_birth_data():
    assert row_info({"full_name_raw": "А Б", "age": 30}, 2026, False).derived_years == (1995, 1996)
    assert row_info({"full_name_raw": "А Б", "age": 30, "birth_year": 1990}, 2026, False).derived_years is None
    assert row_info({"full_name_raw": "А Б", "gender": "X"}, 2026, False).gender is None


def test_candidate_without_birth_data_never_gets_auto_even_when_row_has_birth_data():
    info = row(birth_year=1985)
    scores = rank_candidates(info, [athlete(birth_year=None)])
    assert scores[0].score == 0.85 and "birth" not in scores[0].breakdown
    assert decide(info, scores).action == "pending"


def test_different_surnames_with_same_first_name_are_rejected():
    assert name_similarity("крюков", "мижаков") < 0.8
    assert score_candidate(row("Крюков Максим"), athlete(name="Мижаков Максим")) is None


def test_surname_typo_above_minimum_still_matches():
    assert name_similarity("сенкин", "сенькин") >= 0.8
    result = score_candidate(row("Сенкин Антон"), athlete(name="Сенькин Антон"))
    assert result is not None
    assert result.breakdown["surname"] >= 0.8


def test_candidate_without_surname_is_not_rejected_by_surname_minimum():
    result = score_candidate(row("Иванов"), athlete(name="Иванов Иван"))
    assert result is not None


def test_genuine_word_swap_still_matches_fully():
    result = score_candidate(row("Максим Мижаков"), athlete(name="Мижаков Максим"))
    assert result is not None
    assert result.breakdown["surname"] == 1.0
    assert result.breakdown["first_name"] == 1.0
    assert result.score == 0.85


def test_similar_but_different_surnames_are_rejected_at_09():
    assert score_candidate(row("Смирнов Андрей"), athlete(name="Миронов Андрей")) is None
    assert score_candidate(row("Фёдоров Александр"), athlete(name="Федосов Александр")) is None
    assert score_candidate(row("Баранова Екатерина"), athlete(name="Барашкова Екатерина")) is None
    assert score_candidate(row("Иванов Иван"), athlete(name="Иванова Иван")) is not None
    assert score_candidate(row("Петрожицкий Дмитрий"), athlete(name="Первицкий Дмитрий")) is None


def test_name_only_score_is_capped_but_confirmed_score_is_not():
    capped = score_candidate(row("Вдовин Андрей"), athlete(name="Вдовин Андрей"))
    assert capped is not None and capped.score == 0.85 and capped.fields_used == 2
    confirmed = score_candidate(row("Вдовин Андрей", birth_year=1985), athlete(name="Вдовин Андрей", birth_year=1985))
    assert confirmed is not None and confirmed.score == 1.0
