import random
from collections.abc import Callable

import httpx
import pytest
from sgair.retry import backoff_delay, call_with_retry, retry_after


def make_send(*items: httpx.Response | Exception) -> tuple[Callable[[], httpx.Response], list[int]]:
    """A fake send(): each call hands back (or raises) the next scripted item."""
    queue = list(items)
    calls: list[int] = []

    def send() -> httpx.Response:
        calls.append(1)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return send, calls


def test_good_response_is_returned_without_retrying() -> None:
    send, calls = make_send(httpx.Response(200))
    result = call_with_retry(send, sleep=lambda seconds: None)
    assert result.status_code == 200
    assert len(calls) == 1


def test_503_then_200_retries_once() -> None:
    send, calls = make_send(httpx.Response(503), httpx.Response(200))
    sleeps: list[float] = []
    result = call_with_retry(send, sleep=sleeps.append)
    assert result.status_code == 200
    assert len(calls) == 2
    assert len(sleeps) == 1


def test_404_is_not_retried() -> None:
    send, calls = make_send(httpx.Response(404))
    result = call_with_retry(send, sleep=lambda seconds: None)
    assert result.status_code == 404
    assert len(calls) == 1


def test_all_timeouts_raise_after_max_attempts() -> None:
    send, calls = make_send(*[httpx.ReadTimeout("slow")] * 4)
    sleeps: list[float] = []
    with pytest.raises(httpx.TimeoutException):
        call_with_retry(send, sleep=sleeps.append)
    assert len(calls) == 4
    assert len(sleeps) == 3


def test_retry_after_header_is_used() -> None:
    send, calls = make_send(httpx.Response(429, headers={"Retry-After": "2"}), httpx.Response(200))
    sleeps: list[float] = []
    call_with_retry(send, sleep=sleeps.append)
    assert sleeps == [2.0]


def test_retry_after_is_capped() -> None:
    send, calls = make_send(httpx.Response(429, headers={"Retry-After": "60"}), httpx.Response(200))
    sleeps: list[float] = []
    call_with_retry(send, sleep=sleeps.append)
    assert sleeps == [8.0]


@pytest.mark.parametrize("attempt", range(10))
def test_backoff_delay_stays_within_bounds(attempt: int) -> None:
    rng = random.Random(0)
    for _ in range(100):
        assert 0 <= backoff_delay(attempt, 0.5, 8.0, rng) <= 8.0


@pytest.mark.parametrize("value", ["-5", "nan", "inf"])
def test_retry_after_rejects_bad_numbers(value: str) -> None:
    assert retry_after(value, 8.0) is None


def test_500_ignores_retry_after() -> None:
    send, calls = make_send(httpx.Response(500, headers={"Retry-After": "7"}), httpx.Response(200))
    sleeps: list[float] = []
    call_with_retry(send, sleep=sleeps.append, rng=random.Random(0))
    assert sleeps[0] <= 0.5


def test_slow_calls_stop_before_the_deadline() -> None:
    now = [0.0]

    def clock() -> float:
        return now[0]

    def sleep(seconds: float) -> None:
        now[0] += seconds

    def send() -> httpx.Response:
        now[0] += 9.0
        raise httpx.ReadTimeout("slow")

    with pytest.raises(httpx.TimeoutException):
        call_with_retry(send, sleep=sleep, clock=clock, rng=random.Random(0))
    assert now[0] <= 20.0
