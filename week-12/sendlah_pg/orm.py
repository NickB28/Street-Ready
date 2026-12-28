"""Database tables (SQLAlchemy 2.0 typed style).

The database itself enforces the rules that must never break:
UNIQUE(transfers.quote_id), UNIQUE(transfers.idempotency_key), CHECKs on status and
currency, NUMERIC money columns and timestamptz timestamps. There is no float column.
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    MetaData,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from sendlah_pg.models import Currency
from sendlah_pg.transitions import Status

# Fixed names for every constraint, so migrations and models agree on them.
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def _in_list(column: str, values: list[str]) -> str:
    quoted = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({quoted})"


STATUSES = [status.value for status in Status]
CURRENCIES = [currency.value for currency in Currency]


class QuoteRow(Base):
    __tablename__ = "quotes"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    send_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    target_currency: Mapped[str] = mapped_column(String(3))
    mid_rate: Mapped[Decimal] = mapped_column(Numeric(18, 8))
    customer_rate: Mapped[Decimal] = mapped_column(Numeric(18, 8))
    fee: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    receive_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    rates_as_of: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(_in_list("target_currency", CURRENCIES), name="currency_valid"),
    )


class TransferRow(Base):
    __tablename__ = "transfers"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    quote_id: Mapped[str] = mapped_column(ForeignKey("quotes.id"))
    idempotency_key: Mapped[str] = mapped_column(String(255))
    request_hash: Mapped[str] = mapped_column(String(64))
    recipient_name: Mapped[str] = mapped_column(String(70))
    account_number: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("quote_id"),
        UniqueConstraint("idempotency_key"),
        CheckConstraint(_in_list("status", STATUSES), name="status_valid"),
    )


# Serves "newest first" keyset pagination on (created_at, id), with or without a status filter.
Index("ix_transfers_created_at_id", TransferRow.created_at.desc(), TransferRow.id.desc())
Index(
    "ix_transfers_status_created_at_id",
    TransferRow.status,
    TransferRow.created_at.desc(),
    TransferRow.id.desc(),
)


class TransferEventRow(Base):
    """One row per status change of a transfer (the audit trail)."""

    __tablename__ = "transfer_events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    transfer_id: Mapped[str] = mapped_column(ForeignKey("transfers.id"))
    from_status: Mapped[str] = mapped_column(String(16))
    to_status: Mapped[str] = mapped_column(String(16))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(_in_list("from_status", STATUSES), name="from_status_valid"),
        CheckConstraint(_in_list("to_status", STATUSES), name="to_status_valid"),
    )


Index("ix_transfer_events_transfer_id", TransferEventRow.transfer_id)
