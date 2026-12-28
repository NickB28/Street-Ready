"""Storage behind a Protocol. The routes only know this Protocol, never a database."""

import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol

from sendlah_pg.models import Currency
from sendlah_pg.transitions import Status, move

# Keyset cursor: the (created_at, id) of the last transfer on the previous page.
Cursor = tuple[datetime, str]


@dataclass(frozen=True)
class Quote:
    id: str
    send_amount: Decimal
    target_currency: Currency
    mid_rate: Decimal
    customer_rate: Decimal
    fee: Decimal
    receive_amount: Decimal
    rates_as_of: date
    created_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class Transfer:
    id: str
    quote_id: str
    recipient_name: str
    account_number: str
    status: Status
    idempotency_key: str
    request_hash: str
    created_at: datetime
    updated_at: datetime


class QuoteAlreadyUsed(Exception):
    pass


class Repository(Protocol):
    def ping(self) -> None:
        """Raise if the storage cannot be reached."""
        ...

    def add_quote(self, quote: Quote) -> None: ...

    def get_quote(self, quote_id: str) -> Quote | None: ...

    def create_transfer(self, transfer: Transfer) -> tuple[Transfer, bool]:
        """Insert atomically. Returns (transfer, created).

        If the idempotency key already exists, nothing is inserted and the original
        transfer comes back with created=False. If another transfer already uses the
        quote, raises QuoteAlreadyUsed.
        """
        ...

    def get_transfer(self, transfer_id: str) -> Transfer | None: ...

    def get_transfer_by_key(self, key: str) -> Transfer | None: ...

    def change_status(
        self, transfer_id: str, choose: Callable[[Status], Status], now: datetime
    ) -> Transfer | None:
        """Move a transfer to the status chosen from its current one, as one step.

        Returns None if there is no such transfer. Raises IllegalTransition (and changes
        nothing) if the move is not allowed. Every successful move records an event.
        """
        ...

    def list_transfers(
        self, status: Status | None, limit: int, before: Cursor | None
    ) -> list[Transfer]:
        """Newest first by (created_at, id). Only transfers older than `before` if given."""
        ...

    def count_transfers(self) -> int: ...


class InMemoryRepository:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._quotes: dict[str, Quote] = {}
        self._transfers: dict[str, Transfer] = {}
        self._by_key: dict[str, str] = {}
        self._by_quote: dict[str, str] = {}
        self.events: list[tuple[str, Status, Status, datetime]] = []

    def ping(self) -> None:
        return None

    def add_quote(self, quote: Quote) -> None:
        with self._lock:
            self._quotes[quote.id] = quote

    def get_quote(self, quote_id: str) -> Quote | None:
        with self._lock:
            return self._quotes.get(quote_id)

    def create_transfer(self, transfer: Transfer) -> tuple[Transfer, bool]:
        # One lock around the check AND the insert. Without it, two requests with the
        # same key could both pass the check and both insert.
        with self._lock:
            existing_id = self._by_key.get(transfer.idempotency_key)
            if existing_id is not None:
                return self._transfers[existing_id], False
            if transfer.quote_id in self._by_quote:
                raise QuoteAlreadyUsed(transfer.quote_id)
            self._transfers[transfer.id] = transfer
            self._by_key[transfer.idempotency_key] = transfer.id
            self._by_quote[transfer.quote_id] = transfer.id
            return transfer, True

    def get_transfer(self, transfer_id: str) -> Transfer | None:
        with self._lock:
            return self._transfers.get(transfer_id)

    def get_transfer_by_key(self, key: str) -> Transfer | None:
        with self._lock:
            transfer_id = self._by_key.get(key)
            if transfer_id is None:
                return None
            return self._transfers[transfer_id]

    def change_status(
        self, transfer_id: str, choose: Callable[[Status], Status], now: datetime
    ) -> Transfer | None:
        with self._lock:
            transfer = self._transfers.get(transfer_id)
            if transfer is None:
                return None
            target = move(transfer.status, choose(transfer.status))
            updated = replace(transfer, status=target, updated_at=now)
            self._transfers[transfer_id] = updated
            self.events.append((transfer_id, transfer.status, target, now))
            return updated

    def list_transfers(
        self, status: Status | None, limit: int, before: Cursor | None
    ) -> list[Transfer]:
        with self._lock:
            everything = list(self._transfers.values())
        everything.sort(key=lambda t: (t.created_at, t.id), reverse=True)
        found: list[Transfer] = []
        for transfer in everything:
            if before is not None and (transfer.created_at, transfer.id) >= before:
                continue
            if status is not None and transfer.status != status:
                continue
            found.append(transfer)
            if len(found) == limit:
                break
        return found

    def count_transfers(self) -> int:
        with self._lock:
            return len(self._transfers)
