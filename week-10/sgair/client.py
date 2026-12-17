"""HTTP client for the data.gov.sg real-time air APIs."""

import time
from collections.abc import Callable, Iterator
from typing import Any

import httpx

from sgair.retry import call_with_retry

BASE_URL = "https://api-open.data.gov.sg/v2/real-time/api"
MAX_PAGES = 50


class ApiError(Exception):
    """The API answered, but its own `code` field said something went wrong."""

    def __init__(self, code: int, error_msg: str | None) -> None:
        super().__init__(f"API error {code}: {error_msg}")
        self.code = code
        self.error_msg = error_msg


class SchemaError(Exception):
    """The API answered, but the JSON was not the shape we expect."""


def _need(data: dict[str, Any], field: str) -> Any:
    if field not in data:
        raise SchemaError(f"missing field '{field}'")
    return data[field]


class Client:
    def __init__(
        self,
        api_key: str | None = None,
        http: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        log: Callable[[str], None] | None = None,
    ) -> None:
        self._headers = {"x-api-key": api_key} if api_key else {}
        self._http = http or httpx.Client(
            base_url=BASE_URL,
            timeout=httpx.Timeout(10.0, connect=3.0),
        )
        self._sleep = sleep
        self._log = log

    def get(self, endpoint: str, params: dict[str, str] | None = None) -> dict[str, Any]:
        """One call, with retries. Returns the `data` part of the answer."""
        response = call_with_retry(
            lambda: self._http.get(endpoint, params=params, headers=self._headers),
            sleep=self._sleep,
            log=self._log,
        )
        response.raise_for_status()
        try:
            body = response.json()
        except ValueError as exc:
            raise SchemaError("response was not JSON") from exc
        if not isinstance(body, dict) or "code" not in body:
            raise SchemaError("response has no 'code' field")
        if body["code"] != 0:
            raise ApiError(body["code"], body.get("errorMsg"))
        data = body.get("data")
        if not isinstance(data, dict):
            raise SchemaError("response has no 'data' object")
        return data

    def pages(
        self, endpoint: str, params: dict[str, str] | None = None
    ) -> Iterator[dict[str, Any]]:
        """Yield every page of an endpoint, following paginationToken."""
        params = dict(params or {})
        seen: set[str] = set()
        for _ in range(MAX_PAGES):
            data = self.get(endpoint, params)
            yield data
            token = data.get("paginationToken")
            if not token:
                return
            if token in seen:
                raise SchemaError("pagination token repeated")
            seen.add(token)
            params["paginationToken"] = token
        raise SchemaError(f"more than {MAX_PAGES} pages")

    def fetch_pm25(self, date: str | None = None) -> list[dict[str, Any]]:
        params = {"date": date} if date else {}
        items: list[dict[str, Any]] = []
        for data in self.pages("pm25", params):
            items.extend(_need(data, "items"))
        return items

    def fetch_temperature(self, date: str | None = None) -> dict[str, Any]:
        params = {"date": date} if date else {}
        stations: list[dict[str, Any]] = []
        readings: list[dict[str, Any]] = []
        for data in self.pages("air-temperature", params):
            stations = _need(data, "stations")
            readings.extend(_need(data, "readings"))
        return {"stations": stations, "readings": readings}
