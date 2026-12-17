import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from sgair.client import BASE_URL, ApiError, Client, SchemaError

FIXTURES = Path(__file__).parent / "fixtures"
PM25 = json.loads((FIXTURES / "pm25.json").read_text(encoding="utf-8"))
TEMP = json.loads((FIXTURES / "temperature.json").read_text(encoding="utf-8"))


def make_client(
    handler: Callable[[httpx.Request], httpx.Response], api_key: str | None = None
) -> tuple[Client, list[httpx.Request]]:
    """A Client wired to a fake server. Also returns every request it received."""
    requests: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return handler(request)

    http = httpx.Client(transport=httpx.MockTransport(record), base_url=BASE_URL)
    return Client(api_key, http=http, sleep=lambda seconds: None), requests


def page(items: list[Any], token: str | None = None) -> httpx.Response:
    data: dict[str, Any] = {"items": items}
    if token:
        data["paginationToken"] = token
    return httpx.Response(200, json={"code": 0, "errorMsg": "", "data": data})


def test_fetch_pm25_returns_the_items() -> None:
    client, _ = make_client(lambda request: httpx.Response(200, json=PM25))
    items = client.fetch_pm25()
    assert len(items) == len(PM25["data"]["items"])
    assert set(items[0]["readings"]["pm25_one_hourly"]) == {
        "north",
        "south",
        "east",
        "west",
        "central",
    }


def test_fetch_temperature_returns_stations_and_readings() -> None:
    client, _ = make_client(lambda request: httpx.Response(200, json=TEMP))
    result = client.fetch_temperature()
    assert len(result["stations"]) == 3
    assert len(result["readings"]) == 1


def test_date_is_sent_as_a_query_parameter() -> None:
    client, requests = make_client(lambda request: httpx.Response(200, json=PM25))
    client.fetch_pm25("2026-12-10")
    assert requests[0].url.params["date"] == "2026-12-10"


def test_api_key_is_sent_as_x_api_key_header() -> None:
    client, requests = make_client(lambda request: httpx.Response(200, json=PM25), "secret-key")
    client.fetch_pm25()
    assert requests[0].headers["x-api-key"] == "secret-key"


def test_no_key_means_no_header() -> None:
    client, requests = make_client(lambda request: httpx.Response(200, json=PM25))
    client.fetch_pm25()
    assert "x-api-key" not in requests[0].headers


def test_api_error_carries_the_message() -> None:
    body = {"code": 5, "errorMsg": "bad thing", "data": {}}
    client, _ = make_client(lambda request: httpx.Response(200, json=body))
    with pytest.raises(ApiError) as info:
        client.fetch_pm25()
    assert info.value.error_msg == "bad thing"


def test_malformed_json_is_a_schema_error() -> None:
    client, _ = make_client(lambda request: httpx.Response(200, text="<html>oops</html>"))
    with pytest.raises(SchemaError):
        client.fetch_pm25()


def test_missing_field_is_a_schema_error_naming_the_field() -> None:
    body = {"code": 0, "errorMsg": "", "data": {"regionMetadata": []}}
    client, _ = make_client(lambda request: httpx.Response(200, json=body))
    with pytest.raises(SchemaError, match="items"):
        client.fetch_pm25()


def test_missing_data_object_is_a_schema_error() -> None:
    client, _ = make_client(lambda request: httpx.Response(200, json={"code": 0, "errorMsg": ""}))
    with pytest.raises(SchemaError, match="data"):
        client.fetch_pm25()


def test_pagination_follows_the_token_until_it_is_absent() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("paginationToken") == "t1":
            return page([{"n": 2}])
        return page([{"n": 1}], token="t1")

    client, requests = make_client(handler)
    assert client.fetch_pm25("2026-12-10") == [{"n": 1}, {"n": 2}]
    assert len(requests) == 2


def test_a_repeated_pagination_token_stops_with_a_clear_error() -> None:
    client, requests = make_client(lambda request: page([{"n": 1}], token="same"))
    with pytest.raises(SchemaError, match="repeated"):
        client.fetch_pm25("2026-12-10")
    assert len(requests) == 2


def test_runaway_pagination_stops_at_the_page_limit() -> None:
    requests_seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests_seen.append(request)
        return page([{"n": 1}], token=f"t{len(requests_seen)}")

    client, _ = make_client(handler)
    with pytest.raises(SchemaError, match="50"):
        client.fetch_pm25("2026-12-10")
    assert len(requests_seen) == 50


def test_404_is_raised_without_any_retry() -> None:
    client, requests = make_client(lambda request: httpx.Response(404))
    with pytest.raises(httpx.HTTPStatusError):
        client.fetch_pm25()
    assert len(requests) == 1


def test_429_is_retried_then_raised_after_the_attempt_limit() -> None:
    client, requests = make_client(lambda request: httpx.Response(429))
    with pytest.raises(httpx.HTTPStatusError):
        client.fetch_pm25()
    assert len(requests) == 4
