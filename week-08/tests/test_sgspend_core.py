# ruff: noqa: E501
import sqlite3
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from sgspend import db, fx, ledger

FIXTURES = Path(__file__).parent / "fixtures"
INJECTION = "'); DROP TABLE transactions;--"


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    c = db.connect(tmp_path / "t.db")
    db.migrate(c)
    ledger.add_account(c, "Bank", "SGD")
    ledger.add_account(c, "USDCard", "USD")
    c.commit()
    yield c
    c.close()


def add(
    c: sqlite3.Connection,
    category: str = "Food",
    amount: int = 500,
    day: date = date(2015, 3, 2),
    description: str = "x",
    account: str = "Bank",
    currency: str | None = None,
    rates: dict[date, Decimal] | None = None,
) -> bool:
    return ledger.add_transaction(
        c, account=account, category=category, day=day, amount_cents=amount,
        currency=currency, description=description, note=None, rates=rates,
    )


@pytest.mark.parametrize(
    "text,cents", [("12.34", 1234), ("0.05", 5), ("-3.20", -320), ("7", 700), (" 1.5 ", 150)]
)
def test_parse_amount_cents(text: str, cents: int) -> None:
    assert ledger.parse_amount_cents(text) == cents


@pytest.mark.parametrize("text", ["abc", "1.234", "", "nan", "inf", "1e3", "99999999999999999999"])
def test_parse_amount_rejects_bad_input(text: str) -> None:
    with pytest.raises(ValueError):
        ledger.parse_amount_cents(text)


def test_category_lookup_ignores_case(conn: sqlite3.Connection) -> None:
    first = ledger.get_or_create_category(conn, "Food")
    second = ledger.get_or_create_category(conn, "food")
    assert first == second


@pytest.mark.parametrize("cents,text", [(1234, "12.34"), (5, "0.05"), (-320, "-3.20"), (0, "0.00")])
def test_format_cents(cents: int, text: str) -> None:
    assert ledger.format_cents(cents) == text


def test_validate_month_accepts_good_month() -> None:
    assert ledger.validate_month("2015-03") == "2015-03"


@pytest.mark.parametrize("text", ["2015-13", "2015-3", "abcd"])
def test_validate_month_rejects_bad_month(text: str) -> None:
    with pytest.raises(ValueError):
        ledger.validate_month(text)


def test_float_and_decimal_give_different_cents() -> None:
    assert round(5 * 1.3) == 6
    assert fx.usd_to_sgd_cents(5, Decimal("1.3")) == 7


def test_rate_for_exact_day() -> None:
    rates = {date(2015, 3, 13): Decimal("1.395")}
    assert fx.rate_for(date(2015, 3, 13), rates) == (date(2015, 3, 13), Decimal("1.395"))


def test_rate_for_weekend_uses_previous_date() -> None:
    rates = {date(2015, 3, 13): Decimal("1.395")}
    assert fx.rate_for(date(2015, 3, 15), rates)[0] == date(2015, 3, 13)


def test_rate_for_too_far_back_raises() -> None:
    with pytest.raises(LookupError):
        fx.rate_for(date(2015, 5, 1), {date(2015, 3, 13): Decimal("1.4")})


def test_load_rates_skips_bad_rows(tmp_path: Path) -> None:
    p = tmp_path / "r.csv"
    p.write_text("date,exchange_rate_usd\n2015-03-09,1.385\n2015-03-10,\n2015-03-12,abc\n", encoding="utf-8")
    assert fx.load_rates(p) == {date(2015, 3, 9): Decimal("1.385")}


def test_schema_version_is_latest(conn: sqlite3.Connection) -> None:
    assert db.get_version(conn) == db.LATEST_VERSION == 2


def test_migrate_twice_is_harmless(conn: sqlite3.Connection) -> None:
    assert db.migrate(conn) == 2


def test_foreign_keys_are_on(conn: sqlite3.Connection) -> None:
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_foreign_key_is_enforced(conn: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO transactions (account_id, category_id, date, amount_cents, currency, sgd_cents)"
            " VALUES (999, 999, '2015-03-02', 1, 'SGD', 1)"
        )


