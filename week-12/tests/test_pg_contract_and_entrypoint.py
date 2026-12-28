import importlib
import json
import socket
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pg_helpers import transfer_body
from sendlah_pg.app import create_app
from sendlah_pg.export_openapi import OPENAPI_FILE


def test_committed_openapi_matches_the_app() -> None:
    committed = json.loads(OPENAPI_FILE.read_text(encoding="utf-8"))
    assert committed == create_app().openapi(), (
        "The API changed. Run: python -m sendlah.export_openapi (from week-11) and commit."
    )


def test_every_v1_route_is_documented() -> None:
    spec = create_app().openapi()
    for path, methods in spec["paths"].items():
        if not path.startswith("/v1"):
            continue
        for method, operation in methods.items():
            where = f"{method.upper()} {path}"
            assert operation["tags"], where
            assert operation["summary"], where
            assert any(code.startswith("4") for code in operation["responses"]), where
            assert "200" in operation["responses"] or "201" in operation["responses"], where


def test_error_responses_use_the_envelope_schema() -> None:
    spec = create_app().openapi()
    not_found = spec["paths"]["/v1/quotes/{quote_id}"]["get"]["responses"]["404"]
    assert not_found["content"]["application/json"]["schema"]["$ref"].endswith("ErrorEnvelope")


def test_request_models_have_examples() -> None:
    spec = create_app().openapi()
    for path in ["/v1/quotes", "/v1/transfers"]:
        content = spec["paths"][path]["post"]["requestBody"]["content"]["application/json"]
        assert content["schema"]["examples"], path


def test_the_uvicorn_entry_point_object_answers_healthz() -> None:
    module = importlib.import_module("sendlah_pg.app")
    assert isinstance(module.app, FastAPI)
    with TestClient(module.app) as client:
        response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_docs_page_is_served(client: TestClient) -> None:
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
        return port


@pytest.fixture
def live_server() -> Iterator[str]:
    """A real uvicorn server on a real port, running a fresh app."""
    port = free_port()
    config = uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started:
        assert time.time() < deadline, "uvicorn did not start"
        time.sleep(0.02)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


def test_uvicorn_starts_and_healthz_is_200(live_server: str) -> None:
    response = httpx.get(f"{live_server}/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_twenty_simultaneous_posts_with_one_key_make_one_transfer(live_server: str) -> None:
    quote = httpx.post(
        f"{live_server}/v1/quotes", json={"send_amount": "250.00", "target_currency": "MYR"}
    ).json()
    body = transfer_body(quote["quote_id"])

    def send(_: int) -> httpx.Response:
        return httpx.post(
            f"{live_server}/v1/transfers", json=body, headers={"Idempotency-Key": "same-key"}
        )

    with ThreadPoolExecutor(max_workers=20) as pool:
        responses = list(pool.map(send, range(20)))

    assert sorted(r.status_code for r in responses) == [200] * 19 + [201]
    assert len({r.json()["transfer_id"] for r in responses}) == 1
    listing = httpx.get(f"{live_server}/v1/transfers").json()
    assert len(listing["items"]) == 1
