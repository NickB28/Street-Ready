# ruff: noqa: E501
"""Money operations on the sgspend database. Every query uses placeholders."""

import re
import sqlite3
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import NamedTuple

from sgspend.fx import rate_for, usd_to_sgd_cents


class TxRow(NamedTuple):
    id: int
    date: str
    account: str
    category: str
    amount_cents: int
    currency: str
    sgd_cents: int
    description: str
    note: str | None


class ReportRow(NamedTuple):
    category: str
    spent_cents: int
    budget_cents: int | None
    over: bool


def parse_amount_cents(text: str) -> int:
    """'12.34' -> 1234. Exact (Decimal), at most 2 decimal places."""
    if "e" in text.lower():
     raise ValueError("scientific notation not allowed")   

    try:
        value = Decimal(text.strip())
    except InvalidOperation as exc:
        raise ValueError(f"not a number: {text!r}") from exc
    if not value.is_finite():
        raise ValueError(f"not a number: {text!r}")
    cents = value * 100
    if cents != cents.to_integral_value():
        raise ValueError(f"more than 2 decimal places: {text!r}")
    if abs(cents) > 10_000_000_000:
        raise ValueError(f"amount too large: {text!r}")   
    return int(cents)


def format_cents(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    return f"{sign}{whole}.{frac:02d}"


def validate_month(text: str) -> str:
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", text):
        raise ValueError(f"month must look like YYYY-MM, got {text!r}")
    return text


def get_or_create_category(conn: sqlite3.Connection, name: str) -> int:
    name = name.strip()
    if not name:
        raise ValueError("category name must not be blank")
    row = conn.execute("SELECT id FROM categories WHERE name = ? COLLATE NOCASE", (name,)).fetchone()
    if row is not None:
        return int(row[0])
    cursor = conn.execute("INSERT INTO categories (name) VALUES (?)", (name,))
    return int(cursor.lastrowid or 0)


def add_account(conn: sqlite3.Connection, name: str, currency: str) -> int:
    cursor = conn.execute(
        "INSERT INTO accounts (name, currency) VALUES (?, ?)", (name, currency)
    )
    return int(cursor.lastrowid or 0)


def add_transaction(
    conn: sqlite3.Connection,
    *,
    account: str,
    category: str,
    day: date,
    amount_cents: int,
    currency: str | None,
    description: str,
    note: str | None,
    rates: dict[date, Decimal] | None,
) -> bool:
    """Insert one transaction. Returns False if it is a duplicate (nothing added).

    Dedupe key: account + date + amount + currency + description.
    The caller owns the transaction (commit or rollback).
    """
    row = conn.execute(
        "SELECT id, currency FROM accounts WHERE name = ?", (account,)
    ).fetchone()
    if row is None:
        raise LookupError(f"unknown account {account!r}")
    account_id = int(row[0])
    used_currency = currency if currency is not None else str(row[1])
    if used_currency not in ("SGD", "USD"):
        raise ValueError(f"currency must be SGD or USD, got {used_currency!r}")
    if used_currency == "USD":
        if rates is None:
            raise LookupError("no exchange rates loaded for a USD transaction")
        _, rate = rate_for(day, rates)
        sgd_cents = usd_to_sgd_cents(amount_cents, rate)
    else:
        sgd_cents = amount_cents
    category_id = get_or_create_category(conn, category)
    iso = day.isoformat()
    existing = conn.execute(
        "SELECT 1 FROM transactions WHERE account_id = ? AND date = ? "
        "AND amount_cents = ? AND currency = ? AND description = ?",
        (account_id, iso, amount_cents, used_currency, description),
    ).fetchone()
    if existing is not None:
        return False
    conn.execute(
        "INSERT INTO transactions (account_id, category_id, date, amount_cents, "
        "currency, sgd_cents, description, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (account_id, category_id, iso, amount_cents, used_currency, sgd_cents,
         description, note),
    )
    return True


def list_transactions(
    conn: sqlite3.Connection,
    month: str | None = None,
    category: str | None = None,
    account: str | None = None,
) -> list[TxRow]:
    rows = conn.execute(
        """SELECT t.id, t.date, a.name, c.name, t.amount_cents, t.currency,
                  t.sgd_cents, t.description, t.note
           FROM transactions t
           JOIN accounts a ON a.id = t.account_id
           JOIN categories c ON c.id = t.category_id
           WHERE (? IS NULL OR substr(t.date, 1, 7) = ?)
             AND (? IS NULL OR c.name = ?)
             AND (? IS NULL OR a.name = ?)
           ORDER BY t.date, t.id""",
        (month, month, category, category, account, account),
    ).fetchall()
    return [TxRow(*row) for row in rows]


def set_budget(conn: sqlite3.Connection, category: str, monthly_cents: int) -> None:
    category_id = get_or_create_category(conn, category)
    conn.execute(
        "INSERT INTO budgets (category_id, monthly_cents) VALUES (?, ?) "
        "ON CONFLICT(category_id) DO UPDATE SET monthly_cents = excluded.monthly_cents",
        (category_id, monthly_cents),
    )


def report(conn: sqlite3.Connection, month: str) -> list[ReportRow]:
    """Spend per category (in SGD cents) against the budget for one YYYY-MM month."""
    rows = conn.execute(
        """SELECT c.name, COALESCE(SUM(t.sgd_cents), 0) AS spent, b.monthly_cents
           FROM categories c
           LEFT JOIN transactions t
                  ON t.category_id = c.id AND substr(t.date, 1, 7) = ?
           LEFT JOIN budgets b ON b.category_id = c.id
           GROUP BY c.id
           HAVING spent <> 0 OR b.monthly_cents IS NOT NULL
           ORDER BY c.name""",
        (month,),
    ).fetchall()
    return [
        ReportRow(str(n), int(s), None if b is None else int(b), b is not None and s > b)
        for n, s, b in rows
    ]