def test_currency_check_constraint(conn: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        ledger.add_account(conn, "Euro", "EUR")


def test_blank_account_name_check_constraint(conn: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        ledger.add_account(conn, "   ", "SGD")


def test_negative_budget_check_constraint(conn: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        ledger.set_budget(conn, "Food", -1)


def test_money_columns_are_integer(conn: sqlite3.Connection) -> None:
    types = {r[1]: r[2] for r in conn.execute("PRAGMA table_info(transactions)")}
    assert types["amount_cents"] == "INTEGER"
    assert types["sgd_cents"] == "INTEGER"


def test_v1_database_upgrades_without_losing_rows(tmp_path: Path) -> None:
    path = tmp_path / "v1.db"
    raw = sqlite3.connect(path)
    raw.executescript((FIXTURES / "v1.sql").read_text(encoding="utf-8"))
    raw.close()
    c = db.connect(path)
    assert db.get_version(c) == 1
    assert db.migrate(c) == 2
    assert c.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 2
    assert "note" in [r[1] for r in c.execute("PRAGMA table_info(transactions)")]
    c.close()


def test_add_then_duplicate(conn: sqlite3.Connection) -> None:
    assert add(conn) is True
    assert add(conn) is False


def test_unknown_account_raises(conn: sqlite3.Connection) -> None:
    with pytest.raises(LookupError):
        add(conn, account="Nope")


def test_usd_transaction_is_converted_with_previous_date_rate(conn: sqlite3.Connection) -> None:
    rates = {date(2015, 3, 13): Decimal("1.3")}
    add(conn, account="USDCard", amount=1000, day=date(2015, 3, 14), rates=rates)
    row = ledger.list_transactions(conn)[0]
    assert (row.amount_cents, row.currency, row.sgd_cents) == (1000, "USD", 1300)


def test_usd_without_rates_raises(conn: sqlite3.Connection) -> None:
    with pytest.raises(LookupError):
        add(conn, account="USDCard")


def test_sql_injection_category_round_trips(conn: sqlite3.Connection) -> None:
    add(conn, category=INJECTION)
    assert ledger.list_transactions(conn)[0].category == INJECTION
    assert conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 1


def test_list_filter_month(conn: sqlite3.Connection) -> None:
    add(conn, day=date(2015, 3, 2))
    add(conn, day=date(2015, 4, 2))
    assert len(ledger.list_transactions(conn, month="2015-04")) == 1


def test_list_filter_category(conn: sqlite3.Connection) -> None:
    add(conn, category="Food")
    add(conn, category="Bills", description="y")
    assert [t.category for t in ledger.list_transactions(conn, category="Bills")] == ["Bills"]


def test_list_filter_account(conn: sqlite3.Connection) -> None:
    add(conn)
    add(conn, account="USDCard", rates={date(2015, 3, 2): Decimal("1.4")})
    assert len(ledger.list_transactions(conn, account="USDCard")) == 1


def test_budget_set_twice_updates(conn: sqlite3.Connection) -> None:
    ledger.set_budget(conn, "Food", 1000)
    ledger.set_budget(conn, "Food", 2000)
    assert conn.execute("SELECT monthly_cents FROM budgets").fetchall() == [(2000,)]


def test_report_flags_over_budget(conn: sqlite3.Connection) -> None:
    add(conn, amount=3000)
    ledger.set_budget(conn, "Food", 2000)
    row = ledger.report(conn, "2015-03")[0]
    assert (row.spent_cents, row.budget_cents, row.over) == (3000, 2000, True)


def test_report_ignores_other_months(conn: sqlite3.Connection) -> None:
    add(conn, day=date(2015, 4, 2))
    assert ledger.report(conn, "2015-03") == []


def test_report_without_budget_is_not_over(conn: sqlite3.Connection) -> None:
    add(conn, amount=999)
    row = ledger.report(conn, "2015-03")[0]
    assert row.budget_cents is None and row.over is False