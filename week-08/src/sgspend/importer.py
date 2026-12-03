"""Bank-statement CSV import.

Format (header required): date,account,category,amount,currency,description
  date: YYYY-MM-DD; amount: decimal with at most 2 places (refunds are negative);
  currency: SGD or USD, or empty to use the account's currency.
Dedupe key: account + date + amount + currency + description.
The whole import is ONE database transaction: strict mode rolls everything back on
the first bad row, normal mode skips bad rows, and a crash rolls everything back.
"""

import csv
import sqlite3
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from sgspend import ledger

EXPECTED_HEADER = ["date", "account", "category", "amount", "currency", "description"]


class _StrictAbort(Exception):
    pass


@dataclass
class ImportResult:
    added: int = 0
    duplicates: int = 0
    errors: list[tuple[int, str]] = field(default_factory=list)  # (line number, message)
    rolled_back: bool = False


def _import_row(
    conn: sqlite3.Connection, row: list[str], rates: dict[date, Decimal] | None
) -> bool:
    if len(row) != len(EXPECTED_HEADER):
        raise ValueError(f"expected {len(EXPECTED_HEADER)} columns, got {len(row)}")
    raw_date, account, category, raw_amount, raw_currency, description = (
        cell.strip() for cell in row
    )
    try:
        day = date.fromisoformat(raw_date)
    except ValueError:
        raise ValueError(f"bad date {raw_date!r}") from None
    return ledger.add_transaction(
        conn,
        account=account,
        category=category,
        day=day,
        amount_cents=ledger.parse_amount_cents(raw_amount),
        currency=raw_currency.upper() or None,
        description=description,
        note=None,
        rates=rates,
    )


def import_csv(
    conn: sqlite3.Connection,
    path: str | Path,
    rates: dict[date, Decimal] | None,
    strict: bool = False,
) -> ImportResult:
    result = ImportResult()
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if header is None or [h.strip().lower() for h in header] != EXPECTED_HEADER:
            raise ValueError("bad header, expected: " + ",".join(EXPECTED_HEADER))
        if conn.in_transaction:
            conn.commit()
        conn.execute("BEGIN")
        try:
            for row in reader:
                if not any(cell.strip() for cell in row):
                    continue
                try:
                    inserted = _import_row(conn, row, rates)
                except (ValueError, LookupError, sqlite3.IntegrityError) as exc:
                    result.errors.append((reader.line_num, str(exc)))
                    if strict:
                        raise _StrictAbort from exc
                    continue
                if inserted:
                    result.added += 1
                else:
                    result.duplicates += 1
        except _StrictAbort:
            conn.rollback()
            result.added = 0
            result.duplicates = 0
            result.rolled_back = True
            return result
        except BaseException:
            conn.rollback()
            raise
        conn.commit()
    return result