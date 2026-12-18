# Week 10 NOTES: sgair

## Shell
I used PowerShell 5.1 on Windows 11 for all commands.

## Who wrote what, honestly
- `retry.py`: I typed it myself in VS Code, but not unaided. Claude explained the idea, gave me a step-by-step plan and blanks to fill in, and supplied some of the lines. The `try`/`except`, `backoff_delay`, `is_retryable` and `retry_after` were mostly mine. Cletus's rule was that I write this file myself, so I am saying plainly that this part had real help from Claude.
- `client.py`, `cache.py`, `cli.py` and the tests: Claude (an AI) supplied most of this code. I ran everything, checked the output, and fixed what broke.
- The README and the CI changes: written with Claude's help.
- My prompts are in `prompts.txt` and in my Claude chat history.

## What broke
- CI failed at first because the root `requirements.txt` was missing httpx and respx, and ruff wanted import order and line length fixed.
- A whole-day temperature request gets HTTP 429 on the free tier. The CLI exits with code 4 and a clean message.

## Explain-it 1: why full jitter beats plain exponential backoff with 1,000 clients
If all 1,000 clients wait exactly 1 second and then exactly 2 seconds, they will retry at the same time and could overload the server again. Random waiting spreads the requests out, reducing the pressure on the server.

## Explain-it 2: why a 404 must not be retried
A  404 means the requested resource was not found. Retrying the same request is unlikely to fix the problem and wastes time and server resources