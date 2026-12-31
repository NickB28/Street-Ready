# Week 12 NOTES

## Who wrote what (R6)

Week 12 has no "write it yourself" rule, so I used Claude (Anthropic's AI assistant) to build the
code and I used it for the whole week's code. Claude wrote and ran these in its own workspace,
against a real Postgres 16: `orm.py`, `db.py`, `pg_repository.py`, the `Repository` Protocol
change in `repository.py`, `app.py`, the route changes in `routes.py`, the two Alembic migrations,
`migrations/env.py`, all the tests, `PERF.md`, the README and the CI file.
`models.py`, `transitions.py` and the money rules are my Week 11 code (copied, not rewritten).
The Explain-its below are written by me with no help from an LLM.

I had a second AI chat open earlier in the programme, which is why other assistants are
mentioned in `prompts.txt` where they were used.

Can I explain each file line by line (R6)? Being honest, on 31 Dec:

- `pg_repository.py`: I can.
- `orm.py`: not yet.
- The two migrations (`0001`, `0002`): not yet.
- The tests: not yet.

I should not have to rely on code I cannot explain. These are the files I have not learned yet, and I will study them after this submission.

## What I did NOT do

- `PERF.md` numbers were produced by Claude in its own workspace (Postgres 16.16), not on my laptop.
- Locally I run the in-memory tests only unless I have set up a Postgres. The Postgres tests ran
  in Claude's workspace and run in CI against a `postgres:17` service container.

I did not install or run Postgres on my own computer this week. I ran the tests locally without a database (the Postgres tests were skipped), and the Postgres tests ran only in Claude's workspace and in GitHub CI, where they passed.

## What I corrected after `alembic revision --autogenerate`

Autogenerate gave a first draft. I (with Claude) changed it by hand:

1. **Split it in two.** Autogenerate put every table in one file. Migration 0001 is `quotes` and
   `transfers`, and 0002 is only `transfer_events`, because the task asks for the audit table as a
   second migration.
2. **Named every constraint** with `op.f(...)` and a naming convention in `orm.py`, so the names
   in the database (`uq_transfers_quote_id`, `ck_transfers_status_valid` ...) are the same
   everywhere and the code can recognise `uq_transfers_quote_id` when a duplicate quote is
   rejected.
3. **Wrote the status list once** (`STATUSES`) inside each migration, so the CHECK is readable.
4. **Removed the generated comments and the typing imports** and gave the files readable names
   (`0001_initial_schema.py`, `0002_transfer_events.py`). Revision ids are `0001` and `0002`.
5. **Checked `downgrade()` by running it.** Autogenerate drops indexes and tables in the right
   order, but I still ran upgrade, downgrade base, upgrade and `alembic check` to be sure
   (CI does this on every push).
6. **Left the database URL out of `alembic.ini`.** `migrations/env.py` reads
   `SENDLAH_DATABASE_URL` and stops with a clear message if it is missing.

## Things that broke

- **First connection to Postgres crashed with a bytes/str error.** Claude's test database had the
  wrong text encoding (SQL_ASCII), so the driver returned bytes. Recreating it as UTF8 fixed it.
  `pip install sqlalchemy` also gives 2.1 now, but the task says SQLAlchemy 2.0, so I pinned
  `sqlalchemy==2.0.59`.
- **`3.209481` came back as `3.20948100`.** `NUMERIC(18,8)` pads with zeros, so a quote read from
  the database was not equal to the quote that was written. The repository now puts each value
  back to the number of decimal places the app uses (6 for rates, 2 for amounts, 0 for IDR).
  Test: `test_quote_can_be_fetched_again[postgres]` and `test_idr_amount_with_no_decimals...`.
- **Pagination tests failed on Postgres' ordering.** The old tests made many transfers at the same
  fake-clock instant, so "newest first" was undefined. The helper now advances the clock one
  millisecond between transfers, like real traffic. Ties are broken by `id`.
- **Week 11's `seq` counter is gone.** The in-memory repository used a private counter for the
  cursor. The cursor is now `(created_at, id)` for both backends, so both behave the same.

## What I learnt

This week, I learnt that enforcing rules in the database is more reliable than relying only on Python code, especially when multiple requests happen at the same time. Python checks can fail because two requests may read the same data before either updates it. Database constraints and row locks prevent duplicate records and conflicting updates. I also learnt that Python is important for handling database errors and returning appropriate responses. Using both together helps maintain data integrity and makes the application more reliable.

## Explain-its (my own words, no LLM)

### (a) Why a UNIQUE constraint beats SELECT-then-INSERT for idempotency keys

Use the 10-thread test (`test_ten_threads_with_one_key_make_exactly_one_row`) in your answer.

A UNIQUE constraint is safer because the database prevents duplicate keys from being inserted, even when multiple requests arrive at the same time. If 10 requests check whether the key exists before inserting, they could all find that it does not exist and attempt to insert it. This is called a race condition. With a UNIQUE constraint, only one request can successfully insert the key, and the others will be prevented from creating duplicates.

### (b) What `SELECT ... FOR UPDATE` prevents on cancel, compared to just reading the status then updating

Think about a cancel and an advance arriving at the same moment
(`test_cancel_and_advance_at_once_never_both_win`).

`SELECT ... FOR UPDATE` locks the selected row so that only one request can modify it at a time. Without the lock, both the cancel and advance requests could read the status as CREATED and attempt conflicting updates. With the lock, the second request must wait until the first transaction finishes. It then reads the updated status and checks whether its requested transition is still allowed, preventing conflicting or invalid state changes.

### (c) Why money is NUMERIC and not double precision

A UNIQUE constraint is safer because the database prevents duplicate keys from being inserted, even when multiple requests arrive at the same time. If 10 requests check whether the key exists before inserting, they could all find that it does not exist and attempt to insert it. This is called a race condition. With a UNIQUE constraint, only one request can successfully insert the key, and the others will be prevented from creating duplicates.

### (d) What `downgrade()` does, and why it is almost never run in production

`SELECT ... FOR UPDATE` locks the selected row so that only one request can modify it at a time. Without the lock, both the cancel and advance requests could read the status as CREATED and attempt conflicting updates. With the lock, the second request must wait until the first transaction finishes. It then reads the updated status and checks whether its requested transition is still allowed, preventing conflicting or invalid state changes.

Function explained: `create_transfer` in `pg_repository.py`.

This code attempts to insert a new transfer into the database. If a UNIQUE constraint is violated, it catches the `IntegrityError` and checks whether a transfer with the same idempotency key already exists. If it does, it returns the original transfer with `False`, preventing duplicates. If the quote has already been used, it raises `QuoteAlreadyUsed`. If the insertion succeeds, it returns the new transfer with `True`.

Line by line, the rest: the first lines build the row. It holds the transfer's data, including its ID, quote ID and idempotency key. `with self._sessions.begin() as session:` means the transaction is automatically committed if the block finishes successfully, or rolled back if an error occurs. The bare `raise` at the end runs when the error is not handled by either of the previous conditions, and it re-raises the original error.## R6: one thing I can explain line by line

This week, I learnt that enforcing rules in the database is more reliable than relying only on Python code, especially when multiple requests happen at the same time. Python checks can fail because two requests may read the same data before either updates it. Database constraints and row locks prevent duplicate records and conflicting updates. I also learnt that Python is important for handling database errors and returning appropriate responses. Using both together helps maintain data integrity and makes the application more reliable.

## Submission and rules

- R1 (commits on 3+ different days): NOT MET. In Singapore time I committed on Tue 29 Dec and Thu 31 Dec. I made no commit on Wed 30 Dec, so I have only 2 days. I did not fake or change any commit dates.
- R2 (shell): I use Windows PowerShell 5.1, not WSL2 or Git Bash. I asked Cletus about this.
- R3 README: `week-12/README.md` has HTTPS clone plus PowerShell and macOS/Linux commands.
- R4 pins: `sqlalchemy==2.0.59`, `alembic==1.20.1`, `psycopg[binary]==3.3.11` are in
  `week-12/requirements.txt` and the root `requirements.txt`.
- R5 entry point: `test_the_uvicorn_entry_point_object_answers_healthz` and
  `test_uvicorn_starts_and_healthz_is_200`; with `SENDLAH_DATABASE_URL` set they run against Postgres.
- R9: root README Weekly Log has a row for Week 12.
