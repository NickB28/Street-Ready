"""Tests that need a real Postgres: constraints, locks, restarts, query plans.

They are skipped on a laptop with no SENDLAH_DATABASE_URL. In CI, SENDLAH_REQUIRE_POSTGRES=1
turns that skip into a failure.
"""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pg_helpers import RATES, START, FakeClock, make_quote, make_transfer, transfer_body
from sendlah_pg.app import create_app
from sendlah_pg.deps import get_clock, get_rates
from sendlah_pg.models import Currency
from sendlah_pg.pg_repository import PostgresRepository
from sendlah_pg.repository import Quote, Transfer
from sendlah_pg.transitions import IllegalTransition, Status
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError


@pytest.fixture
def pg(clean_engine: Engine) -> PostgresRepository:
    return PostgresRepository(clean_engine)


def a_quote(quote_id: str = "q_1", **changes: Any) -> Quote:
    values: dict[str, Any] = {
        "id": quote_id,
        "send_amount": Decimal("250.00"),
        "target_currency": Currency.MYR,
        "mid_rate": Decimal("3.209481"),
        "customer_rate": Decimal("3.193433"),
        "fee": Decimal("3.00"),
        "receive_amount": Decimal("789.31"),
        "rates_as_of": START.date(),
        "created_at": START,
        "expires_at": START + timedelta(seconds=60),
    }
    values.update(changes)
    return Quote(**values)


def a_transfer(
    transfer_id: str = "tr_1", quote_id: str = "q_1", key: str = "key-1", **changes: Any
) -> Transfer:
    values: dict[str, Any] = {
        "id": transfer_id,
        "quote_id": quote_id,
        "recipient_name": "Aisyah Rahman",
        "account_number": "1234567890",
        "status": Status.CREATED,
        "idempotency_key": key,
        "request_hash": "h",
        "created_at": START,
        "updated_at": START,
    }
    values.update(changes)
    return Transfer(**values)


def count(engine: Engine, table: str) -> int:
    with engine.connect() as connection:
        return int(connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one())


# ---- the database enforces the rules itself -------------------------------------------------


def test_database_refuses_a_second_transfer_for_one_quote(
    pg: PostgresRepository, clean_engine: Engine
) -> None:
    pg.add_quote(a_quote())
    pg.create_transfer(a_transfer("tr_1", key="key-1"))
    with pytest.raises(IntegrityError), clean_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO transfers (id, quote_id, idempotency_key, request_hash, "
                "recipient_name, account_number, status, created_at, updated_at) VALUES "
                "('tr_2', 'q_1', 'key-2', 'h', 'A B', '123456', 'CREATED', now(), now())"
            )
        )


def test_database_refuses_a_duplicate_idempotency_key(
    pg: PostgresRepository, clean_engine: Engine
) -> None:
    pg.add_quote(a_quote("q_1"))
    pg.add_quote(a_quote("q_2"))
    pg.create_transfer(a_transfer("tr_1", "q_1", "same"))
    with pytest.raises(IntegrityError), clean_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO transfers (id, quote_id, idempotency_key, request_hash, "
                "recipient_name, account_number, status, created_at, updated_at) VALUES "
                "('tr_2', 'q_2', 'same', 'h', 'A B', '123456', 'CREATED', now(), now())"
            )
        )


def test_database_refuses_an_unknown_status(pg: PostgresRepository, clean_engine: Engine) -> None:
    pg.add_quote(a_quote())
    with pytest.raises(IntegrityError), clean_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO transfers (id, quote_id, idempotency_key, request_hash, "
                "recipient_name, account_number, status, created_at, updated_at) VALUES "
                "('tr_1', 'q_1', 'k', 'h', 'A B', '123456', 'REFUNDED', now(), now())"
            )
        )


