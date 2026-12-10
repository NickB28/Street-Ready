"""hdbsql: list and run the SQL queries in queries/."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUERIES = HERE / "queries"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="hdbsql")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("list", help="list the queries")
    run = sub.add_parser("run", help="run one query, e.g. run q01")
    run.add_argument("name")
    run.add_argument("--db", type=Path, default=Path("hdb.db"))
    run.add_argument("--limit", type=int, default=None)
    args = p.parse_args(argv)
    if args.cmd == "list":
        for f in sorted(QUERIES.glob("q*.sql")):
            print(f.stem)
        return 0
    if args.cmd == "run":
        sql_file = QUERIES / f"{args.name}.sql"
        if not sql_file.is_file():
            print(f"error: no such query: {args.name}", file=sys.stderr)
            return 1
        if not args.db.is_file():
            print(f"error: database not found: {args.db}", file=sys.stderr)
            return 1
        conn = sqlite3.connect(args.db)
        try:
            cur = conn.execute(sql_file.read_text(encoding="utf-8-sig"))
            if cur.description is None:
                print("error: query is empty or returns no result", file=sys.stderr)
                return 2
            print(" | ".join(d[0] for d in cur.description))
            rows = cur.fetchmany(args.limit) if args.limit else cur.fetchall()
            for row in rows:
                print(" | ".join(str(v) for v in row))
        except sqlite3.Error as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        finally:
            conn.close()
        return 0
    p.print_usage(sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())