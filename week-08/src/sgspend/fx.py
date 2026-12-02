"""USD to SGD conversion with the MAS daily rate (SGD per 1 USD).

Rounding rule: the SGD amount is rounded to whole cents with ROUND_HALF_UP
(0.5 cents goes up, away from zero for refunds). Decimal is used, never float.
"""

import csv
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

MAX_LOOKBACK_DAYS = 10  # weekends and holidays: use the previous available date


def load_rates(path: str | Path) -> dict[date, Decimal]:
    """Read the rates CSV. Rows with a bad date or a bad rate are skipped."""
    rates: dict[date, Decimal] = {}
    with open(path, newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            try:
                day = date.fromisoformat(row["date"].strip())
                rate = Decimal(row["exchange_rate_usd"].strip())
            except (ValueError, InvalidOperation, KeyError, AttributeError):
                continue
            if rate.is_finite() and rate > 0:
                rates[day] = rate
    return rates


def rate_for(day: date, rates: dict[date, Decimal]) -> tuple[date, Decimal]:
    """Return (date used, rate), going back up to MAX_LOOKBACK_DAYS days."""
    for back in range(MAX_LOOKBACK_DAYS + 1):
        candidate = day - timedelta(days=back)
        if candidate in rates:
            return candidate, rates[candidate]
    raise LookupError(f"no exchange rate within {MAX_LOOKBACK_DAYS} days before {day}")


def usd_to_sgd_cents(usd_cents: int, rate: Decimal) -> int:
    """Convert USD cents to SGD cents, rounded half up."""
    sgd = Decimal(usd_cents) * rate
    return int(sgd.quantize(Decimal("1"), rounding=ROUND_HALF_UP))