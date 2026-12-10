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