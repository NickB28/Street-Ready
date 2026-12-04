# ruff: noqa: E501
import csv
import json
import sqlite3
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from sgspend import cli, db, fx, importer, ledger

ROOT = Path(__file__).parents[1]
SAMPLE = ROOT / "data" / "sample_statement.csv"
RATES = ROOT / "src" / "sgspend" / "data" / "sgd_usd_daily.csv"
HEADER = "date,account,category,amount,currency,description\n"
INJECTION = "'); DROP TABLE transactions;--"
ACCOUNTS = [("Bank", "SGD"), ("PayLah", "SGD"), ("USDCard", "USD")]


def rates() -> dict[date, Decimal]:
    return fx.load_rates(RATES)


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    c = db.connect(tmp_path / "i.db")
    db.migrate(c)
    for name, cur in ACCOUNTS:
        ledger.add_account(c, name, cur)
    c.commit()
    yield c
    c.close()


def count_tx(c: sqlite3.Connection) -> int:
    return int(c.execute("SELECT COUNT(*) FROM transactions").fetchone()[0])


def count_cat(c: sqlite3.Connection) -> int:
    return int(c.execute("SELECT COUNT(*) FROM categories").fetchone()[0])


def test_sample_import_counts(conn: sqlite3.Connection) -> None:
    result = importer.import_csv(conn, SAMPLE, rates())
    assert (result.added, result.duplicates, len(result.errors)) == (54, 3, 3)
    assert not result.rolled_back
    assert count_tx(conn) == 54


def test_bad_rows_are_reported_by_line_number(conn: sqlite3.Connection) -> None:
    result = importer.import_csv(conn, SAMPLE, rates())
    assert [line for line, _ in result.errors] == [21, 43, 58]


def test_reimporting_adds_zero_rows(conn: sqlite3.Connection) -> None:
    importer.import_csv(conn, SAMPLE, rates())
    before = count_tx(conn)
    again = importer.import_csv(conn, SAMPLE, rates())
    assert again.added == 0
    assert count_tx(conn) == before


def test_usd_rows_are_converted(conn: sqlite3.Connection) -> None:
    importer.import_csv(conn, SAMPLE, rates())
    rows = ledger.list_transactions(conn, account="USDCard")
    assert len(rows) == 2
    assert all(r.currency == "USD" and r.sgd_cents != r.amount_cents for r in rows)


def test_saturday_usd_row_uses_friday_rate(conn: sqlite3.Connection) -> None:
    importer.import_csv(conn, SAMPLE, rates())
    row = next(t for t in ledger.list_transactions(conn) if t.description == "Music streaming")
    used_day, rate = fx.rate_for(date(2015, 3, 14), rates())
    assert used_day < date(2015, 3, 14)
    assert row.sgd_cents == fx.usd_to_sgd_cents(999, rate)


def test_strict_bad_row_leaves_database_unchanged(conn: sqlite3.Connection, tmp_path: Path) -> None:
    importer.import_csv(conn, SAMPLE, rates())
    tx_before, cat_before = count_tx(conn), count_cat(conn)
    p = tmp_path / "bad.csv"
    p.write_text(HEADER + "2015-04-01,Bank,NewCategory,3.00,,new row\n2015-04-02,Nope,Food,1.00,,bad\n", encoding="utf-8")
    result = importer.import_csv(conn, p, rates(), strict=True)
    assert result.rolled_back
    assert result.added == 0
    assert (count_tx(conn), count_cat(conn)) == (tx_before, cat_before)


def test_strict_on_clean_file_commits(conn: sqlite3.Connection, tmp_path: Path) -> None:
    p = tmp_path / "ok.csv"
    p.write_text(HEADER + "2015-04-01,Bank,Food,3.00,,a\n2015-04-02,Bank,Food,4.00,,b\n", encoding="utf-8")
    result = importer.import_csv(conn, p, rates(), strict=True)
    assert (result.added, result.rolled_back) == (2, False)


