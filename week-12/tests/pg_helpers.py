from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sendlah_pg.deps import Rates
from sendlah_pg.models import Currency

START = datetime(2026, 12, 16, 9, 0, 0, tzinfo=timezone.utc)

RATES = Rates(
    as_of=date(2026, 12, 16),
    source="test rates",
    mids={
        Currency.MYR: Decimal("3.209481"),
        Currency.INR: Decimal("70.695998"),
        Currency.PHP: Decimal("49.156627"),
        Currency.IDR: Decimal("14133.864028"),
        Currency.USD: Decimal("0.767642"),
    },
)


class FakeClock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


def make_quote(client: TestClient, amount: str = "250.00", currency: str = "MYR") -> dict[str, Any]:
    response = client.post("/v1/quotes", json={"send_amount": amount, "target_currency": currency})
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def transfer_body(quote_id: str, name: str = "Aisyah Rahman") -> dict[str, Any]:
    return {"quote_id": quote_id, "recipient": {"name": name, "account_number": "1234567890"}}


def make_transfer(
    client: TestClient, key: str = "key-1", amount: str = "250.00", currency: str = "MYR"
) -> dict[str, Any]:
    quote = make_quote(client, amount, currency)
    response = client.post(
        "/v1/transfers",
        json=transfer_body(quote["quote_id"]),
        headers={"Idempotency-Key": key},
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body
