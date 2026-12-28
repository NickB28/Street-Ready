"""Response models. They expose public fields only, and money travels as decimal strings."""

from datetime import datetime

from pydantic import BaseModel

from sendlah_pg.models import Currency
from sendlah_pg.transitions import Status


class QuoteResponse(BaseModel):
    quote_id: str
    send_amount: str
    target_currency: Currency
    mid_rate: str
    customer_rate: str
    fee: str
    receive_amount: str
    rates_as_of: str
    expires_at: datetime


class RecipientOut(BaseModel):
    name: str
    account_last4: str


class TransferResponse(BaseModel):
    transfer_id: str
    quote_id: str
    status: Status
    recipient: RecipientOut
    send_amount: str
    target_currency: Currency
    fee: str
    receive_amount: str
    created_at: datetime
    updated_at: datetime


class TransferPage(BaseModel):
    items: list[TransferResponse]
    next_cursor: str | None


class HealthResponse(BaseModel):
    status: str


class ErrorBody(BaseModel):
    code: str
    message: str
    field: str | None


class ErrorEnvelope(BaseModel):
    error: ErrorBody
