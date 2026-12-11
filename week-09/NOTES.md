# Week 09 NOTES: hdbsql


## What is NOT done

- Stretch (DuckDB, q21) is not done.
- The loader (`load.py`) has no reconciliation tests yet. Only the three parsers are tested.
- `tests/fixture.sql` is smaller than the brief asks for (3 towns, 3 blocks, 12 resales instead of about 10 blocks and 30 resales).
- Hand-calculated expected answers exist for 5 queries (q01, q02, q04, q06, q07), not all 20.

## What I learnt

- A loader should reconcile: 246,395 source rows = 246,326 loaded + 69 rejected.
- An index on `resales(block_id)` turned a run of several minutes into seconds.
- PowerShell 5.1 writes a hidden BOM with `-Encoding utf8`, which breaks CSV headers and SQL files.

## Prompts

I did not keep a verbatim list of my prompts this week. The full conversation is saved in my Claude chat history.

## Update: queries and findings (Thursday 10 Dec, evening)

This section replaces the "What is NOT done" list above for the queries and for FINDINGS.md.

**Done and pushed:** all 20 queries (q01 to q20) run on hdb.db, and FINDINGS.md with 5 findings.

**Who wrote what, honestly:** I did not write any of the 20 queries from the English question alone. Claude supplied the SQL, either in full (q01 to q11) or as a skeleton with 1 to 3 blanks that I filled in (q12 to q20: a column name, a number, or a keyword). I typed every query, ran it, and checked the output. I understand what the queries return, but I cannot yet rewrite two of them from the English question without help, so I would not pass that part of the review on my own.

**Deviation, q07:** the resales table does not store the street name, so q07 lists the 3 resales that matched no block (all Geylang 3-room, 2017) instead of listing unmatched streets.

**Fixed bug:** `hdbsql.py` used to crash with a TypeError when a query file was empty. It now prints "error: query is empty or returns no result" and exits 2 (commit eea59fc).
## Explain-it: q12 and q15

I wrote these two explanations myself, in my own words.

**q12:** This SQL code calculates the average monthly resale price of 4-room flats in each town and shows how much the price has increased or decreased compared to the previous recorded month.

**q15:** Q15 finds the median price of resales in each town. It sorts the prices from lowest to highest and picks the middle price, or takes the average of the two middle prices if there is an even number of prices. It then displays the towns from highest to lowest median price.

Honest limits: the brief asks for these before asking any LLM, and that is not fully true here. Claude had already explained the idea (LAG for q12, the median method for q15) and given me the SQL skeleton before I wrote them. For q12 I also had a browser tab for an SQL explainer open when I wrote it, so I cannot claim no outside help was used.

## Tests, CI and PERF

- `tests/test_parsers.py`: 9 tests for `parse_month`, `parse_storey` and `parse_lease_months`, including bad inputs.
- `tests/fixture.sql` with `tests/expected/`: a small database (3 towns, 3 blocks, 12 resales, one resale with no block) and expected answers for q01, q02, q04, q06 and q07. The values are small enough to check by hand against the fixture rows.
- `tests/test_queries.py`: runs those 5 queries through `hdbsql.main(...)` and compares with the expected files. It also tests `list`, `--limit`, an unknown query (exit 1) and a missing database (exit 1).
- In total there are 18 week-09 tests. All 404 tests in the repo pass, and `ruff` and `mypy --strict week-09` are clean.
- CI: added a `mypy --strict week-09` step to `.github/workflows/ci.yml`. The root `pytest` step runs the week-09 tests.
- `PERF.md`: without the two indexes both test queries scan the whole table (about 7 ms); with them SQLite searches the index (about 0.01 to 0.02 ms) and the answers are identical.
- Claude supplied the fixture, the tests and the PERF measuring script. I ran them and checked the output.