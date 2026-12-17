import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from sgair.cache import Cache
from sgair.cli import main
from sgair.client import BASE_URL

FIXTURES = Path(__file__).parent / "fixtures"
PM25 = json.loads((FIXTURES / "pm25.json").read_text(encoding="utf-8"))
TEMP = json.loads((FIXTURES / "temperature.json").read_text(encoding="utf-8"))
SID = TEMP["data"]["stations"][0]["id"]

Handler = Callable[[httpx.Request], httpx.Response]


def run(argv: list[str], handler: Handler, tmp_path: Path) -> int:
    http = httpx.Client(transport=httpx.MockTransport(handler), base_url=BASE_URL)
    return main(argv, http=http, cache_dir=tmp_path, sleep=lambda seconds: None, today="2026-12-16")


def ok_pm25(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=PM25)


def ok_temp(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=TEMP)


def always(status: int) -> Handler:
    return lambda request: httpx.Response(status)


def test_pm25_prints_the_regions(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(["pm25"], ok_pm25, tmp_path) == 0
    assert "north" in capsys.readouterr().out


def test_temp_now_prints_hottest_and_coolest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(["temp", "--now"], ok_temp, tmp_path) == 0
    out = capsys.readouterr().out
    assert "hottest" in out
    assert "coolest" in out


def test_temp_for_a_day_and_station(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(["temp", "--date", "2026-12-10", "--station", SID], ok_temp, tmp_path) == 0
    assert SID in capsys.readouterr().out


def test_bad_date_format_exits_1(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(["pm25", "--date", "10/12/2026"], ok_pm25, tmp_path) == 1
    assert "bad date" in capsys.readouterr().err


def test_future_date_exits_1(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(["pm25", "--date", "2099-01-01"], ok_pm25, tmp_path) == 1
    assert "future" in capsys.readouterr().err


def test_unknown_station_lists_the_valid_ids(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(["temp", "--date", "2026-12-10", "--station", "NOPE"], ok_temp, tmp_path) == 1
    assert SID in capsys.readouterr().err


def test_temp_needs_a_date_or_now(tmp_path: Path) -> None:
    assert run(["temp"], ok_temp, tmp_path) == 1


def test_upstream_failure_with_no_cache_exits_3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(["pm25"], always(503), tmp_path) == 3
    assert "Traceback" not in capsys.readouterr().err


def test_still_rate_limited_after_retries_exits_4(tmp_path: Path) -> None:
    assert run(["pm25"], always(429), tmp_path) == 4


def test_stale_cache_is_shown_with_a_warning_when_the_api_is_down(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    Cache(tmp_path, lambda: 1.0).write("pm25?date=latest", PM25["data"]["items"])
    assert run(["pm25"], always(503), tmp_path) == 0
    captured = capsys.readouterr()
    assert "north" in captured.out
    assert "warning" in captured.err


def test_a_past_date_is_served_from_cache_the_second_time(tmp_path: Path) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=TEMP)

    run(["temp", "--date", "2026-12-10"], handler, tmp_path)
    run(["temp", "--date", "2026-12-10"], handler, tmp_path)
    assert len(seen) == 1


def test_no_cache_always_asks_the_api(tmp_path: Path) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=PM25)

    run(["pm25", "--no-cache"], handler, tmp_path)
    run(["pm25", "--no-cache"], handler, tmp_path)
    assert len(seen) == 2


def test_verbose_logs_each_failed_attempt(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    replies: list[Any] = [httpx.Response(503), httpx.Response(200, json=PM25)]
    assert run(["pm25", "--verbose"], lambda request: replies.pop(0), tmp_path) == 0
    assert "attempt 1 failed" in capsys.readouterr().err


def test_the_api_key_is_never_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SGAIR_API_KEY", "super-secret-key")
    run(["pm25", "--verbose"], always(503), tmp_path)
    captured = capsys.readouterr()
    assert "super-secret-key" not in captured.out + captured.err
