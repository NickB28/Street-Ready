"""Command line interface: python -m sgair ..."""

import argparse
import os
import statistics
import sys
import time
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, NoReturn

import httpx

from sgair.cache import Cache, cached, ttl_for
from sgair.client import ApiError, Client, SchemaError

EXIT_OK = 0
EXIT_BAD_INPUT = 1
EXIT_UPSTREAM = 3
EXIT_RATE_LIMITED = 4
SGT = timezone(timedelta(hours=8))


class UserError(Exception):
    """Bad input from the person running the command."""


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise UserError(message)


def build_parser() -> Parser:
    parser = Parser(prog="sgair")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("pm25", "temp"):
        p = sub.add_parser(name)
        p.add_argument("--date")
        p.add_argument("--no-cache", action="store_true")
        p.add_argument("--verbose", action="store_true")
        if name == "temp":
            p.add_argument("--station")
            p.add_argument("--now", action="store_true")
    return parser


def check_date(text: str | None, today: str) -> str | None:
    if text is None:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S"):
        try:
            parsed = datetime.strptime(text, fmt)
        except ValueError:
            continue
        if parsed.date().isoformat() > today:
            raise UserError(f"date {text} is in the future (today is {today} in Singapore)")
        return text
    raise UserError(f"bad date '{text}': use YYYY-MM-DD")


def show_pm25(items: list[dict[str, Any]], date: str | None) -> None:
    if not items:
        raise SchemaError("no readings returned")
    if date is None:
        latest = items[-1]
        print(f"PM2.5 for the latest hour ({latest['timestamp']})")
        readings = latest["readings"]["pm25_one_hourly"]
    else:
        readings = {}
        for item in items:
            for region, value in item["readings"]["pm25_one_hourly"].items():
                readings[region] = max(readings.get(region, value), value)
        print(f"PM2.5 daily peak per region on {date}")
    for region, value in readings.items():
        print(f"  {region:<10}{value}")


def station_names(data: dict[str, Any]) -> dict[str, str]:
    return {s["id"]: s["name"] for s in data["stations"]}


def show_temp_day(data: dict[str, Any], date: str, station: str | None) -> None:
    names = station_names(data)
    values: dict[str, list[float]] = {}
    for reading in data["readings"]:
        for entry in reading["data"]:
            values.setdefault(entry["stationId"], []).append(float(entry["value"]))
    if station is not None:
        if station not in names:
            valid = ", ".join(sorted(names))
            raise UserError(f"unknown station '{station}'. Valid ids: {valid}")
        values = {station: values.get(station, [])}
    print(f"Air temperature on {date} (degrees C)")
    for sid in sorted(values):
        v = values[sid]
        label = f"  {sid}  {names.get(sid, 'unknown'):<28}"
        if not v:
            print(label + "no readings")
            continue
        print(
            f"{label}min {min(v):.1f}  max {max(v):.1f}  mean {statistics.fmean(v):.1f}  n={len(v)}"
        )


def show_temp_now(data: dict[str, Any]) -> None:
    names = station_names(data)
    latest = data["readings"][-1]
    entries = latest["data"]
    hottest = max(entries, key=lambda e: e["value"])
    coolest = min(entries, key=lambda e: e["value"])
    print(f"Right now ({latest['timestamp']}):")
    print(f"  hottest  {names.get(hottest['stationId'], hottest['stationId'])}  {hottest['value']}")
    print(f"  coolest  {names.get(coolest['stationId'], coolest['stationId'])}  {coolest['value']}")


def default_cache_dir() -> Path:
    return Path(os.environ.get("SGAIR_CACHE_DIR") or Path.home() / ".cache" / "sgair")


def say(message: str) -> None:
    print(message, file=sys.stderr)


def main(
    argv: Sequence[str] | None = None,
    *,
    http: httpx.Client | None = None,
    cache_dir: Path | None = None,
    sleep: Callable[[float], None] = time.sleep,
    today: str | None = None,
) -> int:
    try:
        args = build_parser().parse_args(argv)
        today = today or datetime.now(SGT).date().isoformat()
        date = check_date(args.date, today)
        if args.command == "temp" and args.now and date:
            raise UserError("use either --date or --now, not both")
        if args.command == "temp" and not args.now and not date:
            raise UserError("temp needs --date YYYY-MM-DD or --now")
        client = Client(
            os.environ.get("SGAIR_API_KEY"),
            http=http,
            sleep=sleep,
            log=say if args.verbose else None,
        )

        def fetch() -> Any:
            if args.command == "pm25":
                return client.fetch_pm25(date)
            return client.fetch_temperature(date)

        key = f"{args.command}?date={date or 'latest'}"
        if args.no_cache:
            data = fetch()
        else:
            cache = Cache(cache_dir or default_cache_dir())
            data = cached(cache, key, ttl_for(date, today), fetch, say)

        if args.command == "pm25":
            show_pm25(data, date)
        elif args.now:
            show_temp_now(data)
        else:
            show_temp_day(data, str(date), args.station)
        return EXIT_OK
    except UserError as exc:
        say(f"error: {exc}")
        return EXIT_BAD_INPUT
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            say("error: still rate-limited after retries. Wait a bit, or set SGAIR_API_KEY.")
            return EXIT_RATE_LIMITED
        say(f"error: the API answered HTTP {exc.response.status_code}")
        return EXIT_UPSTREAM
    except (httpx.HTTPError, ApiError, SchemaError, KeyError, TypeError) as exc:
        say(f"error: could not get usable data from the API ({type(exc).__name__}: {exc})")
        return EXIT_UPSTREAM
