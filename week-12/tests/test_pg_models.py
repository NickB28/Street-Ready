from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError
from sendlah_pg.models import Currency, QuoteRequest, Recipient, TransferRequest


def quote(amount: Any, currency: Any = "MYR") -> QuoteRequest:
    return QuoteRequest(send_amount=amount, target_currency=currency)


@pytest.mark.parametrize("amount", ["10.00", "10", "250.5", "5000.00", "999.99", "1000.00"])
def test_good_amounts_are_accepted(amount: str) -> None:
    assert quote(amount).send_amount == Decimal(amount)


@pytest.mark.parametrize("amount", [250.5, 250, 100.0])
def test_numbers_are_rejected_because_floats_are_not_money(amount: Any) -> None:
    with pytest.raises(ValidationError):
        quote(amount)


@pytest.mark.parametrize("amount", ["10.001", "250.123", "99.999"])
def test_three_decimal_places_are_rejected(amount: str) -> None:
    with pytest.raises(ValidationError):
        quote(amount)


@pytest.mark.parametrize("amount", ["9.99", "0", "-10.00", "5000.01", "100000"])
def test_amounts_outside_the_bounds_are_rejected(amount: str) -> None:
    with pytest.raises(ValidationError):
        quote(amount)


@pytest.mark.parametrize("amount", ["abc", "", "NaN", "Infinity", "-Infinity", "12,50"])
def test_text_that_is_not_an_amount_is_rejected(amount: str) -> None:
    with pytest.raises(ValidationError):
        quote(amount)


def test_unknown_currency_is_rejected() -> None:
    with pytest.raises(ValidationError):
        quote("100.00", "EUR")


def test_known_currencies_are_accepted() -> None:
    assert {c.value for c in Currency} == {"MYR", "INR", "PHP", "IDR", "USD"}


def test_recipient_name_is_trimmed() -> None:
    assert Recipient(name="  Ann Lee  ", account_number="123456").name == "Ann Lee"


@pytest.mark.parametrize("name", ["A", " A ", "x" * 71, ""])
def test_recipient_name_length_is_checked_after_trimming(name: str) -> None:
    with pytest.raises(ValidationError):
        Recipient(name=name, account_number="123456")


def test_recipient_name_may_be_70_characters() -> None:
    assert Recipient(name="x" * 70, account_number="123456").name == "x" * 70


@pytest.mark.parametrize("number", ["12345", "1" * 21, "12345a", "12 345 6", "", "-123456"])
def test_bad_account_numbers_are_rejected(number: str) -> None:
    with pytest.raises(ValidationError):
        Recipient(name="Ann Lee", account_number=number)


@pytest.mark.parametrize("number", ["123456", "1" * 20])
def test_account_numbers_of_6_and_20_digits_are_accepted(number: str) -> None:
    assert Recipient(name="Ann Lee", account_number=number).account_number == number


def test_transfer_request_needs_a_valid_recipient() -> None:
    with pytest.raises(ValidationError):
        TransferRequest(quote_id="q1", recipient={"name": "A", "account_number": "123456"})  # type: ignore[arg-type]


def test_the_model_holds_a_decimal_not_text() -> None:
    parsed = quote("250.50").send_amount
    assert isinstance(parsed, Decimal)
    assert parsed == Decimal("250.50")


@pytest.mark.parametrize(
    "amount", ["1e3", "1E3", "1_000", " 100 ", "+100", "100.", ".5", "1,000.00", "１００", "١٠٠"]
)
def test_only_plain_digits_with_optional_decimals_are_accepted(amount: str) -> None:
    with pytest.raises(ValidationError):
        quote(amount)
