# sgair: a resilient client for Singapore real-time air data

`sgair` reads two live NEA APIs from data.gov.sg (hourly PM2.5 by region, and per-minute air temperature from about 18 weather stations). It is built to survive a flaky network: timeouts, rate limits and server errors are retried with backoff, answers are cached on disk, and every failure ends in a clean message and a documented exit code, never a traceback.

## Install and run

Clone over HTTPS, then work inside `week-10`.

**Windows (PowerShell)**

```powershell
git clone https://github.com/NickB28/Street-Ready.git
cd Street-Ready\week-10
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -q
python -m sgair pm25
```

**macOS / Linux**

```bash
git clone https://github.com/NickB28/Street-Ready.git
cd Street-Ready/week-10
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
python -m sgair pm25
```

Optional: set an API key for a higher rate limit. It is sent as the `x-api-key` header and is never printed or logged.

```powershell
$env:SGAIR_API_KEY = "your-key"      # PowerShell
```

```bash
export SGAIR_API_KEY="your-key"      # macOS / Linux
```

## Commands

| Command | What it prints |
| --- | --- |
| `python -m sgair pm25 [--date D]` | PM2.5 per region for the latest hour, or that day's peak per region |
| `python -m sgair temp --date D [--station S]` | min, max, mean and number of readings per station (names joined from metadata) |
| `python -m sgair temp --now` | the hottest and coolest station right now |

Extra flags: `--no-cache` (always ask the API) and `--verbose` (log each failed attempt to stderr).
Dates are `YYYY-MM-DD` (Singapore time) or `YYYY-MM-DDTHH:MM:SS`.

Real output (recorded on 2026-12-18):

```
$ python -m sgair pm25
PM2.5 for the latest hour (2026-12-18T07:00:00+08:00)
  north     4
  south     6
  west      6
  east      9
  central   9

$ python -m sgair temp --now
Right now (2026-12-18T07:28:00+08:00):
  hottest  Semakau Island  28
  coolest  Tengah Meteorological Station  25.4

$ python -m sgair temp --date 2099-01-01
error: date 2099-01-01 is in the future (today is 2026-12-18 in Singapore)
```

## Retry policy (`sgair/retry.py`)

| Situation | Retried? |
| --- | --- |
| Connect or read timeout | Yes |
| HTTP 429, 500, 502, 503, 504 | Yes |
| HTTP 400, 401, 403, 404 | No: retrying a wrong request cannot fix it |
| `ApiError` (API `code` is not 0) and `SchemaError` (bad JSON or missing field) | No |

- The wait before retry N is a random number between 0 and `min(8 s, 0.5 s * 2^N)` ("full jitter").
- At most 4 attempts in total, and at most 20 seconds overall.
- A `Retry-After` header is honoured, capped at 8 seconds.
- Time, sleeping and randomness are injected, so the tests run instantly.

## Cache (`sgair/cache.py`)

Answers are stored as JSON in `~/.cache/sgair` (override with `SGAIR_CACHE_DIR`).

| Request | Fresh for |
| --- | --- |
| Latest reading (no date) | 60 seconds |
| Today's date | 5 minutes |
| A past date | forever (it never changes) |

- **Stale-if-error:** if every retry fails and an old entry exists, it is shown with a warning on stderr (including its age) and the exit code is 0.
- A corrupted or half-written cache file is ignored and refetched.
- Files are written to a temp file and then renamed, so a crash cannot leave half a file.

## Pagination

A whole-day request follows `paginationToken` until it is absent. It stops with a clear error if a token repeats or after 50 pages.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | ok |
| 1 | bad input (bad date format, future date, unknown station id; the valid ids are listed) |
| 3 | upstream failure after retries, with no cache to fall back on |
| 4 | still rate-limited after retries |

## Tests

`python -m pytest -q` runs 60 tests in well under 2 seconds with zero network. Two real responses are saved in `tests/fixtures/`, and a guard in `tests/conftest.py` makes any real HTTP request fail the test.

## Known limitations

- On the free tier (6 calls per 10 seconds), a whole-day temperature request is split into many pages and can be rate-limited, so it ends with exit code 4. An API key raises the limit.
- Other network errors such as a refused connection are not retried, only timeouts and the listed status codes.