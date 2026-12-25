from typing import Any

from fastapi.testclient import TestClient
from sendlah_helpers import make_transfer


def ids(page: dict[str, Any]) -> list[str]:
    return [item["transfer_id"] for item in page["items"]]


def make_many(client: TestClient, count: int) -> list[str]:
    return [make_transfer(client, key=f"k{n}")["transfer_id"] for n in range(count)]


def test_empty_list(client: TestClient) -> None:
    response = client.get("/v1/transfers")
    assert response.status_code == 200
    assert response.json() == {"items": [], "next_cursor": None}


def test_newest_transfer_comes_first(client: TestClient) -> None:
    made = make_many(client, 3)
    assert ids(client.get("/v1/transfers").json()) == list(reversed(made))


def test_limit_cuts_the_page_and_gives_a_cursor(client: TestClient) -> None:
    make_many(client, 5)
    page = client.get("/v1/transfers?limit=2").json()
    assert len(page["items"]) == 2
    assert page["next_cursor"] is not None


def test_last_page_has_no_cursor(client: TestClient) -> None:
    make_many(client, 4)
    page = client.get("/v1/transfers?limit=4").json()
    assert page["next_cursor"] is None


def test_walking_the_cursor_visits_everything_once(client: TestClient) -> None:
    made = make_many(client, 7)
    seen: list[str] = []
    url = "/v1/transfers?limit=3"
    while True:
        page = client.get(url).json()
        seen += ids(page)
        if page["next_cursor"] is None:
            break
        url = f"/v1/transfers?limit=3&cursor={page['next_cursor']}"
    assert seen == list(reversed(made))


def test_insert_between_pages_does_not_skip_or_repeat(client: TestClient) -> None:
    made = make_many(client, 5)
    first = client.get("/v1/transfers?limit=2").json()
    newcomer = make_transfer(client, key="late")["transfer_id"]
    second = client.get(f"/v1/transfers?limit=2&cursor={first['next_cursor']}").json()
    third = client.get(f"/v1/transfers?limit=2&cursor={second['next_cursor']}").json()
    seen = ids(first) + ids(second) + ids(third)
    assert seen == list(reversed(made))
    assert newcomer not in seen
    assert len(seen) == len(set(seen))


def test_status_filter(client: TestClient) -> None:
    made = make_many(client, 3)
    client.post(f"/v1/transfers/{made[1]}/cancel")
    cancelled = client.get("/v1/transfers?status=CANCELLED").json()
    created = client.get("/v1/transfers?status=CREATED").json()
    assert ids(cancelled) == [made[1]]
    assert ids(created) == [made[2], made[0]]


def test_default_limit_is_20(client: TestClient) -> None:
    make_many(client, 22)
    page = client.get("/v1/transfers").json()
    assert len(page["items"]) == 20
    assert page["next_cursor"] is not None


def test_limit_must_be_at_least_1(client: TestClient) -> None:
    response = client.get("/v1/transfers?limit=0")
    assert response.status_code == 422
    assert response.json()["error"]["field"] == "limit"


def test_limit_must_be_at_most_100(client: TestClient) -> None:
    assert client.get("/v1/transfers?limit=101").status_code == 422
    assert client.get("/v1/transfers?limit=100").status_code == 200


def test_unknown_status_filter_is_422(client: TestClient) -> None:
    assert client.get("/v1/transfers?status=LOST").status_code == 422


def test_garbage_cursor_is_422_not_a_crash(client: TestClient) -> None:
    response = client.get("/v1/transfers?cursor=not-a-cursor")
    assert response.status_code == 422
    assert response.json()["error"]["field"] == "cursor"
