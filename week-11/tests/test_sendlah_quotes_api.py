from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sendlah_helpers import FakeClock, make_quote


def test_quote_is_created_with_201_and_all_fields(client: TestClient) -> None:
    response = client.post("/v1/quotes", json={"send_amount": "250.00", "target_currency": "MYR"})
    assert response.status_code == 201
    assert set(response.json()) == {
        "quote_id",
        "send_amount",
        "target_currency",
        "mid_rate",
        "customer_rate",
        "fee",
        "receive_amount",
        "rates_as_of",
        "expires_at",
    }


def test_quote_numbers_for_250_myr(client: TestClient) -> None:
    quote = make_quote(client, "250.00", "MYR")
    assert quote["mid_rate"] == "3.209481"
    assert quote["customer_rate"] == "3.193433"
    assert quote["fee"] == "3.00"
    assert quote["receive_amount"] == "788.77"  # 247.00 x 3.193433 = 788.7730 -> 788.77


def test_fee_is_charged_at_999_99(client: TestClient) -> None:
    assert make_quote(client, "999.99", "MYR")["fee"] == "3.00"


def test_fee_is_waived_at_exactly_1000(client: TestClient) -> None:
    quote = make_quote(client, "1000.00", "MYR")
    assert quote["fee"] == "0.00"
    assert quote["receive_amount"] == "3193.43"  # 1000.00 x 3.193433 = 3193.433 -> 3193.43


def test_idr_quote_has_no_decimals_and_rounds_down(client: TestClient) -> None:
    quote = make_quote(client, "1000.00", "IDR")
    assert quote["customer_rate"] == "14063.194707"
    # 1000.00 x 14063.194707 = 14063194.707. Rounding would give ...195; we cut to ...194.
    assert quote["receive_amount"] == "14063194"


def test_other_currencies_quote_with_two_decimals(client: TestClient) -> None:
    for currency in ["INR", "PHP", "USD"]:
        receive = make_quote(client, "100.00", currency)["receive_amount"]
        assert len(receive.split(".")[1]) == 2


def test_quote_expires_sixty_seconds_after_it_is_made(client: TestClient, clock: FakeClock) -> None:
    quote = make_quote(client)
    expires = datetime.fromisoformat(quote["expires_at"])
    assert (expires - clock.now).total_seconds() == 60


def test_quote_carries_the_rates_date(client: TestClient) -> None:
    assert make_quote(client)["rates_as_of"] == "2026-12-16"


def test_quote_can_be_fetched_again(client: TestClient) -> None:
    quote = make_quote(client)
    response = client.get(f"/v1/quotes/{quote['quote_id']}")
    assert response.status_code == 200
    assert response.json() == quote


def test_unknown_quote_is_404(client: TestClient) -> None:
    response = client.get("/v1/quotes/q_missing")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "QUOTE_NOT_FOUND"


def test_float_body_is_rejected_with_422(client: TestClient) -> None:
    response = client.post("/v1/quotes", json={"send_amount": 250.5, "target_currency": "MYR"})
    assert response.status_code == 422
    assert response.json()["error"]["field"] == "send_amount"


def test_three_decimal_places_are_rejected_with_422(client: TestClient) -> None:
    response = client.post("/v1/quotes", json={"send_amount": "10.001", "target_currency": "MYR"})
    assert response.status_code == 422


@pytest.mark.parametrize(
    ("amount", "status"), [("9.99", 422), ("10.00", 201), ("5000.00", 201), ("5000.01", 422)]
)
def test_amount_bounds(client: TestClient, amount: str, status: int) -> None:
    response = client.post("/v1/quotes", json={"send_amount": amount, "target_currency": "MYR"})
    assert response.status_code == status


def test_unknown_currency_is_422(client: TestClient) -> None:
    response = client.post("/v1/quotes", json={"send_amount": "100.00", "target_currency": "EUR"})
    assert response.status_code == 422
    assert response.json()["error"]["field"] == "target_currency"


def test_missing_fields_are_422(client: TestClient) -> None:
    assert client.post("/v1/quotes", json={}).status_code == 422


def test_broken_json_is_422_in_the_normal_envelope(client: TestClient) -> None:
    response = client.post(
        "/v1/quotes", content="{not json", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422
    assert set(response.json()["error"]) == {"code", "message", "field"}
