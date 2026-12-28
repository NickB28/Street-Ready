from fastapi import FastAPI
from fastapi.testclient import TestClient
from sendlah_pg.app import create_app


def envelope_ok(body: dict[str, object]) -> bool:
    error = body["error"]
    return (
        set(body) == {"error"}
        and isinstance(error, dict)
        and set(error)
        == {
            "code",
            "message",
            "field",
        }
    )


def test_422_uses_the_error_envelope(client: TestClient) -> None:
    response = client.post("/v1/quotes", json={"send_amount": 5, "target_currency": "MYR"})
    assert response.status_code == 422
    assert envelope_ok(response.json())
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_unknown_route_uses_the_error_envelope(client: TestClient) -> None:
    response = client.get("/v1/nothing-here")
    assert response.status_code == 404
    assert envelope_ok(response.json())
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_wrong_method_uses_the_error_envelope(client: TestClient) -> None:
    response = client.delete("/v1/quotes")
    assert response.status_code == 405
    assert envelope_ok(response.json())


def test_domain_errors_use_the_error_envelope(client: TestClient) -> None:
    response = client.get("/v1/quotes/q_missing")
    assert envelope_ok(response.json())


def test_unexpected_errors_are_500_without_a_stack_trace() -> None:
    app: FastAPI = create_app()

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/boom")
    assert response.status_code == 500
    assert envelope_ok(response.json())
    assert "secret internal detail" not in response.text
    assert "Traceback" not in response.text


def test_validation_messages_do_not_echo_the_input(client: TestClient) -> None:
    response = client.post(
        "/v1/quotes", json={"send_amount": "hunter2-secret", "target_currency": "MYR"}
    )
    assert "hunter2-secret" not in response.text
