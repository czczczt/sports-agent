"""Идемпотентно создаёт демо-учётки стенда и печатает доступы JSON в stdout."""
import argparse
import json
import secrets
import string

import psycopg
from argon2 import PasswordHasher

from app.config import DATABASE_URL, FRONTEND_BASE_URL, normalize_postgres_url

PASSWORD_LENGTH = 20
ALPHABET = string.ascii_letters + string.digits
ACCOUNTS = (
    ("admin_demo", "admin", "Демо: администратор", ()),
    ("captain_tri", "captain", "Демо: капитан триатлона", ("triathlon",)),
    ("captain_run", "captain", "Демо: капитан бега", ("run",)),
    ("user_demo", "user", "Демо: пользователь", ()),
)


def new_password() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(PASSWORD_LENGTH))


def sync_account(conn, hasher, username, role, display_name, sports, rotate) -> str | None:
    row = conn.execute("SELECT id FROM app_user WHERE username = %s", (username,)).fetchone()
    password = new_password() if row is None or rotate else None
    digest = hasher.hash(password) if password else None
    if row is None:
        row = conn.execute(
            """INSERT INTO app_user(username, email, password_hash, role, status, display_name, approved_at)
               VALUES (%s, %s, %s, %s, 'active', %s, now()) RETURNING id""",
            (username, f"{username}@example.test", digest, role, display_name),
        ).fetchone()
    else:
        conn.execute(
            """UPDATE app_user SET role = %s, status = 'active', display_name = %s,
                      password_hash = COALESCE(%s, password_hash),
                      failed_logins = 0, locked_until = NULL, updated_at = now()
               WHERE id = %s""",
            (role, display_name, digest, row[0]),
        )
    user_id = row[0]
    conn.execute("DELETE FROM captain_sport WHERE user_id = %s", (user_id,))
    for sport in sports:
        conn.execute(
            "INSERT INTO captain_sport(user_id, sport) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (user_id, sport),
        )
    return password


def sync_accounts(conn, hasher, rotate) -> list[dict]:
    return [
        {
            "username": username, "role": role, "sports": list(sports),
            "password": sync_account(conn, hasher, username, role, display_name, sports, rotate),
        }
        for username, role, display_name, sports in ACCOUNTS
    ]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rotate", action="store_true", help="выдать новые пароли существующим учёткам")
    args = parser.parse_args(argv)
    hasher = PasswordHasher()
    with psycopg.connect(normalize_postgres_url(DATABASE_URL)) as conn:
        accounts = sync_accounts(conn, hasher, args.rotate)
    print(json.dumps({"url": FRONTEND_BASE_URL, "accounts": accounts}, ensure_ascii=False))


if __name__ == "__main__":
    main()
