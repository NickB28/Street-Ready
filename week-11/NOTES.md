# Week 11 NOTES: sendlah


## Shell

PowerShell 5.1 on Windows 11, with a `.venv` virtual environment. I did not use WSL2 or Git Bash
(I will ask Cletus whether that is fine for R2).

## Submitted late

This week was due Thu 24 Dec 2026, 11:59 PM SGT. I pushed after that, so by R8 it counts as late.
I did not email Cletus before the deadline. Commits are on three days (Wed 23, Thu 24 and Fri 25 Dec), but only the earlier ones were before the deadline and Cletus counts days in SGT, so R1 is not met.

## What I learnt

I learnt that a `Protocol` defines what methods a class must provide without controlling how they are implemented. I now understand why separating storage from the API logic makes the code more flexible and allows me to replace in-memory storage with a database in Week 12 without rewriting the routes.

## What broke and how it got fixed

- A validator I pasted into `models.py` ended up in the file twice, because I pasted it in the editor
  and then added it again from PowerShell. I noticed the duplicate in a screenshot and cut the second
  copy. Both are in the git history.
- VS Code kept saying "Failed to save: the content of the file is newer" when a PowerShell command had
  changed a file while it was open in the editor. I closed the tab with "Don't Save" before running
  commands that write the file.
- `mypy --strict` rejected `amount.as_tuple().exponent < -2` because the exponent can also be the
  letters `n`, `N` or `F` (NaN and infinity). I fixed it with `isinstance(exponent, int) and ...`.
- Running the whole repo's `pytest` failed once week-11 had a `tests/__init__.py`, because week-10 also
  has a package called `tests`. Weeks 4 to 9 have no `__init__.py` in `tests/` and put the project
  folder on `sys.path` from `conftest.py`, so week-11 now does the same.
- A hand-calculated IDR expected value in a test was wrong (I had not worked out the multiplication).
  The test failed, I recomputed it with Python, and fixed the number and its comment.

## Who wrote what (honestly)

This week's rule: I write `models.py` and `transitions.py` myself. An LLM may explain, but not write them.
I used Claude (Anthropic) for this week. No other assistant was used for week-11 code.

**`sendlah/models.py`: I typed every line, but I had a lot of help.**
- Claude explained what Pydantic models, `field_validator(..., mode="before")`, `StrEnum`, `Field`
  and `ConfigDict(str_strip_whitespace=True)` do. I typed `Currency`, the `QuoteRequest` fields, the
  `try`/`except InvalidOperation` part, `Recipient` and `TransferRequest`.
- Claude suggested the first check inside the validator (`isinstance(value, str)`, so a JSON number
  is rejected), and described the three checks that follow (finite, at most 2 decimal places, within
  10.00 to 5000.00). I typed the exact conditions and messages myself, but the idea and the list of
  conditions came from Claude. This is more help than the rule intends.
- Claude told me the length limits and digit-only rule were different from what I first typed, by
  pointing at Cletus's spec. I changed the numbers and wrote the `pattern` myself.
- Claude suggested the `isinstance(exponent, int)` idea to satisfy mypy and gave me the two type-hint
  lines (`value: object` and `-> str`). Claude sorted the imports.
- Claude moved my typed code into the file with PowerShell scripts (copy and paste, no changes).

**`sendlah/transitions.py`: I typed every line.**
- Claude explained what a table of allowed moves is (using a made-up traffic-light example) and what
  the function should do (check the table, raise an error naming the current state, otherwise return the
  new state). I wrote `Status`, `ALLOWED`, `IllegalTransition` and `move`.
- Claude gave me the type-hint line `def move(current: Status, target: Status) -> Status:`.

**Everything else was written by Claude, not by me:** `schemas.py`, `money.py`, `repository.py`,
`deps.py`, `errors.py`, `routes.py`, `app.py`, `rates.json`, `export_openapi.py`, `openapi.json`, all
files in `tests/` (154 tests), `README.md`, the CI step and the Weekly Log row. Claude also found
the ECB rates source on the web. R6 says I must be able to explain what I commit line by line, so I
need to read through these files and be honest if there is a part I cannot explain yet.

Choices Claude made that the spec did not spell out (I should be able to say why):
- `receive_amount` is (send - fee) x customer rate, so the fee comes off before converting.
- The customer rate is cut (not rounded) to 6 decimal places.
- `/advance` from CREATED goes to PROCESSING and ignores `outcome`; `outcome` only matters from PROCESSING.
- The list cursor is a base64 wrapper around the transfer's sequence number.
- A transfer response shows only the last 4 digits of the account number.
- A quote counts as expired at exactly 60 seconds (`now >= expires_at`).
- The stretch "stale rates" 503 is NOT done: the rates are dated 16 Dec, so it would reject every quote.
  The stretch "20 simultaneous requests" IS done, as a test against a real uvicorn server.

## R6 check from the Week 11 review

Why does `check_amount` use `mode="before"`, and what would Pydantic v2 do with `250.5` on a `str` field if that validator were removed?

Using `mode="before"` lets the validator check the original input before Pydantic converts it, so formats like `"1e3"` and `"1_000"` can be rejected. It also allows my validator to reject `250.5` with my own error message. Without the validator, Pydantic v2 rejects `250.5` on a `str` field with the error `Input should be a valid string (string_type)`.

## Explain-it (no LLM)


### (a) What goes wrong in a payments API without idempotency keys? Use my sgair retry loop as the example.

My sgair retry loop resends requests after timeouts, connection errors, or temporary server failures, which is risky for a POST that moves money because it could pay twice, whereas a GET only retrieves information without changing anything. If the first payment worked but the reply was lost, the retry could pay Aisyah another S$250. She would receive S$500 instead of S$250. The server checks the Idempotency-Key, recognises that the payment has already been processed and returns the original result without paying again. This is safe for the customer because they are only charged once, even if the same request is sent multiple times.

### (b) Why must money never be a float, and why does receive_amount round down?

1. Money must never be a float because floats can introduce small precision errors, leading to incorrect financial calculations. We use Decimal instead.
2. receive_amount rounds down because we must never promise or pay more than the calculated amount. Otherwise, Sendlah would lose money on every transfer where it overpays.

### (c) When does this API return 400, 404, 409, 410 or 422, and why does each code fit?

* 400: The Idempotency-Key is missing, making the transfer request incomplete.
* 404: The quote, transfer or route cannot be found, or `/advance` is disabled, because the requested resource is unavailable.
* 409: A key is reused with different data, a quote is already used, or a status change is invalid, because the request conflicts with the system's existing state.
* 410: The quote has expired because it was valid once but is no longer usable.
* 422: Invalid amounts, currencies or missing required fields are rejected before the route runs because the input fails validation.
