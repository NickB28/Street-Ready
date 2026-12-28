"""All /v1 routes. They stay thin: rules live in money.py, transitions.py and the repository."""

import base64
import binascii
import hashlib
import json
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any

from fastapi import APIRouter, Body, Header, Query, Response

from sendlah_pg.deps import ClockDep, DevDep, RatesDep, RepoDep
from sendlah_pg.errors import ApiError
from sendlah_pg.models import QuoteRequest, TransferRequest
from sendlah_pg.money import as_text, customer_rate, fee_for, receive_amount
from sendlah_pg.repository import Cursor, Quote, QuoteAlreadyUsed, Repository, Transfer
from sendlah_pg.schemas import (
    ErrorEnvelope,
    QuoteResponse,
    RecipientOut,
    TransferPage,
    TransferResponse,
)
from sendlah_pg.transitions import IllegalTransition, Status

router = APIRouter(prefix="/v1")

QUOTE_LIFETIME_SECONDS = 60

DESCRIPTIONS = {
    400: "Missing or unusable request header (for example no Idempotency-Key).",
    404: "The quote or transfer does not exist.",
    409: "The request conflicts with the current state.",
    410: "The quote has expired.",
    422: "The request body or query parameters are invalid.",
}


def errors(*codes: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorEnvelope, "description": DESCRIPTIONS[code]} for code in codes}


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def two_places(value: Decimal) -> str:
    return as_text(value.quantize(Decimal("0.01")))


def quote_response(quote: Quote) -> QuoteResponse:
    return QuoteResponse(
        quote_id=quote.id,
        send_amount=two_places(quote.send_amount),
        target_currency=quote.target_currency,
        mid_rate=as_text(quote.mid_rate),
        customer_rate=as_text(quote.customer_rate),
        fee=two_places(quote.fee),
        receive_amount=as_text(quote.receive_amount),
        rates_as_of=quote.rates_as_of.isoformat(),
        expires_at=quote.expires_at,
    )


def transfer_response(transfer: Transfer, repo: Repository) -> TransferResponse:
    quote = repo.get_quote(transfer.quote_id)
    if quote is None:  # cannot happen: a transfer is only created from a stored quote
        raise ApiError(500, "INTERNAL_ERROR", "Something went wrong on our side.")
    return TransferResponse(
        transfer_id=transfer.id,
        quote_id=transfer.quote_id,
        status=transfer.status,
        recipient=RecipientOut(
            name=transfer.recipient_name, account_last4=transfer.account_number[-4:]
        ),
        send_amount=two_places(quote.send_amount),
        target_currency=quote.target_currency,
        fee=two_places(quote.fee),
        receive_amount=as_text(quote.receive_amount),
        created_at=transfer.created_at,
        updated_at=transfer.updated_at,
    )


