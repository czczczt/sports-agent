"""Финальность IRONSTAR по сроку: флаг источника, старый старт без флага, свежий старт без флага."""

from datetime import date
from types import SimpleNamespace

import pytest

from app.modules.bulk_collection.preview import Event, Protocol, RaceGroup
from app.pipeline import finality, ironstar
from app.pipeline.errors import PilotRejected
from app.pipeline.validation import validate_event

ROW = {"participantId": "p1", "fullName": "Иван Петров", "gender": 0, "status": 0, "position": 1,
       "individualGenderPosition": 1, "genderAgeNominationName": "M 30-34",
       "individualGenderAgePosition": 1, "individualResult": "02:00:00", "stageResults": []}


def install_client(monkeypatch, flag, event_extra=None):
    event = {"id": "event", "code": "IronStarTest", "title": "IRONSTAR Test", "disciplineCode": "triathlon",
             "beginDate": "2026-10-02T00:00:00", "races": [
                 {"id": "r1", "name": "Olympic", "disciplineCode": "triathlon", "isRelay": False, "distance": 51.5}],
             **(event_extra or {})}
    client = SimpleNamespace(
        get_event=lambda _: event, race_options=lambda _: {"isFinalProtocol": flag},
        individual_results=lambda *_: ([ROW], 1), s=SimpleNamespace(close=lambda: None),
    )
    monkeypatch.setattr(ironstar, "RRClient", lambda *_a, **_k: client)


def test_flagged_final_protocol_has_no_note(monkeypatch):
    install_client(monkeypatch, True)
    monkeypatch.setattr(finality, "_today", lambda: date(2026, 10, 3))

    race = ironstar.fetch_event("IronStarTest")["races"][0]["race"]

    assert race["is_final"] is True and race["final_note"] is None


def test_unflagged_old_event_is_final_by_age_with_note(monkeypatch):
    install_client(monkeypatch, False, {"endDate": "2026-10-03T00:00:00"})
    monkeypatch.setattr(finality, "_today", lambda: date(2026, 10, 17))

    result = ironstar.fetch_event("IronStarTest")
    validate_event(result)

    race = result["races"][0]["race"]
    assert race["is_final"] is True
    assert race["final_note"] == (
        "Финальность по сроку: протокол не помечен финальным, старт завершён 14 дн. назад"
    )


def test_unflagged_recent_event_is_rejected(monkeypatch):
    install_client(monkeypatch, False, {"endDate": "2026-10-03T00:00:00"})
    monkeypatch.setattr(finality, "_today", lambda: date(2026, 10, 16))

    with pytest.raises(PilotRejected, match="No final"):
        ironstar.fetch_event("IronStarTest")


def test_age_final_still_fails_incomplete_protocol(monkeypatch):
    install_client(monkeypatch, False)
    monkeypatch.setattr(finality, "_today", lambda: date(2026, 12, 1))
    install = ironstar.RRClient("x")
    install.individual_results = lambda *_: ([ROW], 2)
    monkeypatch.setattr(ironstar, "RRClient", lambda *_a, **_k: install)

    with pytest.raises(PilotRejected):
        ironstar.fetch_event("IronStarTest")


def test_preview_exposes_note_without_blocking_warning():
    event = Event("draft:1", 1, "ironstar", 1, "event", "IRONSTAR Test", date(2026, 10, 2), None, None, None,
                  draft_id=1)
    note = "Финальность по сроку: протокол не помечен финальным, старт завершён 20 дн. назад"
    protocol = Protocol(event, "r1", "Olympic", 51500, "triathlon", False, 1, None, True, note=note)

    preview = RaceGroup([protocol], protocol, None).preview()

    assert preview["note"] == note
    assert preview["warning"] is None
    assert preview["preferred_protocol_key"] == protocol.key
