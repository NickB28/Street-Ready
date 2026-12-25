"""Storage behind a Protocol. Week 12 swaps InMemoryRepository for Postgres."""

import threading
from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol

from sendlah.models import Currency
from sendlah.transitions import Status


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
    seq: int  # set by the repository; grows with every new transfer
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

    def update_transfer(self, transfer: Transfer) -> None: ...

    def list_transfers(
        self, status: Status | None, limit: int, before_seq: int | None
    ) -> list[Transfer]:
        """Newest first. Only transfers with seq < before_seq when it is given."""
        ...

    def count_transfers(self) -> int: ...


class InMemoryRepository:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._quotes: dict[str, Quote] = {}
        self._transfers: dict[str, Transfer] = {}
        self._by_key: dict[str, str] = {}
        self._by_quote: dict[str, str] = {}
        self._next_seq = 1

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
            stored = replace(transfer, seq=self._next_seq)
            self._next_seq += 1
            self._transfers[stored.id] = stored
            self._by_key[stored.idempotency_key] = stored.id
            self._by_quote[stored.quote_id] = stored.id
            return stored, True

    def get_transfer(self, transfer_id: str) -> Transfer | None:
        with self._lock:
            return self._transfers.get(transfer_id)

    def get_transfer_by_key(self, key: str) -> Transfer | None:
        with self._lock:
            transfer_id = self._by_key.get(key)
            if transfer_id is None:
                return None
            return self._transfers[transfer_id]

    def update_transfer(self, transfer: Transfer) -> None:
        with self._lock:
            self._transfers[transfer.id] = transfer

    def list_transfers(
        self, status: Status | None, limit: int, before_seq: int | None
    ) -> list[Transfer]:
        with self._lock:
            newest_first = sorted(self._transfers.values(), key=lambda t: t.seq, reverse=True)
        found: list[Transfer] = []
        for transfer in newest_first:
            if before_seq is not None and transfer.seq >= before_seq:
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
