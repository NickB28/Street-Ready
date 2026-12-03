# ruff: noqa: E501
"""Command-line interface for sgspend.

Database path order: --db, then the SGSPEND_DB environment variable, then
~/.sgspend/sgspend.db. Exchange rates: --rates, then SGSPEND_RATES, then the
MAS rates file bundled with the package.
"""

import argparse
import csv
import json
import os
import sqlite3
import sys
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path

from sgspend import db, fx, importer, ledger

DEFAULT_RATES = Path(__file__).parent / "data" / "sgd_usd_daily.csv"


def resolve_db_path(cli_value: str | None) -> Path:
    if cli_value:
        return Path(cli_value)
    env_value = os.environ.get("SGSPEND_DB")
    if env_value:
        return Path(env_value)
    return Path.home() / ".sgspend" / "sgspend.db"


def load_rates(cli_value: str | None) -> dict[date, Decimal]:
    path = cli_value or os.environ.get("SGSPEND_RATES") or str(DEFAULT_RATES)
    return fx.load_rates(path)


def parse_date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"bad date {text!r}, expected YYYY-MM-DD") from None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sgspend", description="Track your spending.")
    parser.add_argument("--db", help="database file (default: $SGSPEND_DB or ~/.sgspend/sgspend.db)")
    sub = parser.add_subparsers(dest="command", required=True)

    account = sub.add_parser("account", help="manage accounts")
    account_sub = account.add_subparsers(dest="account_command", required=True)
    account_add = account_sub.add_parser("add", help="add an account")
    account_add.add_argument("name")
    account_add.add_argument("currency", choices=["SGD", "USD"])

    add = sub.add_parser("add", help="add one transaction")
    add.add_argument("--date", required=True, help="YYYY-MM-DD")
    add.add_argument("--account", required=True)
    add.add_argument("--category", required=True)
    add.add_argument("--amount", required=True, help="e.g. 12.50")
    add.add_argument("--currency", choices=["SGD", "USD"])
    add.add_argument("--description", default="")
    add.add_argument("--note")
    add.add_argument("--rates", help="MAS rates CSV")

    imp = sub.add_parser("import", help="import a bank-statement CSV")
    imp.add_argument("file")
    imp.add_argument("--strict", action="store_true", help="any bad row cancels the import")
    imp.add_argument("--rates", help="MAS rates CSV")

    lst = sub.add_parser("list", help="list transactions")
    lst.add_argument("--month", help="YYYY-MM")
    lst.add_argument("--category")
    lst.add_argument("--account")

    budget = sub.add_parser("budget", help="monthly budgets")
    budget_sub = budget.add_subparsers(dest="budget_command", required=True)
    budget_set = budget_sub.add_parser("set", help="set a category budget")
    budget_set.add_argument("category")
    budget_set.add_argument("amount")

    rep = sub.add_parser("report", help="spend per category against budget")
    rep.add_argument("month", help="YYYY-MM")
    rep.add_argument("--format", choices=["text", "json"], default="text")

    exp = sub.add_parser("export", help="export all transactions to CSV")
    exp.add_argument("file")
    return parser

def _print_report(rows: list[ledger.ReportRow], month: str, as_json: bool) -> None:
    if as_json:
        payload = [
            {
                "category": r.category,
                "spent": ledger.format_cents(r.spent_cents),
                "budget": None if r.budget_cents is None else ledger.format_cents(r.budget_cents),
                "over_budget": r.over,
            }
            for r in rows
        ]
        print(json.dumps({"month": month, "categories": payload}, indent=2))
        return
    print(f"Report for {month} (SGD)")
    for r in rows:
        budget = "no budget" if r.budget_cents is None else ledger.format_cents(r.budget_cents)
        flag = "  OVER BUDGET" if r.over else ""
        print(f"  {r.category:<16}{ledger.format_cents(r.spent_cents):>10}  / {budget}{flag}")


def _run(args: argparse.Namespace, conn: sqlite3.Connection) -> int:
    if args.command == "account":
        ledger.add_account(conn, args.name, args.currency)
        conn.commit()
        print(f"added account {args.name} ({args.currency})")
    elif args.command == "add":
        added = ledger.add_transaction(
            conn,
            account=args.account,
            category=args.category,
            day=parse_date(args.date),
            amount_cents=ledger.parse_amount_cents(args.amount),
            currency=args.currency,
            description=args.description,
            note=args.note,
            rates=load_rates(args.rates) if args.currency == "USD" else load_rates_if_needed(conn, args),
        )
        conn.commit()
        print("added" if added else "duplicate, nothing added")
    elif args.command == "import":
        result = importer.import_csv(conn, args.file, load_rates(args.rates), strict=args.strict)
        for line, message in result.errors:
            print(f"line {line}: {message}", file=sys.stderr)
        if result.rolled_back:
            print("import cancelled (strict mode): nothing was added", file=sys.stderr)
            return 1
        print(f"added {result.added}, duplicates {result.duplicates}, errors {len(result.errors)}")
    elif args.command == "list":
        month = ledger.validate_month(args.month) if args.month else None
        for t in ledger.list_transactions(conn, month, args.category, args.account):
            print(
                f"{t.date}  {t.account:<8}{t.category:<14}"
                f"{ledger.format_cents(t.amount_cents):>10} {t.currency}  {t.description}"
            )
    elif args.command == "budget":
        ledger.set_budget(conn, args.category, ledger.parse_amount_cents(args.amount))
        conn.commit()
        print(f"budget for {args.category} set")
    elif args.command == "report":
        month = ledger.validate_month(args.month)
        _print_report(ledger.report(conn, month), month, args.format == "json")
    elif args.command == "export":
        with open(args.file, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["date", "account", "category", "amount", "currency", "sgd", "description"])
            for t in ledger.list_transactions(conn):
                writer.writerow([
                    t.date, t.account, t.category, ledger.format_cents(t.amount_cents),
                    t.currency, ledger.format_cents(t.sgd_cents), t.description,
                ])
        print(f"exported to {args.file}")
    return 0


def load_rates_if_needed(conn: sqlite3.Connection, args: argparse.Namespace) -> dict[date, Decimal] | None:
    """Load rates only when the target account is a USD account."""
    row = conn.execute("SELECT currency FROM accounts WHERE name = ?", (args.account,)).fetchone()
    return load_rates(args.rates) if row is not None and row[0] == "USD" else None


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2
    path = resolve_db_path(args.db)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = db.connect(path)
    try:
        db.migrate(conn)
        return _run(args, conn)
    except (ValueError, LookupError, sqlite3.Error, OSError) as exc:
        conn.rollback()
        print(f"sgspend: error: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())