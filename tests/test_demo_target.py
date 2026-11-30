"""Functional tests for the demo target: the full correlated user journey must work.

These double as the reference for perfSurge's auto-correlation: every value captured here
(token, CSRF header, cart id, order id) is one the correlation engine must discover on its own.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from examples.demo_target.app import CHAOS, app


@pytest.fixture
def client() -> TestClient:
    CHAOS.latency_ms, CHAOS.error_rate = 0, 0.0
    return TestClient(app)


def login(client: TestClient) -> tuple[dict[str, str], str]:
    resp = client.post("/auth/login", json={"username": "alice", "password": "pw"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}, resp.headers["X-CSRF-Token"]


def test_full_purchase_journey(client: TestClient) -> None:
    auth, csrf = login(client)
    product = client.get("/products", params={"q": "product-0004", "limit": 1}).json()[0]

    cart_id = client.post("/carts", headers=auth).json()["cart_id"]
    add = client.post(
        f"/carts/{cart_id}/items", headers=auth, json={"product_id": product["id"], "quantity": 2}
    )
    assert add.status_code == 200

    order = client.post(f"/carts/{cart_id}/checkout", headers={**auth, "X-CSRF-Token": csrf})
    assert order.status_code == 200
    order_id = order.json()["order_id"]

    fetched = client.get(f"/orders/{order_id}", headers=auth)
    assert fetched.json()["items"] == {str(product["id"]): 2}


def test_checkout_rejects_missing_csrf(client: TestClient) -> None:
    auth, _ = login(client)
    cart_id = client.post("/carts", headers=auth).json()["cart_id"]
    client.post(f"/carts/{cart_id}/items", headers=auth, json={"product_id": 1})
    assert client.post(f"/carts/{cart_id}/checkout", headers=auth).status_code == 403


def test_unauthenticated_requests_are_rejected(client: TestClient) -> None:
    assert client.post("/carts").status_code == 401
    assert client.post("/carts", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_chaos_injects_errors(client: TestClient) -> None:
    client.put("/chaos", json={"error_rate": 1.0})
    assert client.get("/products/1").status_code == 503
    assert client.get("/health").status_code == 200
    client.put("/chaos", json={"error_rate": 0.0})
    assert client.get("/products/1").status_code == 200