def test_crash_halfway_leaves_no_partial_import(conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    original = ledger.add_transaction
    calls = {"n": 0}

    def flaky(*args: Any, **kwargs: Any) -> bool:
        calls["n"] += 1
        if calls["n"] == 5:
            raise RuntimeError("boom")
        return original(*args, **kwargs)

    monkeypatch.setattr(ledger, "add_transaction", flaky)
    with pytest.raises(RuntimeError):
        importer.import_csv(conn, SAMPLE, rates())
    assert count_tx(conn) == 0
    assert count_cat(conn) == 0


def test_bad_header_raises(conn: sqlite3.Connection, tmp_path: Path) -> None:
    p = tmp_path / "h.csv"
    p.write_text("a,b,c\n", encoding="utf-8")
    with pytest.raises(ValueError):
        importer.import_csv(conn, p, rates())


def test_blank_lines_are_skipped(conn: sqlite3.Connection, tmp_path: Path) -> None:
    p = tmp_path / "b.csv"
    p.write_text(HEADER + "\n2015-04-01,Bank,Food,3.00,,a\n\n", encoding="utf-8")
    assert importer.import_csv(conn, p, rates()).added == 1


def test_wrong_column_count_is_an_error(conn: sqlite3.Connection, tmp_path: Path) -> None:
    p = tmp_path / "c.csv"
    p.write_text(HEADER + "2015-04-01,Bank\n", encoding="utf-8")
    result = importer.import_csv(conn, p, rates())
    assert result.added == 0 and len(result.errors) == 1


def test_refund_negative_amount_is_accepted(conn: sqlite3.Connection, tmp_path: Path) -> None:
    p = tmp_path / "r.csv"
    p.write_text(HEADER + "2015-04-01,Bank,Food,-3.00,,refund\n", encoding="utf-8")
    importer.import_csv(conn, p, rates())
    assert ledger.list_transactions(conn)[0].amount_cents == -300


def run(db_path: Path, *args: str) -> int:
    return cli.main(["--db", str(db_path), *args])


@pytest.fixture
def dbfile(tmp_path: Path) -> Path:
    p = tmp_path / "cli.db"
    for name, cur in ACCOUNTS:
        assert run(p, "account", "add", name, cur) == 0
    return p


def test_cli_account_add(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(tmp_path / "a.db", "account", "add", "Bank", "SGD") == 0
    assert "added account Bank" in capsys.readouterr().out


def test_cli_add_and_list(dbfile: Path, capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()
    assert run(dbfile, "add", "--date", "2015-03-02", "--account", "Bank", "--category", "Food", "--amount", "4.50", "--description", "kopi") == 0
    assert run(dbfile, "list") == 0
    assert "kopi" in capsys.readouterr().out


def test_cli_add_duplicate(dbfile: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ("add", "--date", "2015-03-02", "--account", "Bank", "--category", "Food", "--amount", "4.50")
    run(dbfile, *args)
    capsys.readouterr()
    assert run(dbfile, *args) == 0
    assert "duplicate" in capsys.readouterr().out


def test_cli_add_bad_date_returns_1(dbfile: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = run(dbfile, "add", "--date", "nope", "--account", "Bank", "--category", "Food", "--amount", "1")
    assert code == 1
    assert "bad date" in capsys.readouterr().err


def test_cli_add_unknown_account_returns_1(dbfile: Path) -> None:
    assert run(dbfile, "add", "--date", "2015-03-02", "--account", "Nope", "--category", "Food", "--amount", "1") == 1


def test_cli_add_usd_account(dbfile: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(dbfile, "add", "--date", "2015-03-14", "--account", "USDCard", "--category", "Fun", "--amount", "9.99") == 0
    capsys.readouterr()
    run(dbfile, "list")
    assert "USD" in capsys.readouterr().out


def test_cli_import_summary(dbfile: Path, capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()
    assert run(dbfile, "import", str(SAMPLE)) == 0
    captured = capsys.readouterr()
    assert "added 54, duplicates 3, errors 3" in captured.out
    assert "line 21" in captured.err


def test_cli_import_twice_adds_zero(dbfile: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run(dbfile, "import", str(SAMPLE))
    capsys.readouterr()
    assert run(dbfile, "import", str(SAMPLE)) == 0
    assert "added 0" in capsys.readouterr().out


def test_cli_import_strict_returns_1_and_adds_nothing(dbfile: Path, capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()
    assert run(dbfile, "import", str(SAMPLE), "--strict") == 1
    capsys.readouterr()
    run(dbfile, "list")
    assert capsys.readouterr().out == ""


def test_cli_import_missing_file_returns_1(dbfile: Path, tmp_path: Path) -> None:
    assert run(dbfile, "import", str(tmp_path / "nope.csv")) == 1


def test_cli_list_filters(dbfile: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run(dbfile, "import", str(SAMPLE))
    capsys.readouterr()
    assert run(dbfile, "list", "--month", "2015-03", "--category", "Bills") == 0
    out = capsys.readouterr().out
    assert "Mobile plan" in out and "Lunch" not in out


def test_cli_budget_and_report_text(dbfile: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run(dbfile, "import", str(SAMPLE))
    assert run(dbfile, "budget", "set", "Food", "100") == 0
    capsys.readouterr()
    assert run(dbfile, "report", "2015-03") == 0
    assert "OVER BUDGET" in capsys.readouterr().out


def test_cli_report_json(dbfile: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run(dbfile, "import", str(SAMPLE))
    run(dbfile, "budget", "set", "Food", "100")
    capsys.readouterr()
    assert run(dbfile, "report", "2015-03", "--format", "json") == 0
    data = json.loads(capsys.readouterr().out)
    food = next(c for c in data["categories"] if c["category"] == "Food")
    assert data["month"] == "2015-03" and food["over_budget"] is True


def test_cli_report_bad_month_returns_1(dbfile: Path) -> None:
    assert run(dbfile, "report", "2015-13") == 1


def test_cli_export(dbfile: Path, tmp_path: Path) -> None:
    run(dbfile, "import", str(SAMPLE))
    out = tmp_path / "out.csv"
    assert run(dbfile, "export", str(out)) == 0
    rows = list(csv.reader(out.open(encoding="utf-8", newline="")))
    assert len(rows) == 55 and rows[0][0] == "date"


def test_cli_sql_injection_category(dbfile: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(dbfile, "add", "--date", "2015-03-02", "--account", "Bank", "--category", INJECTION, "--amount", "1") == 0
    capsys.readouterr()
    assert run(dbfile, "list") == 0
    assert INJECTION in capsys.readouterr().out


def test_cli_help_exits_zero() -> None:
    assert cli.main(["--help"]) == 0


def test_cli_no_command_returns_2(tmp_path: Path) -> None:
    assert cli.main(["--db", str(tmp_path / "x.db")]) == 2


def test_db_env_var_is_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "env.db"
    monkeypatch.setenv("SGSPEND_DB", str(target))
    assert cli.main(["account", "add", "Bank", "SGD"]) == 0
    assert target.exists()


def test_db_flag_beats_env_var(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SGSPEND_DB", str(tmp_path / "env.db"))
    flag = tmp_path / "flag.db"
    assert cli.main(["--db", str(flag), "account", "add", "Bank", "SGD"]) == 0
    assert flag.exists() and not (tmp_path / "env.db").exists()


def test_default_db_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SGSPEND_DB", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert cli.resolve_db_path(None) == tmp_path / ".sgspend" / "sgspend.db"


def test_bad_amounts_are_reported_and_skipped(conn: sqlite3.Connection, tmp_path: Path) -> None:
    p = tmp_path / "d.csv"
    p.write_text(HEADER + "2015-04-01,Bank,Food,3.00,,ok\n2015-04-02,Bank,Food,1e3,,sci\n2015-04-03,Bank,Food,99999999999999999999,,big\n", encoding="utf-8")
    result = importer.import_csv(conn, p, rates())
    assert result.added == 1
    assert [line for line, _ in result.errors] == [3, 4]