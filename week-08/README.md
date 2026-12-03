# Week 08: sgspend

A packaged SQLite tracker for a Singapore student's money: a bank account, a PayLah wallet and a USD card, with monthly budgets per category. Money is stored as integer cents, imports are all-or-nothing, and USD rows are converted with the MAS daily rate.

## Who wrote what

Claude (an AI assistant) wrote the code and tests in this folder, working with me step by step. I ran everything, fixed the problems we hit, and pushed it. NOTES.md says exactly how, and lists my prompts.

## Install

Windows (PowerShell):

    git clone https://github.com/NickB28/Street-Ready.git
    cd Street-Ready
    python -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install ./week-08
    sgspend --help

macOS / Linux:

    git clone https://github.com/NickB28/Street-Ready.git
    cd Street-Ready
    python3 -m venv .venv
    source .venv/bin/activate
    pip install ./week-08
    sgspend --help

`sgspend` works from any directory once installed. For development use `pip install -e "./week-08[dev]"`.

## Database path

Order: `--db FILE`, then the `SGSPEND_DB` environment variable, then `~/.sgspend/sgspend.db`. The MAS rates come from `--rates`, then `SGSPEND_RATES`, then the file bundled in the package.
## Commands

    sgspend account add Bank SGD            (also: PayLah SGD, USDCard USD)
    sgspend add --date 2015-03-02 --account Bank --category Food --amount 4.50 --description kopi
    sgspend import week-08/data/sample_statement.csv [--strict]
    sgspend list [--month 2015-03] [--category Food] [--account Bank]
    sgspend budget set Food 100
    sgspend report 2015-03 [--format text|json]
    sgspend export out.csv

## Statement CSV format

Header `date,account,category,amount,currency,description`. Date is `YYYY-MM-DD`. Amount has at most 2 decimals (refunds are negative). Currency is `SGD`, `USD`, or empty to use the account's currency.

- **Dedupe key:** account + date + amount + currency + description. A row with the same key is a duplicate and is skipped, so importing the same file again adds 0 rows.
- **Normal mode:** bad rows are skipped and reported by line number.
- **`--strict`:** any bad row cancels the whole import and the database is left exactly as it was.
- The whole import is one database transaction, so a crash halfway never leaves a half import.

The sample `week-08/data/sample_statement.csv` has 60 rows: 3 duplicates, 3 bad rows (bad date, unknown account, non-numeric amount) and 2 USD rows (one on a Saturday).

## USD conversion

A USD row keeps its original amount and currency, plus an SGD amount in cents. The rate is the MAS daily rate (SGD per 1 USD) from my week-03 data. On weekends and holidays the previous available date is used (up to 10 days back). The maths uses `Decimal`, rounded to whole cents with ROUND_HALF_UP. Example where float and Decimal differ: 5 USD cents at 1.3 is exactly 6.5 SGD cents, which Decimal rounds to 7 and Python's float `round(5 * 1.3)` gives 6 (it rounds halves to even). This is tested.
## Schema

    accounts                 categories              budgets
      id PK                    id PK                   category_id PK -> categories.id
      name UNIQUE, not blank   name UNIQUE, not blank  monthly_cents INTEGER >= 0
      currency SGD|USD

    transactions
      id PK
      account_id  -> accounts.id
      category_id -> categories.id
      date TEXT 'YYYY-MM-DD'
      amount_cents INTEGER      (original currency)
      currency SGD|USD
      sgd_cents INTEGER         (converted)
      description TEXT
      note TEXT                 (added by migration v2)
      UNIQUE (account_id, date, amount_cents, currency, description)

    schema_version(version)    v1 = tables above, v2 = adds transactions.note

Foreign keys are switched on for every connection (SQLite has them off by default) and tested. All queries use `?` placeholders.

## Real output

    $ sgspend import week-08/data/sample_statement.csv
    line 21: bad date '2015-13-45'
    line 43: unknown account 'Savings'
    line 58: not a number: 'abc'
    added 54, duplicates 3, errors 3

    $ sgspend budget set Food 100
    $ sgspend report 2015-03
    Report for 2015-03 (SGD)
      Bills               44.90  / no budget
      Entertainment       63.83  / no budget
      Food               122.20  / 100.00  OVER BUDGET
      Groceries          125.45  / no budget
      Shopping           117.63  / no budget
      Transport           33.30  / no budget

## Tests and checks

    pip install -e "./week-08[dev]"
    pytest
    ruff check .
    mypy --strict week-08

70+ tests in `week-08/tests`, all using temporary databases. They cover `main(argv)` for every command, import idempotency and rollback (including a simulated crash), the v1 to v2 migration (from `tests/fixtures/v1.sql`), foreign keys, CHECK constraints, and a category named `'); DROP TABLE transactions;--` that is stored and listed back unharmed.