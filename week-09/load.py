"""Load the HDB resale CSVs into SQLite."""

from __future__ import annotations

import re


def parse_storey(text: str) -> tuple[int, int]:
    """'10 TO 12' -> (10, 12)."""
    m = re.fullmatch(r"\s*(\d+)\s+TO\s+(\d+)\s*", text)
    if not m:
        raise ValueError(f"bad storey range: {text!r}")
    return int(m.group(1)), int(m.group(2))


def parse_lease_months(text: str) -> int:
    """'61 years 04 months' -> 736; '61 years' -> 732."""
    m = re.fullmatch(r"\s*(\d+)\s+years?(?:\s+(\d+)\s+months?)?\s*", text)
    if not m:
        raise ValueError(f"bad lease: {text!r}")
    return int(m.group(1)) * 12 + int(m.group(2) or 0)
