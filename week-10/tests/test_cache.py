from pathlib import Path

import httpx
import pytest
from sgair.cache import Cache, cached, ttl_for


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def boom() -> str:
    raise httpx.ConnectError("down")


def test_missing_entry_reads_as_none(tmp_path: Path) -> None:
    assert Cache(tmp_path).read("nope") is None


def test_write_then_read_round_trips(tmp_path: Path) -> None:
    cache = Cache(tmp_path, FakeClock())
    cache.write("k", {"a": 1})
    assert cache.read("k") == ({"a": 1}, 0.0)


def test_age_grows_with_the_clock(tmp_path: Path) -> None:
    clock = FakeClock()
    cache = Cache(tmp_path, clock)
    cache.write("k", [1])
    clock.now += 42
    hit = cache.read("k")
    assert hit is not None
    assert hit[1] == 42.0


def test_corrupted_file_is_ignored(tmp_path: Path) -> None:
    cache = Cache(tmp_path)
    cache.write("k", 1)
    for path in tmp_path.glob("*.json"):
        path.write_text("{not json", encoding="utf-8")
    assert cache.read("k") is None


def test_half_written_file_is_ignored(tmp_path: Path) -> None:
    cache = Cache(tmp_path)
    cache.write("k", 1)
    for path in tmp_path.glob("*.json"):
        path.write_text('{"saved_at": 1', encoding="utf-8")
    assert cache.read("k") is None


def test_valid_json_of_the_wrong_shape_is_ignored(tmp_path: Path) -> None:
    cache = Cache(tmp_path)
    cache.write("k", 1)
    for path in tmp_path.glob("*.json"):
        path.write_text("[1, 2]", encoding="utf-8")
    assert cache.read("k") is None


def test_write_leaves_no_temp_file_behind(tmp_path: Path) -> None:
    Cache(tmp_path).write("k", 1)
    assert list(tmp_path.glob("*.tmp")) == []


@pytest.mark.parametrize(
    ("date", "expected"),
    [(None, 60.0), ("2026-12-01", None), ("2026-12-16", 300.0), ("2026-12-16T10:00:00", 300.0)],
)
def test_ttl_rules(date: str | None, expected: float | None) -> None:
    assert ttl_for(date, "2026-12-16") == expected


def test_fresh_entry_skips_the_network(tmp_path: Path) -> None:
    cache = Cache(tmp_path)
    cache.write("k", "old")
    assert cached(cache, "k", 60.0, boom, lambda message: None) == "old"


def test_stale_entry_is_refetched_and_saved(tmp_path: Path) -> None:
    clock = FakeClock()
    cache = Cache(tmp_path, clock)
    cache.write("k", "old")
    clock.now += 61
    assert cached(cache, "k", 60.0, lambda: "new", lambda message: None) == "new"
    hit = cache.read("k")
    assert hit is not None
    assert hit[0] == "new"


def test_stale_if_error_returns_old_data_and_warns(tmp_path: Path) -> None:
    clock = FakeClock()
    cache = Cache(tmp_path, clock)
    cache.write("k", "old")
    clock.now += 500
    warnings: list[str] = []
    assert cached(cache, "k", 60.0, boom, warnings.append) == "old"
    assert len(warnings) == 1
    assert "500" in warnings[0]


def test_error_with_nothing_cached_is_raised(tmp_path: Path) -> None:
    with pytest.raises(httpx.ConnectError):
        cached(Cache(tmp_path), "k", 60.0, boom, lambda message: None)


def test_past_dates_never_go_stale(tmp_path: Path) -> None:
    clock = FakeClock()
    cache = Cache(tmp_path, clock)
    cache.write("k", "old")
    clock.now += 10**9
    assert cached(cache, "k", None, boom, lambda message: None) == "old"
