from datetime import date

FINAL_AFTER_DAYS = 14


def _today():
    return date.today()


def final_by_age(flagged, event):
    """Решает финальность протокола: флаг источника или срок после окончания события."""
    if flagged:
        return True, None
    finished = date.fromisoformat((event.get("endDate") or event["beginDate"])[:10])
    age = (_today() - finished).days
    if age < FINAL_AFTER_DAYS:
        return False, None
    return True, (
        f"Финальность по сроку: протокол не помечен финальным, старт завершён {age} дн. назад"
    )
