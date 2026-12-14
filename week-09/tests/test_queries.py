import sqlite3
from pathlib import Path

import hdbsql
import pytest

HERE = Path(__file__).resolve().parent
WEEK = HERE.parent


@pytest.fixture()
def db(tmp_path: Path) -> Path:
    path = tmp_path / "test.db"
    conn = sqlite3.connect(path)
    conn.executescript((WEEK / "schema.sql").read_text(encoding="utf-8-sig"))
    conn.executescript((HERE / "fixture.sql").read_text(encoding="utf-8-sig"))
    conn.commit()
    conn.close()
    return path


@pytest.mark.parametrize("name", ["q01", "q02", "q04", "q06", "q07", "q12"])
def test_query_matches_hand_calculated_answer(
    name: str, db: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = hdbsql.main(["run", name, "--db", str(db)])
    out = capsys.readouterr().out
    expected = (HERE / "expected" / f"{name}.txt").read_text(encoding="utf-8")
    assert code == 0
    assert out.strip().splitlines() == expected.strip().splitlines()


def test_list_shows_all_queries(capsys: pytest.CaptureFixture[str]) -> None:
    assert hdbsql.main(["list"]) == 0
    names = capsys.readouterr().out.split()
    assert "q01" in names and "q20" in names


def test_limit_cuts_the_rows(db: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert hdbsql.main(["run", "q01", "--db", str(db), "--limit", "2"]) == 0
    assert len(capsys.readouterr().out.strip().splitlines()) == 3


def test_unknown_query_exits_1(db: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert hdbsql.main(["run", "q99", "--db", str(db)]) == 1
    assert "no such query" in capsys.readouterr().err


def test_missing_database_exits_1(tmp_path: Path) -> None:
    assert hdbsql.main(["run", "q01", "--db", str(tmp_path / "nope.db")]) == 1