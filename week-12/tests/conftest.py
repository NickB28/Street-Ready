import os
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pg_helpers import RATES, FakeClock  # noqa: E402
from sendlah_pg.app import create_app  # noqa: E402
from sendlah_pg.db import database_url_from_env, make_engine  # noqa: E402
from sendlah_pg.deps import get_clock, get_rates  # noqa: E402
from sendlah_pg.pg_repository import PostgresRepository  # noqa: E402
from sendlah_pg.repository import InMemoryRepository, Repository  # noqa: E402
from sqlalchemy import Engine, text  # noqa: E402

# In CI this is set, so a missing database is a FAILURE there and not a quiet skip.
REQUIRE_POSTGRES = os.environ.get("SENDLAH_REQUIRE_POSTGRES") == "1"


@pytest.fixture(autouse=True)
def dev_mode_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SENDLAH_DEV", raising=False)


def _database_url_or_skip() -> str:
    url = database_url_from_env()
    if url is None:
        if REQUIRE_POSTGRES:
            pytest.fail("SENDLAH_REQUIRE_POSTGRES=1 but SENDLAH_DATABASE_URL is not set")
        pytest.skip("SENDLAH_DATABASE_URL is not set, so Postgres tests are skipped")
    return url


@pytest.fixture(scope="session")
def pg_engine() -> Iterator[Engine]:
    engine = make_engine(_database_url_or_skip())
    yield engine
    engine.dispose()


@pytest.fixture
def clean_engine(pg_engine: Engine) -> Engine:
    """The Postgres engine with all three tables emptied before the test."""
    with pg_engine.begin() as connection:
        connection.execute(
            text("TRUNCATE transfer_events, transfers, quotes RESTART IDENTITY CASCADE")
        )
    return pg_engine


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture(params=["memory", "postgres"])
def repo(request: pytest.FixtureRequest) -> Repository:
    """Every test that asks for `repo` or `client` runs once on each backend."""
    if request.param == "memory":
        return InMemoryRepository()
    return PostgresRepository(request.getfixturevalue("clean_engine"))


@pytest.fixture
def client(clock: FakeClock, repo: Repository) -> Iterator[TestClient]:
    app = create_app(None)
    app.state.repository = repo
    app.dependency_overrides[get_clock] = lambda: clock
    app.dependency_overrides[get_rates] = lambda: RATES
    with TestClient(app) as test_client:
        yield test_client
