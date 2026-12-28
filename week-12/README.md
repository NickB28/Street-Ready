# Week 12: sendlah on Postgres (SQLAlchemy + Alembic)

Same API as Week 11 (quotes and transfers, idempotency keys, state machine, one error envelope),
but the data now lives in **Postgres**. The routes did not change. They talk to a `Repository`
Protocol, and there are now two implementations:

- `InMemoryRepository`: used when `SENDLAH_DATABASE_URL` is **not** set (Week 11 behaviour).
- `PostgresRepository`: used when `SENDLAH_DATABASE_URL` **is** set.

Pinned: FastAPI 0.168.4, SQLAlchemy 2.0.59, Alembic 1.20.1, psycopg 3.3.11 (see `requirements.txt`).
The Python package is `sendlah_pg` (so it does not clash with Week 11's `sendlah` in repo-wide pytest).

## 1. Get a Postgres

Pick one. You only need a database URL at the end.

**Windows, official installer.** Download from <https://www.postgresql.org/download/windows/>,
install, remember the password you choose for the `postgres` user, then in PowerShell:

```powershell
psql -U postgres -c "CREATE DATABASE sendlah"
```

**Hosted, no install (Neon free tier).** Create a project at <https://neon.tech>, copy the
connection string it shows.

**macOS (Homebrew) / Linux (apt).**

```bash
brew install postgresql@17 && brew services start postgresql@17    # macOS
sudo apt install postgresql && sudo systemctl start postgresql     # Linux
createdb sendlah
```

## 2. Install

Windows (PowerShell):

```powershell
git clone https://github.com/NickB28/Street-Ready.git
cd Street-Ready
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r week-12/requirements.txt
cd week-12
```

macOS / Linux:

```bash
git clone https://github.com/NickB28/Street-Ready.git
cd Street-Ready
python3 -m venv .venv
source .venv/bin/activate
pip install -r week-12/requirements.txt
cd week-12
```

## 3. Point the app at the database

The URL is read **only** from the environment variable `SENDLAH_DATABASE_URL`. It is never written
in a file in this repo. Use your own password in place of `YOUR_PASSWORD`.

Windows (PowerShell, this window only):

```powershell
$env:SENDLAH_DATABASE_URL = "postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/sendlah"
```

macOS / Linux:

```bash
export SENDLAH_DATABASE_URL="postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/sendlah"
```

(`postgresql://...` also works. It is switched to the psycopg 3 driver for you. If your password
has characters like `@` or `/`, URL-encode them.)

## 4. Create the tables (Alembic)

Run these from the `week-12` folder:

```text
alembic upgrade head          # create / update the tables
alembic current               # which migration is the database on?
alembic history               # list of migrations
alembic downgrade -1          # undo the latest migration (data in it is lost)
alembic downgrade base        # undo everything
alembic check                 # fails if models.py and the migrations disagree
alembic revision --autogenerate -m "message"   # draft a new migration, then READ IT and fix it
```

Migrations: `0001` quotes and transfers, `0002` the `transfer_events` audit table.

## 5. Run the server

```text
uvicorn sendlah_pg.app:app --reload
```

Open <http://127.0.0.1:8000/docs>. `GET /healthz` returns `{"status":"ok"}` and, on Postgres,
really asks the database (it is `503 DATABASE_UNAVAILABLE` if the database is down).
To use the simulated payment processor, set `SENDLAH_DEV=1` first (`$env:SENDLAH_DEV = "1"` or
`export SENDLAH_DEV=1`).

### A full flow against Postgres (PowerShell)

```powershell
$quote = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/v1/quotes -ContentType "application/json" -Body '{"send_amount":"250.00","target_currency":"MYR"}'
$body = @{ quote_id = $quote.quote_id; recipient = @{ name = "Aisyah Rahman"; account_number = "1234567890" } } | ConvertTo-Json
$transfer = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/v1/transfers -ContentType "application/json" -Headers @{ "Idempotency-Key" = "demo-1" } -Body $body
$transfer
# stop the server (Ctrl+C), start it again, then:
Invoke-RestMethod -Uri "http://127.0.0.1:8000/v1/transfers/$($transfer.transfer_id)"   # still there
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/v1/transfers/$($transfer.transfer_id)/cancel"
```

### The same flow with curl (macOS / Linux)

```bash
curl -s -X POST localhost:8000/v1/quotes -H 'Content-Type: application/json' \
  -d '{"send_amount":"250.00","target_currency":"MYR"}'
curl -s -X POST localhost:8000/v1/transfers -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-1' \
  -d '{"quote_id":"<quote_id from above>","recipient":{"name":"Aisyah Rahman","account_number":"1234567890"}}'
curl -s localhost:8000/v1/transfers?limit=20
```

## 6. Tests

```text
pytest week-12                 # from the repo root
```

- Without `SENDLAH_DATABASE_URL`, the in-memory tests run and the Postgres ones are **skipped**
  (you will see `skipped` in the summary).
- With `SENDLAH_DATABASE_URL` set to a database that has been migrated (step 4), **every** test runs
  against both backends. The tests **empty the three tables first**, so use a throwaway database,
  never one with data you care about.
- In CI, `SENDLAH_REQUIRE_POSTGRES=1` is set, so a missing database is a failure, and a
  separate check fails the build if any Week 12 test was skipped.

What the Postgres tests cover: the database itself refuses a second transfer for one quote, a
duplicate idempotency key, an unknown status and an unknown currency; `Decimal("0.10")` and IDR
amounts come back identical; data survives a restart; cancel writes exactly one `transfer_events`
row, and a refused cancel writes none; ten threads with the same `Idempotency-Key` make exactly one
row and all get the same transfer id; and the page query uses the index with no sort.

## 7. Layout

```text
week-12/
  sendlah_pg/           orm.py (tables), db.py (engine), pg_repository.py, repository.py (Protocol
                        + in-memory), routes.py, app.py, money.py, models.py, transitions.py ...
  migrations/           env.py (reads SENDLAH_DATABASE_URL) and versions/0001, 0002
  tests/                parametrised over both backends, plus test_pg_postgres_only.py
  PERF.md               EXPLAIN output for keyset pagination
  openapi.json          committed API contract (a test fails if it drifts)
  NOTES.md              what I learnt, what broke, who wrote what
```

## 8. How the rules are enforced

| Rule | Where it lives |
|------|----------------|
| One transfer per quote | `UNIQUE (transfers.quote_id)` in the database |
| One transfer per Idempotency-Key | `UNIQUE (transfers.idempotency_key)` in the database |
| Only five statuses | `CHECK` constraint on `transfers.status` (and on `transfer_events`) |
| Money is exact | `NUMERIC(18,2)` amounts, `NUMERIC(18,8)` rates, `Decimal` in Python, no floats |
| Times are unambiguous | `timestamptz`, handled as UTC |
| Cancel vs advance race | `SELECT ... FOR UPDATE` on the transfer row, then `move()` |
| Every status change is recorded | a `transfer_events` row in the same transaction |