def test_database_refuses_an_unknown_currency(clean_engine: Engine) -> None:
    with pytest.raises(IntegrityError), clean_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO quotes (id, send_amount, target_currency, mid_rate, customer_rate, "
                "fee, receive_amount, rates_as_of, created_at, expires_at) VALUES "
                "('q_x', 10, 'EUR', 1, 1, 3, 7, '2026-12-16', now(), now())"
            )
        )


def test_a_transfer_needs_a_real_quote(pg: PostgresRepository) -> None:
    with pytest.raises(IntegrityError):
        pg.create_transfer(a_transfer(quote_id="nope"))


def test_money_columns_are_numeric_and_times_are_timestamptz(clean_engine: Engine) -> None:
    with clean_engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT table_name, column_name, data_type, numeric_precision, numeric_scale "
                "FROM information_schema.columns WHERE table_schema = 'public' "
                "AND table_name IN ('quotes', 'transfers', 'transfer_events')"
            )
        ).all()
    types = {(r.table_name, r.column_name): r for r in rows}
    for column in ("send_amount", "fee", "receive_amount"):
        found = types[("quotes", column)]
        assert (found.data_type, found.numeric_precision, found.numeric_scale) == (
            "numeric",
            18,
            2,
        )
    for column in ("mid_rate", "customer_rate"):
        found = types[("quotes", column)]
        assert (found.data_type, found.numeric_precision, found.numeric_scale) == (
            "numeric",
            18,
            8,
        )
    assert not [r for r in rows if r.data_type in ("double precision", "real")]
    for key in [("quotes", "created_at"), ("transfers", "updated_at"), ("transfer_events", "at")]:
        assert types[key].data_type == "timestamp with time zone"


# ---- values survive the round trip exactly --------------------------------------------------


def test_decimal_round_trip_keeps_every_digit(pg: PostgresRepository) -> None:
    pg.add_quote(a_quote(send_amount=Decimal("0.10"), fee=Decimal("0.10")))
    found = pg.get_quote("q_1")
    assert found is not None
    assert found.send_amount == Decimal("0.10")
    assert str(found.send_amount) == "0.10"
    assert found.mid_rate == Decimal("3.209481")
    assert found.created_at == START


def test_idr_amount_with_no_decimals_round_trips(client_pg: TestClient) -> None:
    quote = make_quote(client_pg, "250.00", "IDR")
    fetched = client_pg.get(f"/v1/quotes/{quote['quote_id']}").json()
    assert fetched == quote
    assert "." not in fetched["receive_amount"]


@pytest.fixture
def client_pg(clock: FakeClock, clean_engine: Engine) -> TestClient:
    app = create_app(None)
    app.state.repository = PostgresRepository(clean_engine)
    app.dependency_overrides[get_clock] = lambda: clock
    app.dependency_overrides[get_rates] = lambda: RATES
    return TestClient(app)


# ---- idempotency and races ------------------------------------------------------------------


def test_ten_threads_with_one_key_make_exactly_one_row(
    pg: PostgresRepository, clean_engine: Engine
) -> None:
    pg.add_quote(a_quote())
    barrier = threading.Barrier(10)

    def attempt(n: int) -> tuple[str, bool]:
        barrier.wait()  # everyone starts together
        stored, created = pg.create_transfer(a_transfer(f"tr_{n}", "q_1", "same-key"))
        return stored.id, created

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(attempt, range(10)))

    assert count(clean_engine, "transfers") == 1
    assert len({transfer_id for transfer_id, _ in results}) == 1  # everyone got the same id
    assert sum(1 for _, created in results if created) == 1


def test_ten_http_posts_with_one_key_make_one_row(
    client_pg: TestClient, clean_engine: Engine
) -> None:
    quote = make_quote(client_pg)
    body = transfer_body(quote["quote_id"])

    def post(_: int) -> Any:
        return client_pg.post("/v1/transfers", json=body, headers={"Idempotency-Key": "k"})

    with ThreadPoolExecutor(max_workers=10) as pool:
        responses = list(pool.map(post, range(10)))
    assert sorted(r.status_code for r in responses) == [200] * 9 + [201]
    assert len({r.json()["transfer_id"] for r in responses}) == 1
    assert count(clean_engine, "transfers") == 1


