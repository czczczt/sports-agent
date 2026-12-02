import pytest

from parser_running.distance_classification import classify_triathlon


@pytest.mark.parametrize("name,km,expected", [
    ("IRONSTAR 113 СИРИУС 2026", 0, "half"),
    ("IRONSTAR 113 ЭСТАФЕТА СИРИУС 2026", 113, "half"),
    ("IRONSTAR 1/8 СИРИУС 2026 (ЖЕНЩИНЫ)", 25.5, "sprint"),
    ("IRONSTAR 1/4 Казань", None, "olympic"),
    ("IRONSTAR 226 Казань", None, "full"),
    ("IRONMAN 70.3 Sochi", None, "half"),
    ("Ironman Russia", None, "full"),
    ("Полное железо", None, "full"),
    ("Железная дистанция", None, "full"),
    ("Половинка железа", None, "half"),
    ("Половинная дистанция", None, "half"),
    ("Олимпийка", None, "olympic"),
    ("Олимпийская дистанция", None, "olympic"),
    ("Суперспринт Сириус", None, "supersprint"),
    ("Super Sprint", None, "supersprint"),
    ("Спринт", None, "sprint"),
    ("Indoor triathlon", None, "indoor"),
    ("Бассейн-триатлон", None, "indoor"),
    ("Триатлон в бассейне", None, "indoor"),
    ("Сириус", 113, "half"),
    ("Сириус", 225.995, "full"),
    ("Сириус", 51.5, "olympic"),
    ("Сириус", 25.75, "sprint"),
    ("Сириус", 12.5, "supersprint"),
    ("Сириус", 70, None),
    ("Сириус", None, None),
    ("Сириус", float("nan"), None),
    ("Спринт бассейн", None, "sprint"),
    ("Олимпийский парк", 25.75, "sprint"),
    ("Олимпийский парк", None, None),
    ("Вторая половина сезона", 113, "half"),
    ("Вторая половина сезона", None, None),
    ("IRONMAN 70.3 Sochi", 113, "half"),
    ("Olympic Park Sprint", None, "sprint"),
    ("Спринт", 113, None),
    ("Суперспринт", 12.5, "supersprint"),
    ("IRONSTAR СИРИУС 2026", 0, None),
])
def test_classify_triathlon(name, km, expected):
    assert classify_triathlon(name, km) == expected


def test_name_and_kilometres_in_different_classes_stay_unclassified():
    assert classify_triathlon("IRONSTAR 113", 51.5) is None


def test_several_name_classes_fall_back_to_kilometres():
    assert classify_triathlon("Спринт и олимпийка", 25.75) == "sprint"


@pytest.mark.parametrize("name,expected", [
    ("Полужелезная дистанция", "half"),
    ("Полу-железная дистанция", "half"),
    ("Железная дистанция", "full"),
    ("Полная железная дистанция", "full"),
    ("Олимпийская дистанция", "olympic"),
    ("ЛИГА ТРИАТЛОНА & IRONSTAR МОСКВА 113", "half"),
    ("IRONSTAR OLYMPIC EGYPT 2026", "olympic"),
    ("Спринт", "sprint"),
    ("Супер спринт", "supersprint"),
    ("Супер-спринт", "supersprint"),
    ("Эстафета Лига Триатлона Полужелезная", "half"),
])
def test_real_names_and_russian_morphology(name, expected):
    assert classify_triathlon(name) == expected
