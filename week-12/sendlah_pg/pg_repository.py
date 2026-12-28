"""The Postgres implementation of Repository. Rules are enforced by the database itself."""

from collections.abc import Callable
from datetime import datetime, timezone

from sqlalchemy import Engine, func, literal, select, text, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from sendlah_pg.models import Currency
from sendlah_pg.money import CENT, RATE_PLACES, minor_unit
from sendlah_pg.orm import QuoteRow, TransferEventRow, TransferRow
from sendlah_pg.repository import Cursor, Quote, QuoteAlreadyUsed, Transfer
from sendlah_pg.transitions import Status, move

QUOTE_UNIQUE = "uq_transfers_quote_id"


def _utc(moment: datetime) -> datetime:
    """Postgres hands back timestamptz in the session's zone. We always work in UTC."""
    return moment.astimezone(timezone.utc)


def _quote_row(quote: Quote) -> QuoteRow:
    return QuoteRow(
        id=quote.id,
        send_amount=quote.send_amount,
        target_currency=quote.target_currency.value,
        mid_rate=quote.mid_rate,
        customer_rate=quote.customer_rate,
        fee=quote.fee,
        receive_amount=quote.receive_amount,
        rates_as_of=quote.rates_as_of,
        created_at=quote.created_at,
        expires_at=quote.expires_at,
    )


def _quote(row: QuoteRow) -> Quote:
    # NUMERIC(18,8) and NUMERIC(18,2) pad with zeros ('3.20948100'). Put each value back to
    # the number of places the app uses, so what comes out equals what went in.
    currency = Currency(row.target_currency)
    return Quote(
        id=row.id,
        send_amount=row.send_amount.quantize(CENT),
        target_currency=currency,
        mid_rate=row.mid_rate.quantize(RATE_PLACES),
        customer_rate=row.customer_rate.quantize(RATE_PLACES),
        fee=row.fee.quantize(CENT),
        receive_amount=row.receive_amount.quantize(minor_unit(currency)),
        rates_as_of=row.rates_as_of,
        created_at=_utc(row.created_at),
        expires_at=_utc(row.expires_at),
    )


def _transfer(row: TransferRow) -> Transfer:
    return Transfer(
        id=row.id,
        quote_id=row.quote_id,
        recipient_name=row.recipient_name,
        account_number=row.account_number,
        status=Status(row.status),
        idempotency_key=row.idempotency_key,
        request_hash=row.request_hash,
        created_at=_utc(row.created_at),
        updated_at=_utc(row.updated_at),
    )


def _violated_constraint(error: IntegrityError) -> str | None:
    diag = getattr(error.orig, "diag", None)
    name = getattr(diag, "constraint_name", None)
    return name if isinstance(name, str) else None


class PostgresRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._sessions = sessionmaker(engine, expire_on_commit=False)

    def ping(self) -> None:
        with self._engine.connect() as connection:
            connection.execute(text("SELECT 1"))

    def add_quote(self, quote: Quote) -> None:
        with self._sessions.begin() as session:
            session.add(_quote_row(quote))

    def get_quote(self, quote_id: str) -> Quote | None:
        with self._sessions() as session:
            row = session.get(QuoteRow, quote_id)
            return _quote(row) if row is not None else None

    def create_transfer(self, transfer: Transfer) -> tuple[Transfer, bool]:
        # No "SELECT, then INSERT": we just INSERT and let the UNIQUE constraints decide.
        # Two requests that race cannot both win, because Postgres lets only one of them in.
        row = TransferRow(
            id=transfer.id,
            quote_id=transfer.quote_id,
            idempotency_key=transfer.idempotency_key,
            request_hash=transfer.request_hash,
            recipient_name=transfer.recipient_name,
            account_number=transfer.account_number,
            status=transfer.status.value,
            created_at=transfer.created_at,
            updated_at=transfer.updated_at,
        )
        try:
            with self._sessions.begin() as session:
                session.add(row)
        except IntegrityError as error:
            # The loser of a race lands here. If the same key is already stored, this
            # request is a replay and gets the original transfer back.
            original = self.get_transfer_by_key(transfer.idempotency_key)
            if original is not None:
                return original, False
            if _violated_constraint(error) == QUOTE_UNIQUE:
                raise QuoteAlreadyUsed(transfer.quote_id) from error
            raise
        return transfer, True

    def get_transfer(self, transfer_id: str) -> Transfer | None:
        with self._sessions() as session:
            row = session.get(TransferRow, transfer_id)
            return _transfer(row) if row is not None else None

    def get_transfer_by_key(self, key: str) -> Transfer | None:
        with self._sessions() as session:
            row = session.execute(
                select(TransferRow).where(TransferRow.idempotency_key == key)
            ).scalar_one_or_none()
            return _transfer(row) if row is not None else None

    def change_status(
        self, transfer_id: str, choose: Callable[[Status], Status], now: datetime
    ) -> Transfer | None:
        with self._sessions.begin() as session:
            # FOR UPDATE locks this row until the transaction ends, so a cancel and an
            # advance arriving together run one after the other, never both on the same
            # old status.
            row = session.execute(
                select(TransferRow).where(TransferRow.id == transfer_id).with_for_update()
            ).scalar_one_or_none()
            if row is None:
                return None
            before = Status(row.status)
            after = move(before, choose(before))  # IllegalTransition rolls everything back
            row.status = after.value
            row.updated_at = now
            session.add(
                TransferEventRow(
                    transfer_id=row.id,
                    from_status=before.value,
                    to_status=after.value,
                    at=now,
                )
            )
            return _transfer(row)

    def list_transfers(
        self, status: Status | None, limit: int, before: Cursor | None
    ) -> list[Transfer]:
        query = select(TransferRow).order_by(TransferRow.created_at.desc(), TransferRow.id.desc())
        if status is not None:
            query = query.where(TransferRow.status == status.value)
        if before is not None:
            # Row comparison: (created_at, id) < (cursor time, cursor id). Postgres walks the
            # index straight to this point. No OFFSET, so nothing is read and thrown away.
            query = query.where(
                tuple_(TransferRow.created_at, TransferRow.id)
                < tuple_(literal(before[0]), literal(before[1]))
            )
        with self._sessions() as session:
            rows = session.execute(query.limit(limit)).scalars().all()
            return [_transfer(row) for row in rows]

    def count_transfers(self) -> int:
        with self._sessions() as session:
            return session.execute(select(func.count()).select_from(TransferRow)).scalar_one()
