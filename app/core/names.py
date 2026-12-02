import re


def norm_name(name: str | None) -> str:
    """Ключ тождества ФИО: нижний регистр, е вместо ё, слова по алфавиту."""
    if not name:
        return ""
    return " ".join(sorted(re.findall(r"[a-zа-я0-9]+", name.lower().replace("ё", "е"))))


def split_fio(display_name: str | None) -> tuple[str | None, str | None, str | None]:
    """'Фамилия Имя [Отчество]' -> (фамилия, имя, отчество); недостающие части None."""
    parts = (display_name or "").split()
    if not parts:
        return None, None, None
    return parts[0], parts[1] if len(parts) > 1 else None, " ".join(parts[2:]) or None
