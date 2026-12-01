from app.modules.rating.calculator import SPORT_FORMULA_VERSIONS, formula_version_sql


def test_case_covers_every_sport_and_biathlon_alias():
    sql = formula_version_sql("e.sport")
    for sport, version in SPORT_FORMULA_VERSIONS.items():
        assert f"WHEN '{sport}' THEN '{version}'" in sql
    assert "WHEN 'biathlon' THEN 'ski-v1'" in sql


def test_run_version_can_be_a_placeholder():
    sql = formula_version_sql("x", "%s")
    assert "WHEN 'run' THEN %s" in sql and "'run-v1'" not in sql


def test_unsafe_version_is_rejected(monkeypatch):
    import pytest

    from app.modules.rating import calculator

    monkeypatch.setitem(calculator.SPORT_FORMULA_VERSIONS, "trail", "x'; DROP TABLE a;--")
    with pytest.raises(ValueError):
        formula_version_sql("e.sport")


def test_member_union_excludes_relay_team_rows():
    from app.modules.relays.repository import member_scores_union_sql

    sql = " ".join(member_scores_union_sql(with_formula_version=True).split())
    assert "JOIN race lra ON lra.id = lr.race_id AND lra.race_type IS DISTINCT FROM 'relay'" in sql