def test_ten_threads_different_keys_one_quote_only_one_wins(
    pg: PostgresRepository, clean_engine: Engine
) -> None:
    pg.add_quote(a_quote())
    barrier = threading.Barrier(10)

    def attempt(n: int) -> str:
        barrier.wait()
        try:
            pg.create_transfer(a_transfer(f"tr_{n}", "q_1", f"key-{n}"))
        except Exception as exc:
            return type(exc).__name__
        return "ok"

    with ThreadPoolExecutor(max_workers=10) as pool:
        outcomes = list(pool.map(attempt, range(10)))
    assert outcomes.count("ok") == 1
    assert outcomes.count("QuoteAlreadyUsed") == 9
    assert count(clean_engine, "transfers") == 1


# ---- cancel, locks and the audit trail ------------------------------------------------------


def test_cancel_writes_exactly_one_event(client_pg: TestClient, clean_engine: Engine) -> None:
    transfer = make_transfer(client_pg)
    response = client_pg.post(f"/v1/transfers/{transfer['transfer_id']}/cancel")
    assert response.status_code == 200
    assert count(clean_engine, "transfer_events") == 1
    with clean_engine.connect() as connection:
        event = connection.execute(
            text("SELECT transfer_id, from_status, to_status, at FROM transfer_events")
        ).one()
    assert event.transfer_id == transfer["transfer_id"]
    assert (event.from_status, event.to_status) == ("CREATED", "CANCELLED")
    assert event.at == START


def test_refused_move_writes_no_event_and_changes_nothing(
    client_pg: TestClient, clean_engine: Engine
) -> None:
    transfer = make_transfer(client_pg)
    client_pg.post(f"/v1/transfers/{transfer['transfer_id']}/cancel")
    second = client_pg.post(f"/v1/transfers/{transfer['transfer_id']}/cancel")
    assert second.status_code == 409
    assert count(clean_engine, "transfer_events") == 1
    assert client_pg.get(f"/v1/transfers/{transfer['transfer_id']}").json()["status"] == "CANCELLED"


def test_status_and_event_commit_together_or_not_at_all(
    pg: PostgresRepository, clean_engine: Engine
) -> None:
    pg.add_quote(a_quote())
    pg.create_transfer(a_transfer())

    def blow_up(current: Status) -> Status:
        raise RuntimeError("crash in the middle")

    with pytest.raises(RuntimeError):
        pg.change_status("tr_1", blow_up, START)
    with pytest.raises(IllegalTransition):
        pg.change_status("tr_1", lambda current: Status.COMPLETED, START)
    stored = pg.get_transfer("tr_1")
    assert stored is not None and stored.status == Status.CREATED
    assert count(clean_engine, "transfer_events") == 0


def test_cancel_and_advance_at_once_never_both_win(
    pg: PostgresRepository, clean_engine: Engine
) -> None:
    """FOR UPDATE makes the second request wait, then see the NEW status and be refused."""
    pg.add_quote(a_quote())
    pg.create_transfer(a_transfer())
    barrier = threading.Barrier(2)

    def cancel() -> str:
        barrier.wait()
        try:
            pg.change_status("tr_1", lambda current: Status.CANCELLED, START)
        except IllegalTransition:
            return "refused"
        return "ok"

    def advance() -> str:
        barrier.wait()
        try:
            pg.change_status("tr_1", lambda current: Status.PROCESSING, START)
        except IllegalTransition:
            return "refused"
        return "ok"

    # CREATED -> CANCELLED and CREATED -> PROCESSING are both legal from CREATED, but once one
    # has happened the other is illegal. Exactly one may succeed, and there is exactly one event.
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.submit(cancel), pool.submit(advance)
        outcomes = sorted([first.result(), second.result()])
    assert outcomes == ["ok", "refused"]
    assert count(clean_engine, "transfer_events") == 1


