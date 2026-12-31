# Street-Ready
![CI](https://github.com/NickB28/Street-Ready/actions/workflows/ci.yml/badge.svg)
Software for my portfolio

Hello, I am Nick Britto. I am learning how to code by building a real project every week for 12 months.

My goal is to build software that helps me create a strong portfolio.

# Weekly Log

| Week | Topic | Link | Status |
|------|-------|------|--------|
| 01 | Git, Python, pytest: password strength checker | [week-01](week-01/) | Done |
| 02 | Bash: file tidy and backup tool | [week-02](week-02/) | Done |
| 03 | Python: sgdfx CLI for MAS SGD/USD rates, with CI | [week-03](week-03/) | Done |
| 04 | Python: lotbook typed SGX portfolio ledger, with mypy in CI | [week-04](week-04/) | Done |
| 05 | Python: hdbsort, sorts and binary search with benchmarks | [week-05](week-05/) | Done |
| 06 | Python: sgxbook, order book from scratch data structures | [week-06](week-06/) | Done |
| 07 | Python: sshwatch, SSH brute-force report from the Loghub OpenSSH log | [week-07](week-07/) | Submitted (see NOTES for gaps) |
| 08 | Python: sgspend, packaged SQLite spending tracker (integer cents, all-or-nothing import, MAS USD rates) | [week-08](week-08/) | Submitted (see NOTES for gaps) |
| 09 | Python + SQL: hdbsql, HDB resale prices in SQLite (loader, schema, 20 queries, runner, tests, findings, perf) | [week-09](week-09/) | Submitted (see NOTES for gaps) |
| 10 | Python + HTTP: sgair, a resilient client for data.gov.sg air data (retry with full-jitter backoff, disk cache with TTL, pagination guard, CLI with exit codes, 60 zero-network tests) | [week-10](week-10/) | Submitted |
| 11 | Python + FastAPI: sendlah, a remittance quote and transfer API (Decimal money, idempotency keys, transfer state machine, one error envelope, committed OpenAPI contract, 150+ tests) | [week-11](week-11/) | Submitted late (see NOTES) |
| 12 | Python + SQLAlchemy + Alembic + Postgres: sendlah moves from memory to a real database (typed ORM, migrations with downgrade, UNIQUE and CHECK constraints in the database, row locks on cancel, audit table, keyset pagination with EXPLAIN, CI with a Postgres service) | [week-12](week-12/) | Submitted (see NOTES for gaps) |

## How to run Week 01

Windows PowerShell:

```powershell
git clone https://github.com/NickB28/Street-Ready.git
cd Street-Ready
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python week-01/pwcheck.py
pytest
```

macOS / Linux:

```bash
git clone https://github.com/NickB28/Street-Ready.git
cd Street-Ready
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 week-01/pwcheck.py
pytest
```

## How to run Week 02

See [week-02/README.md](week-02/README.md) for install steps, commands and tests.

