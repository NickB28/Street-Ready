# Week 11: sendlah, a remittance quote and transfer API

sendlah is a fictional Singapore remittance start-up. This is its backend: you ask for a **quote**
(SGD to MYR, INR, PHP, IDR or USD), then create a **transfer** from that quote. Storage is in memory
this week. Week 12 swaps in Postgres behind the same `Repository` Protocol.

Built with FastAPI 0.168.4, Pydantic 2.14.4 and uvicorn 0.58.0 (all pinned in `requirements.txt`).

## Install and run

Windows (PowerShell):

```powershell
git clone https://github.com/NickB28/Street-Ready.git
cd Street-Ready
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r week-11/requirements.txt
cd week-11
uvicorn sendlah.app:app --reload
```

macOS / Linux:

```bash
git clone https://github.com/NickB28/Street-Ready.git
cd Street-Ready
python3 -m venv .venv
source .venv/bin/activate
pip install -r week-11/requirements.txt
cd week-11
uvicorn sendlah.app:app --reload
```

Then open <http://127.0.0.1:8000/docs> for the interactive docs. `GET /healthz` returns
`{"status":"ok"}`.

The simulated payment processor (`POST /v1/transfers/{id}/advance`) only exists when
`SENDLAH_DEV=1`; without it that route returns 404. Start the server like this to use it:

```powershell
$env:SENDLAH_DEV = "1"; uvicorn sendlah.app:app --reload
```

```bash
SENDLAH_DEV=1 uvicorn sendlah.app:app --reload
```

## Run the tests, lint and type check

From the repo root, with the venv active:

```
pytest week-11
ruff check week-11
mypy --strict week-11
```

## A full flow: quote, transfer, advance

macOS / Linux (curl). Start the server with `SENDLAH_DEV=1` to run the last step.

```bash
BASE=http://127.0.0.1:8000

QUOTE_ID=$(curl -s -X POST $BASE/v1/quotes -H "Content-Type: application/json" \
  -d '{"send_amount": "250.00", "target_currency": "MYR"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['quote_id'])")

TRANSFER_ID=$(curl -s -X POST $BASE/v1/transfers -H "Content-Type: application/json" \
  -H "Idempotency-Key: demo-1" \
  -d "{\"quote_id\": \"$QUOTE_ID\", \"recipient\": {\"name\": \"Aisyah Rahman\", \"account_number\": \"1234567890\"}}" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['transfer_id'])")

curl -s $BASE/v1/transfers/$TRANSFER_ID
curl -s -X POST "$BASE/v1/transfers/$TRANSFER_ID/advance?outcome=completed"   # CREATED -> PROCESSING
curl -s -X POST "$BASE/v1/transfers/$TRANSFER_ID/advance?outcome=completed"   # PROCESSING -> COMPLETED
```

Windows (PowerShell, `Invoke-RestMethod`):

```powershell
$base = "http://127.0.0.1:8000"

$quote = Invoke-RestMethod -Method Post -Uri "$base/v1/quotes" -ContentType "application/json" `
  -Body '{"send_amount": "250.00", "target_currency": "MYR"}'
$quote

$body = @{ quote_id = $quote.quote_id; recipient = @{ name = "Aisyah Rahman"; account_number = "1234567890" } } | ConvertTo-Json
$transfer = Invoke-RestMethod -Method Post -Uri "$base/v1/transfers" -ContentType "application/json" `
  -Headers @{ "Idempotency-Key" = "demo-1" } -Body $body
$transfer

Invoke-RestMethod -Method Post -Uri "$base/v1/transfers/$($transfer.transfer_id)/advance?outcome=completed"
Invoke-RestMethod -Method Post -Uri "$base/v1/transfers/$($transfer.transfer_id)/advance?outcome=completed"
```

Send the transfer POST a second time with the same `Idempotency-Key` and the same body: you get
the original transfer back with HTTP 200 and the header `Idempotent-Replayed: true`, and no second
transfer is created.

## Endpoints and status codes

| Method and path | Success | Errors |
|---|---|---|
| `GET /healthz` | 200 | none |
| `POST /v1/quotes` | 201 | 422 |
| `GET /v1/quotes/{id}` | 200 | 404 |
| `POST /v1/transfers` (needs `Idempotency-Key`) | 201, or 200 on a replay | 400, 404, 409, 410, 422 |
| `GET /v1/transfers/{id}` | 200 | 404 |
| `GET /v1/transfers?status=&limit=&cursor=` | 200 | 422 |
| `POST /v1/transfers/{id}/cancel` | 200 | 404, 409 |
| `POST /v1/transfers/{id}/advance?outcome=completed\|failed` (dev only) | 200 | 404, 409, 422 |

