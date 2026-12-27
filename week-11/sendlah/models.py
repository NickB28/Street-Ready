import re
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Currency(StrEnum):
    MYR = "MYR"
    INR = "INR"
    PHP = "PHP"
    IDR = "IDR"
    USD = "USD"


class QuoteRequest(BaseModel):
    send_amount: Decimal
    target_currency: Currency

    @field_validator("send_amount", mode="before")
    @classmethod
    def check_amount(cls, value: object) -> Decimal:
        if not isinstance(value, str):
            raise ValueError("amount must be a decimal string")
        if re.fullmatch(r"[0-9]+(\.[0-9]{1,2})?", value) is None:
            raise ValueError("amount must be a decimal string with at most two decimal places")
        try:
            amount = Decimal(value)
        except InvalidOperation:
            raise ValueError("not a valid amount")

        if not amount.is_finite():
            raise ValueError("amount must be finite")

        exponent = amount.as_tuple().exponent
        if isinstance(exponent, int) and exponent < -2:
            raise ValueError("amount must have at most two decimal places")

        if not Decimal("10.00") <= amount <= Decimal("5000.00"):
            raise ValueError("amount must be between 10.00 and 5000.00")

        return amount


class Recipient(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=70)
    account_number: str = Field(min_length=6, max_length=20, pattern=r"^[0-9]+$")


class TransferRequest(BaseModel):
    quote_id: str
    recipient: Recipient