def test_missing_transfer_changes_nothing(pg: PostgresRepository) -> None:
    assert pg.change_status("nope", lambda current: Status.CANCELLED, START) is None


# ---- restart, health, backend choice --------------------------------------------------------


def test_data_survives_a_restart(clean_engine: Engine, clock: FakeClock) -> None:
    url = clean_engine.url.render_as_string(hide_password=False)

    def start() -> TestClient:
        app = create_app(url)  # a brand-new app and a brand-new Engine
        app.dependency_overrides[get_clock] = lambda: clock
        app.dependency_overrides[get_rates] = lambda: RATES
        return TestClient(app)

    with start() as before:
        made = make_transfer(before, key="persist-me")
    with start() as after:  # "restarted"
        fetched = after.get(f"/v1/transfers/{made['transfer_id']}")
        assert fetched.status_code == 200
        assert fetched.json() == made
        replay = after.post(
            "/v1/transfers",
            json=transfer_body(made["quote_id"]),
            headers={"Idempotency-Key": "persist-me"},
        )
        assert replay.status_code == 200
        assert replay.json()["transfer_id"] == made["transfer_id"]


def test_app_uses_postgres_when_the_url_is_set(clean_engine: Engine) -> None:
    url = clean_engine.url.render_as_string(hide_password=False)
    with TestClient(create_app(url)) as client:
        assert isinstance(client.app.state.repository, PostgresRepository)  # type: ignore[attr-defined]
        assert client.get("/healthz").json() == {"status": "ok"}


def test_healthz_is_503_when_the_database_is_down() -> None:
    # Port 1 has no Postgres listening, so every connection attempt is refused.
    broken = create_app("postgresql+psycopg://nobody@127.0.0.1:1/none")
    with TestClient(broken) as client:
        response = client.get("/healthz")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"


# ---- keyset pagination uses the index -------------------------------------------------------


def test_the_page_query_uses_the_index_and_no_sort(clean_engine: Engine) -> None:
    pg = PostgresRepository(clean_engine)
    pg.add_quote(a_quote("q_0"))
    with clean_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO quotes SELECT 'q_' || n, send_amount, target_currency, mid_rate, "
                "customer_rate, fee, receive_amount, rates_as_of, created_at, expires_at "
                "FROM quotes, generate_series(1, 3000) AS n WHERE id = 'q_0'"
            )
        )
        connection.execute(
            text(
                "INSERT INTO transfers SELECT 'tr_' || lpad(n::text, 6, '0'), 'q_' || n, "
                "'key-' || n, 'h', 'A B', '123456', 'CREATED', "
                "TIMESTAMPTZ '2026-12-01 00:00:00+00' + n * interval '1 second', "
                "TIMESTAMPTZ '2026-12-01 00:00:00+00' + n * interval '1 second' "
                "FROM generate_series(1, 3000) AS n"
            )
        )
        connection.execute(text("ANALYZE transfers"))
    cursor = (datetime(2026, 12, 1, 0, 30, tzinfo=timezone.utc), "tr_001800")
    first_page = pg.list_transfers(None, 20, cursor)
    assert len(first_page) == 20
    assert first_page[0].created_at < cursor[0]
    with clean_engine.connect() as connection:
        plan = "\n".join(
            row[0]
            for row in connection.execute(
                text(
                    "EXPLAIN SELECT * FROM transfers "
                    "WHERE (created_at, id) < (:c, :i) ORDER BY created_at DESC, id DESC LIMIT 20"
                ),
                {"c": cursor[0], "i": cursor[1]},
            )
        )
    assert "Index Scan" in plan
    assert "Sort" not in plan
    assert "OFFSET" not in plan
