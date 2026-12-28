"""Things routes depend on. Tests replace them with app.dependency_overrides."""

import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends, Request

from sendlah_pg.models import Currency
from sendlah_pg.repository import Repository

RATES_FILE = Path(__file__).with_name("rates.json")

Clock = Callable[[], datetime]


@dataclass(frozen=True)
class Rates:
    as_of: date
    source: str
    mids: dict[Currency, Decimal]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def get_clock() -> Clock:
    return utc_now


@lru_cache
def load_rates() -> Rates:
    data = json.loads(RATES_FILE.read_text(encoding="utf-8"))
    mids = {Currency(code): Decimal(text) for code, text in data["rates"].items()}
    return Rates(as_of=date.fromisoformat(data["as_of"]), source=data["source"], mids=mids)


def get_rates() -> Rates:
    return load_rates()


def get_repository(request: Request) -> Repository:
    repository: Repository = request.app.state.repository
    return repository


def dev_mode_enabled() -> bool:
    return os.environ.get("SENDLAH_DEV") == "1"


ClockDep = Annotated[Clock, Depends(get_clock)]
RatesDep = Annotated[Rates, Depends(get_rates)]
RepoDep = Annotated[Repository, Depends(get_repository)]
DevDep = Annotated[bool, Depends(dev_mode_enabled)]
