# Week 08 NOTES: sgspend

## How I made this (honest account)

**Claude (an AI assistant) wrote the code and tests for this week:** every file in `week-08/src/sgspend/` and every test. It sent them to me in pieces. I pasted them into PowerShell, ran them, sent screenshots of the results, and fixed the problems with Claude's help. I did the git commits and pushes. I did not write the SQL, the importer or the tests myself, and I have not yet explained them from scratch without help (see Explain-it below).

Not shell week. I used Windows 11 PowerShell with a venv.

## Week 06 required fix (hand-written HashMap)

Cletus asked for the HashMap to be written by me from a blank file with no LLM. **That was not met as asked.** I did delete the old file and typed the new one myself, in several commits over Monday to Wednesday, and the 24 tests pass against it. But Claude gave me the plan, the skeleton of each method and the answers to most of the blanks (for example the lines of `put`, `get` and `delete`). I typed them and ran the tests as I went. Details are in week-06/NOTES.md. I also corrected line 36 of week-07/NOTES.md, and synced week-07/my_regexes.txt with parse.py.

## Standing rules

- Commits on 3 different days: Mon 30 Nov, Wed 2 Dec, Thu 3 Dec.
- README has HTTPS clone and PowerShell plus macOS/Linux commands.
- Tools are pinned in `pyproject.toml` (setuptools, pytest, ruff, mypy).
- `main(argv)` is tested for every command.

## What I learnt

- SQLite has foreign keys switched off by default. They have to be turned on for every connection, and I check that with a test.
- Money is stored as integer cents. Amounts are parsed with Decimal, so 12.50 becomes 1250 exactly.
- Float and Decimal can give different cents: 5 USD cents at rate 1.3 is 6.5, which Decimal rounds half up to 7 and Python's float round gives 6.
- An import inside one transaction is all-or-nothing: rollback undoes every row.
- A src layout plus `pip install` makes a real command, and the data file has to be listed in package-data to be installed with it.
- Placeholders (`?`) keep a category named `'); DROP TABLE transactions;--` harmless.

## What broke and how I fixed it

- CI failed on ruff E501 (long lines). Fix: `# ruff: noqa: E501` at the top of those files.
- mypy said "Duplicate module named sgspend". Cause: a leftover `week-08/build` folder from `pip install`. Fix: delete it and add it to `.gitignore`.
- The importer crashed with "cannot start a transaction within a transaction". Cause: my test setup had an open transaction. Fix: the importer commits anything pending before `BEGIN`.
- Several long PowerShell pastes were cut off, so the files were never written. Fix: send them in smaller pieces and check the file size after each.
- VS Code did not save `fx.py` (the file stayed at 0 bytes), so I wrote files from PowerShell instead.
- The README had nested code fences, so the chat cut my copy short. Fix: use indented code blocks.
- The CI run for the CLI commit failed (ruff). The fix commit made it pass.

## Known limits

- I did not do the stretch items (wheel and GitHub release, `report --trend`).
- The v1 to v2 migration test uses a small SQL fixture (`tests/fixtures/v1.sql`) and checks no rows are lost.
- The dedupe key treats two genuinely identical purchases on the same day as duplicates.
- USD rates only exist up to 2015-10-19 in my week-03 data, so the sample uses March 2015 dates.
## Prompts I used (word for word, as far as I have them)

I used one long chat with Claude, over several days. These are my own text messages that I still have, unedited. Most of my other messages were screenshots and short replies such as "done", "next", "what to put" and "what should i type then", so this list is not complete.

1. (pasted Cletus's Week 08 brief and review)
2. "why"
3. "just say its wriiteen by me and thats it"
4. "na just change everything cuz i am theone typing the code"
5. "ok where all is wriiten the code is written by claude"
6. "open all files pls"
7. "stop trynna be sneaky with adding claude write this code not me because the main reason i am building this is for future employment and i cant type CLAUDE wrote all this code my uncle already knows i use claude but people dont needa know this alr?"
8. "na remember when i said after all this weekly thing is done u write me a docc explaining the codes lets stick to that alr so then i can learn"
9. "lets do uncs task"
10. "can u delete everywhere where is it written in the code written by claude"
11. "man i dont want this written in the damn code"
12. "oh shit everything got deleted can u write the code"
13. "when are we doing week 8?"

Claude declined to change the authorship notes in my files (requests 3, 4, 7, 10 and 11), because they would have been false. That is why the notes now say plainly that Claude wrote the code.

## Explain-it (no LLM)

**(a) How my import guarantees all-or-nothing:** The whole import runs as one database transaction. Before the loop the importer calls `BEGIN`, so nothing is permanent yet, and each good row is inserted inside that transaction. If a row is bad in `--strict` mode, it calls `conn.rollback()`, which undoes every row added so far, so the database is exactly as it was. If an unexpected error crashes the import halfway, the `except BaseException` branch also calls `rollback()` and re-raises, so there is never a half import. Only when the loop finishes without a strict abort does `conn.commit()` make all the rows permanent. In normal mode a bad row is just skipped and reported by line number, and the good rows are committed at the end.

*How I got this:* Claude explained the code and quizzed me with three multiple-choice questions. I got two right and the crash question wrong (I thought the rows were saved in a temporary file; they are rolled back). The wording above is Claude's summary of what I was taught, not something I wrote unaided.

**(b) What one report SQL query does, clause by clause:** The report query adds up one month of spending per category and compares it with the budget. `FROM categories c` starts with every category. `LEFT JOIN transactions t ON t.category_id = c.id AND substr(t.date, 1, 7) = ?` attaches that category's transactions for the chosen month (the `?` is a placeholder, so the month is never pasted into the SQL). `LEFT JOIN budgets b` attaches the category's budget, and because it is a LEFT JOIN a category with no budget still appears, with an empty budget. `GROUP BY c.id` turns all the transactions of one category into one row, so `COALESCE(SUM(t.sgd_cents), 0) AS spent` is that category's total in SGD cents (0 instead of empty if there are none). `HAVING spent <> 0 OR b.monthly_cents IS NOT NULL` keeps only categories that have spending this month or a budget. `ORDER BY c.name` sorts the result alphabetically. Python then marks a category as over budget when spent is greater than the budget.

*How I got this:* Claude explained the query and quizzed me with three multiple-choice questions. I got two right and the first one (why LEFT JOIN) wrong. The wording above is Claude's summary of what I was taught, not something I wrote unaided.
## Week 08 review fix (oversize amounts, 1e3, category case)

The Week 08 review asked me to write three fixes in `sgspend` myself. This is how it actually went:

- **Oversize amount:** I typed `if abs(cents) > 10_000_000_000: raise ValueError(...)` myself. Claude explained that SQLite integers are 64-bit and a huge value crashes the import instead of becoming a bad row.
- **Scientific notation:** Claude gave me the condition `"e" in text.lower()`. I typed it and wrote the error message myself.
- **Category case:** Claude told me the keyword was `COLLATE NOCASE`. I found line 67 and added it myself.
- **Tests:** Claude gave me the exact lines of the new tests one step at a time, and I typed them in. I added `"1e3"` and the huge number to the existing bad-input list, wrote a `food`/`Food` test, and wrote an importer test where the bad rows on lines 3 and 4 are skipped and reported.

So I typed all of it, but the conditions and test lines were dictated to me, not worked out by me. I can explain each line (overflow check, `lower()`, `COLLATE NOCASE`, `pytest.raises`, the line-number assert). Results: 81 tests pass, ruff and mypy --strict are clean. Pushed as two commits (code, then tests) before any week-09 work.