def fingerprint(body: TransferRequest) -> str:
    """Same body in, same fingerprint out. Used to tell a replay from a clash."""
    canonical = json.dumps(body.model_dump(mode="json"), sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


def encode_cursor(created_at: datetime, transfer_id: str) -> str:
    raw = f"{created_at.isoformat()}|{transfer_id}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def decode_cursor(cursor: str) -> Cursor:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        moment, transfer_id = raw.split("|", 1)
        created_at = datetime.fromisoformat(moment)
        if created_at.tzinfo is None:
            raise ValueError("no timezone")
        return created_at, transfer_id
    except (ValueError, binascii.Error) as exc:
        raise ApiError(422, "VALIDATION_ERROR", "cursor is not valid", "cursor") from exc


def find_transfer(repo: Repository, transfer_id: str) -> Transfer:
    transfer = repo.get_transfer(transfer_id)
    if transfer is None:
        raise ApiError(404, "TRANSFER_NOT_FOUND", "No transfer with that id.")
    return transfer


def change_status(
    repo: Repository, transfer_id: str, choose: Callable[[Status], Status], now: datetime
) -> Transfer:
    """Every status change goes through transitions.move(), inside the repository's step."""
    try:
        updated = repo.change_status(transfer_id, choose, now)
    except IllegalTransition as exc:
        raise ApiError(409, "ILLEGAL_TRANSITION", str(exc)) from exc
    if updated is None:
        raise ApiError(404, "TRANSFER_NOT_FOUND", "No transfer with that id.")
    return updated


@router.post(
    "/quotes",
    tags=["Quotes"],
    summary="Create a quote",
    response_model=QuoteResponse,
    status_code=201,
    responses=errors(422),
)
def create_quote(
    body: Annotated[
        QuoteRequest,
        Body(examples=[{"send_amount": "250.00", "target_currency": "MYR"}]),
    ],
    clock: ClockDep,
    rates: RatesDep,
    repo: RepoDep,
) -> QuoteResponse:
    now = clock()
    send_amount = Decimal(body.send_amount)
    mid_rate = rates.mids[body.target_currency]
    rate = customer_rate(mid_rate)
    fee = fee_for(send_amount)
    quote = Quote(
        id=new_id("q"),
        send_amount=send_amount,
        target_currency=body.target_currency,
        mid_rate=mid_rate,
        customer_rate=rate,
        fee=fee,
        receive_amount=receive_amount(send_amount, fee, rate, body.target_currency),
        rates_as_of=rates.as_of,
        created_at=now,
        expires_at=now + timedelta(seconds=QUOTE_LIFETIME_SECONDS),
    )
    repo.add_quote(quote)
    return quote_response(quote)


@router.get(
    "/quotes/{quote_id}",
    tags=["Quotes"],
    summary="Get a quote",
    response_model=QuoteResponse,
    responses=errors(404),
)
def get_quote(quote_id: str, repo: RepoDep) -> QuoteResponse:
    quote = repo.get_quote(quote_id)
    if quote is None:
        raise ApiError(404, "QUOTE_NOT_FOUND", "No quote with that id.")
    return quote_response(quote)


@router.post(
    "/transfers",
    tags=["Transfers"],
    summary="Create a transfer from a quote",
    description=(
        "Needs an Idempotency-Key header. Sending the same key with the same body again "
        "returns the original transfer (HTTP 200, header Idempotent-Replayed: true) "
        "instead of creating a second one."
    ),
    response_model=TransferResponse,
    status_code=201,
    responses=errors(400, 404, 409, 410, 422),
)
def create_transfer(
    body: Annotated[
        TransferRequest,
        Body(
            examples=[
                {
                    "quote_id": "q_0123456789abcdef0123456789abcdef",
                    "recipient": {"name": "Aisyah Rahman", "account_number": "1234567890"},
                }
            ]
        ),
    ],
    response: Response,
    clock: ClockDep,
    repo: RepoDep,
    idempotency_key: Annotated[str | None, Header()] = None,
) -> TransferResponse:
    if idempotency_key is None or not idempotency_key.strip():
        raise ApiError(
            400,
            "IDEMPOTENCY_KEY_REQUIRED",
            "Send an Idempotency-Key header with a unique value for this transfer.",
            "Idempotency-Key",
        )
    key = idempotency_key.strip()
    request_hash = fingerprint(body)

    def replay(original: Transfer) -> TransferResponse:
        if original.request_hash != request_hash:
            raise ApiError(
                409,
                "IDEMPOTENCY_KEY_REUSED",
                "This Idempotency-Key was already used with a different request body.",
                "Idempotency-Key",
            )
        response.status_code = 200
        response.headers["Idempotent-Replayed"] = "true"
        return transfer_response(original, repo)

    original = repo.get_transfer_by_key(key)
    if original is not None:
        return replay(original)

    now = clock()
    quote = repo.get_quote(body.quote_id)
    if quote is None:
        raise ApiError(404, "QUOTE_NOT_FOUND", "No quote with that id.", "quote_id")
    if now >= quote.expires_at:
        raise ApiError(
            410, "QUOTE_EXPIRED", "This quote has expired. Ask for a new one.", "quote_id"
        )

    candidate = Transfer(
        id=new_id("tr"),
        quote_id=quote.id,
        recipient_name=body.recipient.name,
        account_number=body.recipient.account_number,
        status=Status.CREATED,
        idempotency_key=key,
        request_hash=request_hash,
        created_at=now,
        updated_at=now,
    )
    try:
        stored, created = repo.create_transfer(candidate)
    except QuoteAlreadyUsed as exc:
        raise ApiError(
            409, "QUOTE_ALREADY_USED", "This quote already has a transfer.", "quote_id"
        ) from exc
    if not created:  # another request with the same key won the race
        return replay(stored)
    return transfer_response(stored, repo)


@router.get(
    "/transfers/{transfer_id}",
    tags=["Transfers"],
    summary="Get a transfer",
    response_model=TransferResponse,
    responses=errors(404),
)
def get_transfer(transfer_id: str, repo: RepoDep) -> TransferResponse:
    return transfer_response(find_transfer(repo, transfer_id), repo)


@router.get(
    "/transfers",
    tags=["Transfers"],
    summary="List transfers, newest first",
    response_model=TransferPage,
    responses=errors(422),
)
def list_transfers(
    repo: RepoDep,
    status: Annotated[Status | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: Annotated[str | None, Query()] = None,
) -> TransferPage:
    before = decode_cursor(cursor) if cursor is not None else None
    found = repo.list_transfers(status, limit + 1, before)
    page = found[:limit]
    has_more = len(found) > limit
    return TransferPage(
        items=[transfer_response(t, repo) for t in page],
        next_cursor=encode_cursor(page[-1].created_at, page[-1].id) if has_more else None,
    )


@router.post(
    "/transfers/{transfer_id}/cancel",
    tags=["Transfers"],
    summary="Cancel a transfer (only while it is CREATED)",
    response_model=TransferResponse,
    responses=errors(404, 409),
)
def cancel_transfer(transfer_id: str, clock: ClockDep, repo: RepoDep) -> TransferResponse:
    updated = change_status(repo, transfer_id, lambda current: Status.CANCELLED, clock())
    return transfer_response(updated, repo)


class Outcome(StrEnum):
    completed = "completed"
    failed = "failed"


@router.post(
    "/transfers/{transfer_id}/advance",
    tags=["Dev"],
    summary="Simulated processor (only when SENDLAH_DEV=1)",
    description=(
        "CREATED moves to PROCESSING. PROCESSING moves to COMPLETED or FAILED, "
        "depending on outcome. Returns 404 unless the server runs with SENDLAH_DEV=1."
    ),
    response_model=TransferResponse,
    responses=errors(404, 409, 422),
)
def advance_transfer(
    transfer_id: str,
    clock: ClockDep,
    repo: RepoDep,
    dev: DevDep,
    outcome: Annotated[Outcome, Query()] = Outcome.completed,
) -> TransferResponse:
    if not dev:
        raise ApiError(404, "NOT_FOUND", "Not Found")

    def choose(current: Status) -> Status:
        if current == Status.CREATED:
            return Status.PROCESSING
        return Status.COMPLETED if outcome == Outcome.completed else Status.FAILED

    updated = change_status(repo, transfer_id, choose, clock())
    return transfer_response(updated, repo)
