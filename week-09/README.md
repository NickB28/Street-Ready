# Week 09: hdbsql (HDB resale prices in SQLite)

Loads Singapore HDB resale data into SQLite and runs SQL queries on it.

## Get the code (HTTPS)

    git clone https://github.com/NickB28/Street-Ready.git
    cd Street-Ready

## Set up (Windows PowerShell)

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1

## Set up (macOS / Linux)

    python3 -m venv .venv
    source .venv/bin/activate

## Download the data (by hand)

The full resale file is 23 MB and is not committed. Download both CSVs from data.gov.sg:

1. "Resale flat prices based on registration date from Jan-2017 onwards"
2. "HDB Property Information"

Save them as `week-09/data/resale_2017_onwards.csv` and `week-09/data/property_information.csv`.
URLs, download date, row counts and SHA-256 hashes are in `week-09/data/SOURCES.md`.
A 2,000-row sample is committed as `week-09/data/resale_sample.csv`.

## Load the database

Windows PowerShell:

    python week-09\load.py --db week-09\hdb.db

macOS / Linux:

    python3 week-09/load.py --db week-09/hdb.db

Re-running rebuilds the same database. The loader prints source rows, loaded rows,
rejected rows and blocks, and checks that loaded + rejected = source rows.
Try it on the sample with `--resale week-09/data/resale_sample.csv`.

## Run a query

Windows PowerShell:

    python -c "import sqlite3; c=sqlite3.connect('week-09/hdb.db'); [print(r) for r in c.execute(open('week-09/queries/q01.sql').read())]"

Queries are in `week-09/queries/` (q01 to q03 so far). Or use the runner: `python week-09/hdbsql.py list` and `python week-09/hdbsql.py run q02 --db week-09/hdb.db [--limit N]`.

## Schema

    towns (id, name)
    blocks (id, town_id -> towns, block, street, max_floor_lvl, year_completed, contract_town)
    resales (id, town_id -> towns, block_id -> blocks (nullable), month, flat_type,
             storey_min, storey_max, floor_area_sqm, flat_model,
             lease_commence_year, remaining_lease_months, price)

Indexes: `resales(block_id)` and `resales(town_id, month)`.