"""Money rules for sendlah. Everything here is Decimal, never float."""

from decimal import ROUND_DOWN, Decimal

from sendlah_pg.models import Currency

MARGIN = Decimal("0.005")
FEE = Decimal("3.00")
FEE_WAIVED_FROM = Decimal("1000.00")

RATE_PLACES = Decimal("0.000001")
CENT = Decimal("0.01")
WHOLE = Decimal("1")


def minor_unit(currency: Currency) -> Decimal:
    """The smallest amount we can pay out: IDR has no decimals, the others have two."""
    if currency == Currency.IDR:
        return WHOLE
    return CENT


def customer_rate(mid_rate: Decimal) -> Decimal:
    """Mid rate minus our 0.5% margin, cut (not rounded) to 6 decimal places."""
    return (mid_rate * (Decimal("1") - MARGIN)).quantize(RATE_PLACES, rounding=ROUND_DOWN)


def fee_for(send_amount: Decimal) -> Decimal:
    """S$3.00, waived when the customer sends S$1,000.00 or more."""
    if send_amount >= FEE_WAIVED_FROM:
        return Decimal("0.00")
    return FEE


def receive_amount(
    send_amount: Decimal, fee: Decimal, rate: Decimal, currency: Currency
) -> Decimal:
    """(send - fee) x customer rate, rounded DOWN so we never pay out more than quoted."""
    return ((send_amount - fee) * rate).quantize(minor_unit(currency), rounding=ROUND_DOWN)


def as_text(value: Decimal) -> str:
    """Plain decimal text for JSON, with no exponent: '3.00', '1250000'."""
    return format(value, "f")
