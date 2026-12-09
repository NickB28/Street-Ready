"""Load the HDB resale CSVs into SQLite."""

from __future__ import annotations

import argparse
import csv
import re
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
MONTH_RE = re.compile(r"\d{4}-\d{2}")


def parse_storey(text: str) -> tuple[int, int]:
    """'10 TO 12' -> (10, 12)."""
    m = re.fullmatch(r"\s*(\d+)\s+TO\s+(\d+)\s*", text)
    if not m:
        raise ValueError(f"bad storey range: {text!r}")
    return int(m.group(1)), int(m.group(2))


def parse_lease_months(text: str) -> int:
    """'61 years 04 months' -> 736; '61 years' -> 732."""
    m = re.fullmatch(r"\s*(\d+)\s+years?(?:\s+(\d+)\s+months?)?\s*", text)
    if not m:
        raise ValueError(f"bad lease: {text!r}")
    return int(m.group(1)) * 12 + int(m.group(2) or 0)


def parse_month(text: str) -> str:
    """Only 'YYYY-MM' is accepted."""
    text = text.strip()
    if not MONTH_RE.fullmatch(text):
        raise ValueError(f"bad month: {text!r}")
    return text


@dataclass
class Result:
    source_rows: int = 0
    loaded: int = 0
    rejected: int = 0
    blocks: int = 0
    matched: int = 0


def _int_or_none(text: str) -> int | None:
    text = text.strip()
    return int(text) if text.isdigit() else None


def _load_blocks(
    conn: sqlite3.Connection, path: Path, res: Result
) -> dict[tuple[str, str], int]:
    ids: dict[tuple[str, str], int] = {}
    with path.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            key = (row["blk_no"].strip(), row["street"].strip())
            if key in ids:
                continue
            cur = conn.execute(
                "INSERT INTO blocks (block, street, max_floor_lvl, "
                "year_completed, contract_town) VALUES (?, ?, ?, ?, ?)",
                (
                    key[0],
                    key[1],
                    _int_or_none(row["max_floor_lvl"]),
                    _int_or_none(row["year_completed"]),
                    row["bldg_contract_town"].strip() or None,
                ),
            )
            ids[key] = int(cur.lastrowid or 0)
    res.blocks = len(ids)
    return ids


def _load_resales(
    conn: sqlite3.Connection,
    path: Path,
    block_ids: dict[tuple[str, str], int],
    res: Result,
) -> None:
    town_ids: dict[str, int] = {}
    with path.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            res.source_rows += 1
            try:
                month = parse_month(row["month"])
                smin, smax = parse_storey(row["storey_range"])
                lease_text = row["remaining_lease"].strip()
                lease = parse_lease_months(lease_text) if lease_text else None
                area = float(row["floor_area_sqm"])
                year = int(row["lease_commence_date"])
                price = int(row["resale_price"])
                town = row["town"].strip()
                if price <= 0 or not town:
                    raise ValueError("bad price or town")
            except (ValueError, KeyError):
                res.rejected += 1
                continue
            if town not in town_ids:
                cur = conn.execute("INSERT INTO towns (name) VALUES (?)", (town,))
                town_ids[town] = int(cur.lastrowid or 0)
            key = (row["block"].strip(), row["street_name"].strip())
            block_id = block_ids.get(key)
            if block_id is not None:
                res.matched += 1
            conn.execute(
                "INSERT INTO resales (town_id, block_id, month, flat_type, "
                "storey_min, storey_max, floor_area_sqm, flat_model, "
                "lease_commence_year, remaining_lease_months, price) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    town_ids[town],
                    block_id,
                    month,
                    row["flat_type"].strip(),
                    smin,
                    smax,
                    area,
                    row["flat_model"].strip() or None,
                    year,
                    lease,
                    price,
                ),
            )
            res.loaded += 1


def _assign_block_towns(conn: sqlite3.Connection) -> None:
    """Town of a block = its most common resale town, else its code's town."""
    conn.execute(
        "UPDATE blocks SET town_id = (SELECT r.town_id FROM resales r "
        "WHERE r.block_id = blocks.id GROUP BY r.town_id "
        "ORDER BY COUNT(*) DESC, r.town_id LIMIT 1)"
    )
    conn.execute(
        "UPDATE blocks SET town_id = (SELECT b2.town_id FROM blocks b2 "
        "WHERE b2.contract_town = blocks.contract_town "
        "AND b2.town_id IS NOT NULL GROUP BY b2.town_id "
        "ORDER BY COUNT(*) DESC, b2.town_id LIMIT 1) WHERE town_id IS NULL"
    )


def load(
    resale_csv: Path,
    property_csv: Path,
    db_path: Path,
    schema: Path = HERE / "schema.sql",
) -> Result:
    """Rebuild db_path from the two CSVs in one transaction."""
    if db_path.exists():
        db_path.unlink()
    res = Result()
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(schema.read_text(encoding="utf-8"))
        block_ids = _load_blocks(conn, property_csv, res)
        _load_resales(conn, resale_csv, block_ids, res)
        _assign_block_towns(conn)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return res


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="load", description="Load HDB data")
    p.add_argument("--resale", type=Path, default=HERE / "data" / "resale_2017_onwards.csv")
    p.add_argument("--property", type=Path, default=HERE / "data" / "property_information.csv")
    p.add_argument("--db", type=Path, default=Path("hdb.db"))
    args = p.parse_args(argv)
    for path in (args.resale, args.property):
        if not path.is_file():
            print(f"error: file not found: {path}", file=sys.stderr)
            return 1
    res = load(args.resale, args.property, args.db)
    print(f"source rows: {res.source_rows}")
    print(f"loaded:      {res.loaded}")
    print(f"rejected:    {res.rejected}")
    print(f"matched to a block: {res.matched}")
    print(f"blocks:      {res.blocks}")
    if res.loaded + res.rejected != res.source_rows:
        print("error: loaded + rejected != source rows", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
