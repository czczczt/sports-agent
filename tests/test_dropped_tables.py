import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [*ROOT.joinpath("app").rglob("*.py"), *ROOT.joinpath("parser_running").glob("*.py"), ROOT / "init_athletes.py"]
DROPPED = re.compile(r"\brunning_athlete_rating\b|\b(?:FROM|INTO|JOIN|UPDATE|TABLE(?: IF NOT EXISTS)?)\s+(?:score|norm)\b", re.I)


def test_code_does_not_reference_tables_dropped_in_20261201_18():
    offenders = [str(path.relative_to(ROOT)) for path in SOURCES if DROPPED.search(path.read_text(encoding="utf-8"))]
    assert offenders == []
