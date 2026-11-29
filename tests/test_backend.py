"""End-to-end tests of the 10 tools against the official starter backend (in-process)."""
import os
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "backend"))
sys.path.insert(0, ROOT)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
import tools  # noqa: E402
from seed_data import seed  # noqa: E402


@pytest.fixture(scope="module")
def client():
    seed()
    with TestClient(main.app) as c:
        yield c


@pytest.fixture(autouse=True)
def route_tools_to_test_client(client, monkeypatch):
    """Make tools.py talk to the in-process app instead of a network server."""
    def fake(method, path, *, params=None, json=None):
        r = client.request(method, path, params=params, json=json)
        data = r.json() if r.content else {}
        if r.status_code >= 400:
            return {"error": data.get("detail", r.text), "status_code": r.status_code}
        return {"data": data}
    monkeypatch.setattr(tools, "_call", fake)


def test_full_flow():
    who = "pytest_user"
    tools.clear_customer_cart(who)
    kb = tools.search_products("Mechanical Keyboard")["data"][0]
    ms = tools.search_products("Gaming Mouse")["data"][0]
    kb0, ms0 = kb["stock"], ms["stock"]
    assert tools.add_item_to_cart(who, kb["id"])["data"]["quantity"] == 1
    tools.add_item_to_cart(who, ms["id"])
    cart = tools.get_customer_cart(who)["data"]
    assert cart["total_price"] == round(kb["price"] + ms["price"], 2)
    order = tools.checkout_cart(who, "Cairo - Maadi")["data"]
    assert order["total_price"] == cart["total_price"] and order["shipping_address"] == "Cairo - Maadi"
    assert tools.get_product_details(kb["id"])["data"]["stock"] == kb0 - 1
    assert tools.track_order(order["id"])["data"]["status"] == "pending"
    assert tools.cancel_order(order["id"])["data"]["status"] == "cancelled"
    assert tools.get_product_details(kb["id"])["data"]["stock"] == kb0
    assert tools.get_product_details(ms["id"])["data"]["stock"] == ms0
    assert "error" in tools.cancel_order(order["id"])  # no double restore


def test_edge_cases():
    who = "pytest_edge"
    tools.clear_customer_cart(who)
    assert "error" in tools.checkout_cart(who, "Cairo")  # empty cart
    out = tools.search_products("Bluetooth Speaker")["data"][0]
    assert out["in_stock"] is False
    assert "error" in tools.add_item_to_cart(who, out["id"])  # out of stock
    assert "error" in tools.track_order(999999)
    assert len(tools.list_categories()["data"]) == 3
    assert tools.remove_cart_item(999999).get("status_code") == 404
