import re


def norm_name(name: str | None) -> str:
    """Ключ тождества ФИО: нижний регистр, е вместо ё, слова по алфавиту."""
    if not name:
        return ""
    return " ".join(sorted(re.findall(r"[a-zа-я0-9]+", name.lower().replace("ё", "е"))))
