from decimal import Decimal, InvalidOperation
from enum import StrEnum

from pydantic import BaseModel, field_validator


class Currency(StrEnum):
    MYR = "MYR"
    INR = "INR"
    PHP = "PHP"
    IDR = "IDR"
    USD = "USD"


class QuoteRequest(BaseModel):
    send_amount: str
    target_currency: Currency

    @field_validator("send_amount", mode="before")
    @classmethod
    def check_amount(cls, value):
        if not isinstance(value, str):
            raise ValueError("amount must be a decimal string")
        try:
            amount = Decimal(value)
        except InvalidOperation:
            raise ValueError("not a valid amount")

        if not amount.is_finite():
            raise ValueError("amount must be finite")

        if amount.as_tuple().exponent < -2:
            raise ValueError("amount must have at most two decimal places")

        if not Decimal("10.00") <= amount <= Decimal("5000.00"):
            raise ValueError("amount must be between 10.00 and 5000.00")

        return value

        if not amount.is_finite():
            raise ValueError("amount must be finite")

        if amount.as_tuple().exponent < -2:
            raise ValueError("amount must have at most two decimal places")

        if not Decimal("10.00") <= amount <= Decimal("5000.00"):
            raise ValueError("amount must be between 10.00 and 5000.00")

        return value
