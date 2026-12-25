from fastapi.testclient import TestClient
from sendlah.repository import InMemoryRepository
from sendlah_helpers import FakeClock, make_quote, transfer_body


def post(client: TestClient, quote_id: str, key: str, name: str = "Aisyah Rahman"):  # type: ignore[no-untyped-def]
    return client.post(
        "/v1/transfers", json=transfer_body(quote_id, name), headers={"Idempotency-Key": key}
    )


def test_replay_returns_200_with_the_same_transfer(client: TestClient) -> None:
    quote = make_quote(client)
    first = post(client, quote["quote_id"], "k1")
    second = post(client, quote["quote_id"], "k1")
    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["transfer_id"] == first.json()["transfer_id"]
    assert second.json() == first.json()


def test_replay_carries_the_replayed_header(client: TestClient) -> None:
    quote = make_quote(client)
    post(client, quote["quote_id"], "k1")
    second = post(client, quote["quote_id"], "k1")
    assert second.headers["Idempotent-Replayed"] == "true"


def test_replay_does_not_create_a_second_transfer(
    client: TestClient, repo: InMemoryRepository
) -> None:
    quote = make_quote(client)
    post(client, quote["quote_id"], "k1")
    post(client, quote["quote_id"], "k1")
    post(client, quote["quote_id"], "k1")
    assert repo.count_transfers() == 1


def test_replay_still_works_after_the_quote_has_expired(
    client: TestClient, clock: FakeClock
) -> None:
    quote = make_quote(client)
    first = post(client, quote["quote_id"], "k1")
    clock.advance(600)
    second = post(client, quote["quote_id"], "k1")
    assert second.status_code == 200
    assert second.json()["transfer_id"] == first.json()["transfer_id"]


def test_same_key_with_a_different_recipient_is_409(
    client: TestClient, repo: InMemoryRepository
) -> None:
    quote = make_quote(client)
    post(client, quote["quote_id"], "k1")
    clash = post(client, quote["quote_id"], "k1", name="Someone Else")
    assert clash.status_code == 409
    assert clash.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert repo.count_transfers() == 1


def test_same_key_with_a_different_quote_is_409(client: TestClient) -> None:
    first_quote = make_quote(client)
    second_quote = make_quote(client, "300.00")
    post(client, first_quote["quote_id"], "k1")
    clash = post(client, second_quote["quote_id"], "k1")
    assert clash.status_code == 409
    assert clash.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"


def test_different_keys_make_different_transfers(
    client: TestClient, repo: InMemoryRepository
) -> None:
    one = post(client, make_quote(client)["quote_id"], "k1")
    two = post(client, make_quote(client)["quote_id"], "k2")
    assert one.json()["transfer_id"] != two.json()["transfer_id"]
    assert repo.count_transfers() == 2


def test_replay_ignores_spaces_around_the_key(client: TestClient) -> None:
    quote = make_quote(client)
    first = post(client, quote["quote_id"], "k1")
    second = post(client, quote["quote_id"], " k1 ")
    assert second.json()["transfer_id"] == first.json()["transfer_id"]


def test_replay_shows_the_current_status(client: TestClient) -> None:
    quote = make_quote(client)
    first = post(client, quote["quote_id"], "k1")
    client.post(f"/v1/transfers/{first.json()['transfer_id']}/cancel")
    replay = post(client, quote["quote_id"], "k1")
    assert replay.status_code == 200
    assert replay.json()["status"] == "CANCELLED"
