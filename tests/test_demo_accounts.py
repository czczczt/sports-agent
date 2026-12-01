"""Демо-учётки стенда: идемпотентность, роли, пароли и хеши без БД."""

import json

from argon2 import PasswordHasher

from scripts import demo_accounts
from scripts.demo_accounts import ACCOUNTS, PASSWORD_LENGTH, sync_accounts

FAST_HASHER = PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1)


class Cursor:
    def __init__(self, row=None):
        self.row = row

    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self):
        self.users = {}
        self.sports = {}
        self.next_id = 1

    def execute(self, sql, params=()):
        sql = " ".join(sql.split())
        if sql.startswith("SELECT id FROM app_user"):
            user = self.users.get(params[0])
            return Cursor((user["id"],) if user else None)
        if sql.startswith("INSERT INTO app_user"):
            username, _, digest, role, display_name = params
            user = {"id": self.next_id, "password_hash": digest, "role": role, "display_name": display_name}
            self.next_id += 1
            self.users[username] = user
            return Cursor((user["id"],))
        if sql.startswith("UPDATE app_user"):
            role, display_name, digest, user_id = params
            user = next(item for item in self.users.values() if item["id"] == user_id)
            user["role"], user["display_name"] = role, display_name
            user["password_hash"] = digest or user["password_hash"]
            return Cursor()
        if sql.startswith("DELETE FROM captain_sport"):
            self.sports[params[0]] = set()
            return Cursor()
        if sql.startswith("INSERT INTO captain_sport"):
            self.sports.setdefault(params[0], set()).add(params[1])
            return Cursor()
        raise AssertionError(sql)


def test_first_run_creates_expected_roles_sports_and_passwords():
    conn = FakeConnection()
    accounts = {item["username"]: item for item in sync_accounts(conn, FAST_HASHER, rotate=False)}

    assert {name: (item["role"], item["sports"]) for name, item in accounts.items()} == {
        "admin_demo": ("admin", []),
        "captain_tri": ("captain", ["triathlon"]),
        "captain_run": ("captain", ["run"]),
        "user_demo": ("user", []),
    }
    passwords = [item["password"] for item in accounts.values()]
    assert all(len(password) == PASSWORD_LENGTH for password in passwords)
    assert len(set(passwords)) == len(passwords)
    assert conn.sports[conn.users["captain_tri"]["id"]] == {"triathlon"}
    assert conn.sports[conn.users["captain_run"]["id"]] == {"run"}


def test_passwords_are_stored_only_as_verifiable_hashes():
    conn = FakeConnection()
    accounts = sync_accounts(conn, FAST_HASHER, rotate=False)

    for item in accounts:
        stored = conn.users[item["username"]]["password_hash"]
        assert item["password"] not in stored
        assert stored.startswith("$argon2")
        assert FAST_HASHER.verify(stored, item["password"])


def test_second_run_is_idempotent_and_keeps_passwords():
    conn = FakeConnection()
    sync_accounts(conn, FAST_HASHER, rotate=False)
    hashes = {name: user["password_hash"] for name, user in conn.users.items()}

    again = sync_accounts(conn, FAST_HASHER, rotate=False)

    assert len(conn.users) == len(ACCOUNTS)
    assert all(item["password"] is None for item in again)
    assert {name: user["password_hash"] for name, user in conn.users.items()} == hashes


def test_rotate_issues_new_working_passwords():
    conn = FakeConnection()
    first = {item["username"]: item["password"] for item in sync_accounts(conn, FAST_HASHER, rotate=False)}

    rotated = {item["username"]: item["password"] for item in sync_accounts(conn, FAST_HASHER, rotate=True)}

    assert len(conn.users) == len(ACCOUNTS)
    for name, password in rotated.items():
        assert password != first[name]
        assert FAST_HASHER.verify(conn.users[name]["password_hash"], password)


def test_drifted_role_and_sports_are_restored():
    conn = FakeConnection()
    sync_accounts(conn, FAST_HASHER, rotate=False)
    conn.users["captain_run"]["role"] = "user"
    conn.sports[conn.users["captain_run"]["id"]].add("ski")

    sync_accounts(conn, FAST_HASHER, rotate=False)

    assert conn.users["captain_run"]["role"] == "captain"
    assert conn.sports[conn.users["captain_run"]["id"]] == {"run"}


def test_main_prints_only_json_with_url(monkeypatch, capsys):
    conn = FakeConnection()

    class Connect:
        def __enter__(self):
            return conn

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(demo_accounts.psycopg, "connect", lambda url: Connect())
    monkeypatch.setattr(demo_accounts, "PasswordHasher", lambda: FAST_HASHER)

    demo_accounts.main([])

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert captured.err == ""
    assert payload["url"] == demo_accounts.FRONTEND_BASE_URL
    assert [item["username"] for item in payload["accounts"]] == [name for name, *_ in ACCOUNTS]
