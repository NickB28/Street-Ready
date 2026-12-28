from decimal import Decimal

import pytest
from sendlah_pg.models import Currency
from sendlah_pg.money import as_text, customer_rate, fee_for, minor_unit, receive_amount


def test_fee_is_three_dollars_below_the_waiver() -> None:
    assert fee_for(Decimal("999.99")) == Decimal("3.00")


def test_fee_is_waived_at_exactly_1000() -> None:
    assert fee_for(Decimal("1000.00")) == Decimal("0.00")


def test_fee_is_waived_above_1000() -> None:
    assert fee_for(Decimal("5000.00")) == Decimal("0.00")


def test_fee_is_charged_at_the_minimum_amount() -> None:
    assert fee_for(Decimal("10.00")) == Decimal("3.00")


def test_customer_rate_takes_half_a_percent_off_the_mid_rate() -> None:
    assert customer_rate(Decimal("3.209481")) == Decimal("3.193433")


def test_customer_rate_is_cut_not_rounded() -> None:
    # 2.000001 x 0.995 = 1.990000995. Cutting gives 1.990000; rounding would give 1.990001.
    assert customer_rate(Decimal("2.000001")) == Decimal("1.990000")


@pytest.mark.parametrize("currency", [Currency.MYR, Currency.INR, Currency.PHP, Currency.USD])
def test_most_currencies_have_two_decimals(currency: Currency) -> None:
    assert minor_unit(currency) == Decimal("0.01")


def test_idr_has_no_decimals() -> None:
    assert minor_unit(Currency.IDR) == Decimal("1")


def test_receive_amount_rounds_down_to_cents() -> None:
    # (10.00 - 3.00) x 3.333333 = 23.333331 -> 23.33
    result = receive_amount(Decimal("10.00"), Decimal("3.00"), Decimal("3.333333"), Currency.MYR)
    assert result == Decimal("23.33")


def test_receive_amount_never_rounds_up() -> None:
    # 7 x 0.285714 = 1.999998 -> 1.99, not 2.00
    result = receive_amount(Decimal("10.00"), Decimal("3.00"), Decimal("0.285714"), Currency.USD)
    assert result == Decimal("1.99")


def test_idr_receive_amount_rounds_down_to_whole_rupiah() -> None:
    # 97 x 14063.123456 = 1364122.975232. Rounding would give 1364123; we cut to 1364122.
    result = receive_amount(
        Decimal("100.00"), Decimal("3.00"), Decimal("14063.123456"), Currency.IDR
    )
    assert result == Decimal("1364122")


def test_idr_result_has_no_decimal_point() -> None:
    result = receive_amount(Decimal("1000.00"), Decimal("0.00"), Decimal("14000"), Currency.IDR)
    assert as_text(result) == "14000000"


def test_as_text_never_uses_an_exponent() -> None:
    assert as_text(Decimal("1E+3")) == "1000"


def test_waived_fee_means_the_whole_amount_is_converted() -> None:
    result = receive_amount(Decimal("1000.00"), Decimal("0.00"), Decimal("3.00"), Currency.MYR)
    assert result == Decimal("3000.00")
