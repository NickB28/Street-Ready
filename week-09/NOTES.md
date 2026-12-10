# Week 09 NOTES: hdbsql

## How I made this (honest account)

I built this week with Claude's help, step by step. I ran every command, typed or pasted every file, read the errors and fixed what broke.

- **Week 08 review fix:** I typed the code and tests myself. Claude explained the concepts and gave me some conditions (`"e" in text.lower()`, `COLLATE NOCASE`). Details are in week-08/NOTES.md.
- **Data, SOURCES.md, sample:** I downloaded both files by hand. A script that Claude gave me wrote SOURCES.md and the sample.
- **schema.sql:** I typed the three tables myself, line by line, with Claude's instructions.
- **load.py:** Claude supplied the code. I pasted it, ran it, and worked through the problems (a BOM in PowerShell-written files, a slow load until I added an index).
- **hdbsql.py (runner):** Claude supplied the code. I pasted it and tested `list`, `run q02` and an unknown query (clean error, exit code 1). There are no automated tests for it yet.
- **q01 to q03:** Claude gave me the SQL and I typed and ran it. I have not yet written a query from the English question on my own.

## What is NOT done

The brief asked for 20 queries, tests with a fixture and hand-calculated answers, CI for week-09, PERF.md, FINDINGS.md and an Explain-it for q12 and q15. None of these are finished. Only q01 to q03 exist.

## What I learnt

- A loader should reconcile: 246,395 source rows = 246,326 loaded + 69 rejected.
- An index on `resales(block_id)` turned a run of several minutes into seconds.
- PowerShell 5.1 writes a hidden BOM with `-Encoding utf8`, which breaks CSV headers and SQL files.

## Prompts

I did not keep a verbatim list of my prompts this week.
## Update: queries and findings (Thursday 10 Dec, evening)

This section replaces the "What is NOT done" list above for the queries and for FINDINGS.md.

**Done and pushed:** all 20 queries (q01 to q20) run on hdb.db, and FINDINGS.md with 5 findings.

**Who wrote what, honestly:** I did not write any of the 20 queries from the English question alone. Claude supplied the SQL, either in full (q01 to q11) or as a skeleton with 1 to 3 blanks that I filled in (q12 to q20: a column name, a number, or a keyword). I typed every query, ran it, and checked the output. I understand what the queries return, but I cannot yet rewrite two of them from the English question without help, so I would not pass that part of the review on my own.

**Deviation, q07:** the resales table does not store the street name, so q07 lists the 3 resales that matched no block (all Geylang 3-room, 2017) instead of listing unmatched streets.

**Known bug:** hdbsql.py crashes with a TypeError when a query file is empty. It should print a clean error and exit 2. Not fixed yet.