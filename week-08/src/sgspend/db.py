"""Database connection, schema and migrations for sgspend."""

import sqlite3
from pathlib import Path

LATEST_VERSION = 2

# Each migration is a list of SQL statements. No user input is ever formatted in.
MIGRATIONS: dict[int, list[str]] = {
    1: [
        """CREATE TABLE schema_version (version INTEGER NOT NULL)""",
        """CREATE TABLE accounts (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE CHECK (length(trim(name)) > 0),
            currency TEXT NOT NULL CHECK (currency IN ('SGD', 'USD'))
        )""",
        """CREATE TABLE categories (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE CHECK (length(trim(name)) > 0)
        )""",
        """CREATE TABLE transactions (
            id INTEGER PRIMARY KEY,
            account_id INTEGER NOT NULL REFERENCES accounts(id),
            category_id INTEGER NOT NULL REFERENCES categories(id),
            date TEXT NOT NULL
                CHECK (date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
            amount_cents INTEGER NOT NULL,
            currency TEXT NOT NULL CHECK (currency IN ('SGD', 'USD')),
            sgd_cents INTEGER NOT NULL,
            description TEXT NOT NULL DEFAULT ''
        )""",
        # Dedupe key: the same account, date, amount, currency and description
        # is treated as the same transaction.
        """CREATE UNIQUE INDEX uq_transaction_dedupe ON transactions
            (account_id, date, amount_cents, currency, description)""",
        """CREATE TABLE budgets (
            category_id INTEGER PRIMARY KEY REFERENCES categories(id),
            monthly_cents INTEGER NOT NULL CHECK (monthly_cents >= 0)
        )""",
    ],
    2: [
        "ALTER TABLE transactions ADD COLUMN note TEXT",
    ],
}


def connect(path: str | Path) -> sqlite3.Connection:
    """Open the database with foreign keys switched on (SQLite has them off by default)."""
    conn = sqlite3.connect(str(path))
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_version(conn: sqlite3.Connection) -> int:
    has_table = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'schema_version'"
    ).fetchone()
    if has_table is None:
        return 0
    row = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()
    return int(row[0] or 0)


def migrate(conn: sqlite3.Connection) -> int:
    """Upgrade the database to LATEST_VERSION. Each step is all-or-nothing."""
    version = get_version(conn)
    for target in range(version + 1, LATEST_VERSION + 1):
        with conn:  # commits if every statement works, rolls back if one fails
            for statement in MIGRATIONS[target]:
                conn.execute(statement)
            conn.execute("INSERT INTO schema_version (version) VALUES (?)", (target,))
    return get_version(conn)