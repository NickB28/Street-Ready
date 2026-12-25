import pytest
from fastapi.testclient import TestClient
from sendlah.repository import InMemoryRepository
from sendlah_helpers import FakeClock, make_quote, make_transfer, transfer_body

KEY = {"Idempotency-Key": "key-1"}


def advance(client: TestClient, transfer_id: str, outcome: str = "completed") -> int:
    response = client.post(f"/v1/transfers/{transfer_id}/advance?outcome={outcome}")
    return int(response.status_code)


@pytest.fixture
def dev(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SENDLAH_DEV", "1")


def test_transfer_is_created_with_201_and_status_created(client: TestClient) -> None:
    quote = make_quote(client)
    response = client.post("/v1/transfers", json=transfer_body(quote["quote_id"]), headers=KEY)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "CREATED"
    assert body["quote_id"] == quote["quote_id"]
    assert body["receive_amount"] == quote["receive_amount"]
    assert "Idempotent-Replayed" not in response.headers


def test_response_shows_public_fields_only(client: TestClient) -> None:
    body = make_transfer(client)
    assert set(body) == {
        "transfer_id",
        "quote_id",
        "status",
        "recipient",
        "send_amount",
        "target_currency",
        "fee",
        "receive_amount",
        "created_at",
        "updated_at",
    }
    assert body["recipient"] == {"name": "Aisyah Rahman", "account_last4": "7890"}


def test_recipient_name_is_trimmed_in_the_stored_transfer(client: TestClient) -> None:
    quote = make_quote(client)
    body = transfer_body(quote["quote_id"], name="  Ann Lee  ")
    response = client.post("/v1/transfers", json=body, headers=KEY)
    assert response.json()["recipient"]["name"] == "Ann Lee"


def test_missing_idempotency_key_is_400(client: TestClient) -> None:
    quote = make_quote(client)
    response = client.post("/v1/transfers", json=transfer_body(quote["quote_id"]))
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "IDEMPOTENCY_KEY_REQUIRED"


def test_blank_idempotency_key_is_400(client: TestClient) -> None:
    quote = make_quote(client)
    response = client.post(
        "/v1/transfers", json=transfer_body(quote["quote_id"]), headers={"Idempotency-Key": "  "}
    )
    assert response.status_code == 400


def test_missing_key_creates_nothing(client: TestClient, repo: InMemoryRepository) -> None:
    quote = make_quote(client)
    client.post("/v1/transfers", json=transfer_body(quote["quote_id"]))
    assert repo.count_transfers() == 0


def test_unknown_quote_is_404(client: TestClient) -> None:
    response = client.post("/v1/transfers", json=transfer_body("q_missing"), headers=KEY)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "QUOTE_NOT_FOUND"


def test_quote_is_still_good_at_59_seconds(client: TestClient, clock: FakeClock) -> None:
    quote = make_quote(client)
    clock.advance(59)
    response = client.post("/v1/transfers", json=transfer_body(quote["quote_id"]), headers=KEY)
    assert response.status_code == 201


def test_quote_has_expired_at_61_seconds(client: TestClient, clock: FakeClock) -> None:
    quote = make_quote(client)
    clock.advance(61)
    response = client.post("/v1/transfers", json=transfer_body(quote["quote_id"]), headers=KEY)
    assert response.status_code == 410
    assert response.json()["error"]["code"] == "QUOTE_EXPIRED"


def test_expired_quote_creates_nothing(
    client: TestClient, clock: FakeClock, repo: InMemoryRepository
) -> None:
    quote = make_quote(client)
    clock.advance(61)
    client.post("/v1/transfers", json=transfer_body(quote["quote_id"]), headers=KEY)
    assert repo.count_transfers() == 0


def test_a_used_quote_cannot_be_used_again(client: TestClient) -> None:
    quote = make_quote(client)
    body = transfer_body(quote["quote_id"])
    assert (
        client.post("/v1/transfers", json=body, headers={"Idempotency-Key": "a"}).status_code == 201
    )
    second = client.post("/v1/transfers", json=body, headers={"Idempotency-Key": "b"})
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "QUOTE_ALREADY_USED"


def test_bad_recipient_is_422_and_names_the_field(client: TestClient) -> None:
    quote = make_quote(client)
    body = {"quote_id": quote["quote_id"], "recipient": {"name": "A", "account_number": "123456"}}
    response = client.post("/v1/transfers", json=body, headers=KEY)
    assert response.status_code == 422
    assert response.json()["error"]["field"] == "recipient.name"


def test_transfer_can_be_fetched(client: TestClient) -> None:
    created = make_transfer(client)
    response = client.get(f"/v1/transfers/{created['transfer_id']}")
    assert response.status_code == 200
    assert response.json() == created


def test_unknown_transfer_is_404(client: TestClient) -> None:
    response = client.get("/v1/transfers/tr_missing")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "TRANSFER_NOT_FOUND"


def test_cancel_from_created_works(client: TestClient) -> None:
    created = make_transfer(client)
    response = client.post(f"/v1/transfers/{created['transfer_id']}/cancel")
    assert response.status_code == 200
    assert response.json()["status"] == "CANCELLED"


def test_cancel_twice_is_409(client: TestClient) -> None:
    created = make_transfer(client)
    client.post(f"/v1/transfers/{created['transfer_id']}/cancel")
    again = client.post(f"/v1/transfers/{created['transfer_id']}/cancel")
    assert again.status_code == 409
    assert "CANCELLED" in again.json()["error"]["message"]


def test_cancel_after_processing_is_409(client: TestClient, dev: None) -> None:
    created = make_transfer(client)
    advance(client, created["transfer_id"])
    response = client.post(f"/v1/transfers/{created['transfer_id']}/cancel")
    assert response.status_code == 409
    assert "PROCESSING" in response.json()["error"]["message"]


def test_cancel_unknown_transfer_is_404(client: TestClient) -> None:
    assert client.post("/v1/transfers/tr_missing/cancel").status_code == 404


def test_advance_is_404_without_dev_mode(client: TestClient) -> None:
    created = make_transfer(client)
    response = client.post(f"/v1/transfers/{created['transfer_id']}/advance?outcome=completed")
    assert response.status_code == 404


def test_advance_stays_404_when_dev_is_not_exactly_1(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SENDLAH_DEV", "true")
    created = make_transfer(client)
    assert advance(client, created["transfer_id"]) == 404


def test_advance_walks_created_to_processing_to_completed(client: TestClient, dev: None) -> None:
    created = make_transfer(client)
    tid = created["transfer_id"]
    first = client.post(f"/v1/transfers/{tid}/advance?outcome=completed")
    assert first.json()["status"] == "PROCESSING"
    second = client.post(f"/v1/transfers/{tid}/advance?outcome=completed")
    assert second.json()["status"] == "COMPLETED"


def test_advance_can_fail_a_transfer(client: TestClient, dev: None) -> None:
    created = make_transfer(client)
    tid = created["transfer_id"]
    advance(client, tid)
    response = client.post(f"/v1/transfers/{tid}/advance?outcome=failed")
    assert response.json()["status"] == "FAILED"


def test_advance_after_a_final_state_is_409(client: TestClient, dev: None) -> None:
    created = make_transfer(client)
    tid = created["transfer_id"]
    advance(client, tid)
    advance(client, tid)
    response = client.post(f"/v1/transfers/{tid}/advance?outcome=completed")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ILLEGAL_TRANSITION"
    assert "COMPLETED" in response.json()["error"]["message"]


def test_cancel_after_completed_is_409(client: TestClient, dev: None) -> None:
    created = make_transfer(client)
    tid = created["transfer_id"]
    advance(client, tid)
    advance(client, tid)
    assert client.post(f"/v1/transfers/{tid}/cancel").status_code == 409


def test_advance_after_cancel_is_409(client: TestClient, dev: None) -> None:
    created = make_transfer(client)
    tid = created["transfer_id"]
    client.post(f"/v1/transfers/{tid}/cancel")
    assert advance(client, tid) == 409


def test_advance_with_unknown_outcome_is_422(client: TestClient, dev: None) -> None:
    created = make_transfer(client)
    assert advance(client, created["transfer_id"], "maybe") == 422


def test_advance_unknown_transfer_is_404(client: TestClient, dev: None) -> None:
    assert advance(client, "tr_missing") == 404


def test_updated_at_moves_when_status_changes(client: TestClient, clock: FakeClock) -> None:
    created = make_transfer(client)
    clock.advance(5)
    cancelled = client.post(f"/v1/transfers/{created['transfer_id']}/cancel").json()
    assert cancelled["updated_at"] > created["updated_at"]
    assert cancelled["created_at"] == created["created_at"]