| Code | Error `code` | When |
|---|---|---|
| 400 | `IDEMPOTENCY_KEY_REQUIRED` | `POST /v1/transfers` without an `Idempotency-Key` header |
| 404 | `QUOTE_NOT_FOUND`, `TRANSFER_NOT_FOUND`, `NOT_FOUND` | Unknown id, unknown route, or `/advance` without `SENDLAH_DEV=1` |
| 405 | `METHOD_NOT_ALLOWED` | Wrong HTTP method for a route |
| 409 | `QUOTE_ALREADY_USED` | The quote already has a transfer |
| 409 | `IDEMPOTENCY_KEY_REUSED` | Same key, different request body |
| 409 | `ILLEGAL_TRANSITION` | Cancel or advance from a state that does not allow it (message names the current state) |
| 410 | `QUOTE_EXPIRED` | The quote is 60 seconds old or older |
| 422 | `VALIDATION_ERROR` | Invalid body or query (float amount, 3 decimals, out of range, bad recipient, bad `limit`) |
| 500 | `INTERNAL_ERROR` | Unexpected bug. The client never sees a stack trace |

Every error has the same shape: `{"error": {"code": "QUOTE_EXPIRED", "message": "...", "field": null}}`.

Pagination is cursor-based and newest first. The cursor points at the last transfer you saw, so a
transfer created between two page requests never makes you skip or repeat one.

## Money and rounding rules

- No floats anywhere. Amounts are `Decimal` in the code and decimal **strings** in JSON
  (`"250.00"`). A JSON number such as `250.5` is rejected with 422.
- `customer_rate` = `mid_rate` x (1 - 0.005), cut (not rounded) to 6 decimal places.
- Fee: S$3.00, waived (S$0.00) when `send_amount` is S$1,000.00 or more.
- `receive_amount` = (`send_amount` - fee) x `customer_rate`, rounded **down** to the target
  currency's minor unit: IDR has 0 decimal places, MYR, INR, PHP and USD have 2. Rounding down
  means we never pay out more than we quoted.

### Rates and where they come from

`sendlah/rates.json` holds mid rates for SGD to MYR, INR, PHP, IDR and USD, with `as_of` = 2026-12-16.
They are cross rates from the **ECB euro foreign exchange reference rates for 16 December 2026**,
as published in the Official Journal of the EU
([C/2026/6427](https://eur-lex.europa.eu/eli/C/2026/6427/oj/eng/pdf)). Each SGD rate is
(units of target per 1 EUR) / (SGD per 1 EUR). The six ECB inputs are stored in the file too.

### Worked examples

| send_amount | target | mid rate | customer rate | fee | exact receive | receive_amount |
|---|---|---|---|---|---|---|
| S$100.00 | MYR | 3.209481 | 3.193433 | S$3.00 | 97.00 x 3.193433 = 309.763001 | **309.76** |
| S$250.00 | PHP | 49.156627 | 48.910843 | S$3.00 | 247.00 x 48.910843 = 12080.978221 | **12080.97** |
| S$999.99 | INR | 70.695998 | 70.342518 | S$3.00 | 996.99 x 70.342518 = 70130.787020 | **70130.78** |
| S$1,000.00 | IDR | 14133.864028 | 14063.194707 | S$0.00 (waived) | 1000.00 x 14063.194707 = 14063194.707 | **14063194** |

The IDR row has no decimals, and rounding to nearest would give 14063195: we cut it to 14063194.

## Project layout

```
sendlah/
  models.py        request models (QuoteRequest, Recipient, TransferRequest)  [written by Nick]
  transitions.py   transfer states, the allowed-moves table and move()        [written by Nick]
  schemas.py       response models and the error envelope model
  money.py         rate, fee and rounding rules (Decimal only)
  repository.py    Repository Protocol and the in-memory implementation
  deps.py          clock, rates and repository as FastAPI dependencies
  errors.py        the one error format and its handlers
  routes.py        the /v1 routes
  app.py           create_app() and the `app` object uvicorn loads
  rates.json       mid rates, as_of date and source
  export_openapi.py  writes openapi.json
openapi.json       the committed API contract
tests/             154 tests
```

## The API contract (openapi.json)

`week-11/openapi.json` is the committed contract. A test fails if `app.openapi()` stops matching it.
After you change a route or model on purpose, regenerate it from `week-11/` and commit:

```
python -m sendlah.export_openapi
```
