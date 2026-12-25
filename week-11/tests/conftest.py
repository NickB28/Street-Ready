import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sendlah.app import create_app  # noqa: E402
from sendlah.deps import get_clock, get_rates  # noqa: E402
from sendlah.repository import InMemoryRepository  # noqa: E402
from sendlah_helpers import RATES, FakeClock  # noqa: E402


@pytest.fixture(autouse=True)
def dev_mode_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SENDLAH_DEV", raising=False)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def repo() -> InMemoryRepository:
    return InMemoryRepository()


@pytest.fixture
def client(clock: FakeClock, repo: InMemoryRepository) -> Iterator[TestClient]:
    app = create_app()
    app.state.repository = repo
    app.dependency_overrides[get_clock] = lambda: clock
    app.dependency_overrides[get_rates] = lambda: RATES
    with TestClient(app) as test_client:
        yield test_client
