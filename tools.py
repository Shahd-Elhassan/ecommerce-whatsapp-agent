"""The 10 agent tools.

Each function wraps one endpoint of the official starter backend. Type hints + Google-style
docstrings are used by the google-genai SDK to build the function-calling schema automatically.
Every tool returns a dict (never raises) so the model can react to errors.
"""
import os
import threading
from typing import Any, Dict, Optional

import requests
from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
TIMEOUT = 10

# Counts store-changing calls (POST/PUT/DELETE) made on the current thread, so the agent
# never blindly retries a message whose checkout/cancel already went through.
_state = threading.local()


def reset_mutations() -> None:
    """Reset the store-changing call counter for the current thread."""
    _state.count = 0


def mutations_made() -> int:
    """Return how many store-changing calls happened since the last reset."""
    return getattr(_state, "count", 0)


def _call(method: str, path: str, *, params: Optional[dict] = None,
          json: Optional[dict] = None) -> Dict[str, Any]:
    """Send an HTTP request to the backend and normalise the result."""
    if method.upper() != "GET":
        _state.count = getattr(_state, "count", 0) + 1
    try:
        resp = requests.request(method, f"{BASE_URL}{path}", params=params, json=json, timeout=TIMEOUT)
    except requests.RequestException as exc:
        return {"error": f"Backend unreachable: {exc.__class__.__name__}"}
    try:
        data = resp.json()
    except ValueError:
        data = {}
    if resp.status_code >= 400:
        detail = data.get("detail", resp.text) if isinstance(data, dict) else resp.text
        return {"error": detail, "status_code": resp.status_code}
    return {"data": data}


def _with_stock_flag(result: Dict[str, Any]) -> Dict[str, Any]:
    """Add an explicit `in_stock` boolean to product results (derived from `stock`)."""
    data = result.get("data")
    products = data if isinstance(data, list) else [data] if isinstance(data, dict) else []
    for p in products:
        if isinstance(p, dict) and "stock" in p:
            p["in_stock"] = p["stock"] > 0
    return result


def list_categories() -> Dict[str, Any]:
    """List all store categories currently available.

    Returns:
        A dict with a "data" list of categories (id, name, description).
    """
    return _call("GET", "/categories")


def search_products(keyword: str = "", category_id: int = 0, in_stock_only: bool = False) -> Dict[str, Any]:
    """Search products by name and/or category and optionally keep only in-stock items.

    Args:
        keyword: Part of the product name in English, e.g. "Mechanical Keyboard". Empty means no name filter.
        category_id: Category id from list_categories. Use 0 for no category filter.
        in_stock_only: If true, return only products with stock above zero.

    Returns:
        A dict with a "data" list of products (id, name, price in EGP, stock, in_stock).
    """
    params: Dict[str, Any] = {"in_stock_only": in_stock_only, "limit": 100}
    if keyword:
        params["search"] = keyword
    if category_id:
        params["category_id"] = category_id
    return _with_stock_flag(_call("GET", "/products", params=params))


def get_product_details(product_id: int) -> Dict[str, Any]:
    """Get full details of one product: description, price in EGP and remaining stock.

    Args:
        product_id: The numeric product id.

    Returns:
        A dict with "data" holding the product, or "error" if it does not exist.
    """
    return _with_stock_flag(_call("GET", f"/products/{int(product_id)}"))


def get_customer_cart(customer_name: str) -> Dict[str, Any]:
    """Show the items in a customer's cart with subtotals and the cart total.

    Args:
        customer_name: The customer's WhatsApp ID (phone number) given in the system instructions.

    Returns:
        A dict with "data" holding items (id, product_name, unit_price, quantity, subtotal),
        total_items and total_price. An empty "items" list means the cart is empty.
    """
    return _call("GET", f"/cart/{customer_name}")


def add_item_to_cart(customer_name: str, product_id: int, quantity: int = 1) -> Dict[str, Any]:
    """Add a quantity of a product to the customer's cart; the backend checks stock.

    Args:
        customer_name: The customer's WhatsApp ID (phone number).
        product_id: The numeric product id to add.
        quantity: Units to add (default 1).

    Returns:
        The cart line in "data", or "error" (e.g. not enough stock).
    """
    return _call("POST", "/cart/items", json={
        "customer_name": customer_name, "product_id": int(product_id), "quantity": int(quantity)})


def remove_cart_item(item_id: int) -> Dict[str, Any]:
    """Remove one line from the cart using its cart line id (the "id" field from get_customer_cart).

    Args:
        item_id: The cart line id (not the product id).

    Returns:
        A confirmation message in "data", or "error" if the line does not exist.
    """
    return _call("DELETE", f"/cart/items/{int(item_id)}")


def clear_customer_cart(customer_name: str) -> Dict[str, Any]:
    """Empty the customer's whole cart so they can start over.

    Args:
        customer_name: The customer's WhatsApp ID (phone number).

    Returns:
        A confirmation message in "data".
    """
    return _call("DELETE", f"/cart/{customer_name}")


def checkout_cart(customer_name: str, shipping_address: str) -> Dict[str, Any]:
    """Place the order: confirm the purchase, deduct real stock and generate the order number.

    Args:
        customer_name: The customer's WhatsApp ID (phone number).
        shipping_address: Full delivery address given by the customer, e.g. "Cairo - Maadi".

    Returns:
        The order in "data" (id = order number, total_price, status, items, shipping_address),
        or "error" (empty cart / insufficient stock).
    """
    # The starter backend identifies the buyer by name + phone; the WhatsApp ID is both.
    result = _call("POST", "/orders/checkout", json={
        "customer_name": customer_name, "customer_phone": customer_name,
        "shipping_address": shipping_address})
    if isinstance(result.get("data"), dict):
        result["data"]["shipping_address"] = shipping_address  # echoed for the customer reply
    return result


def track_order(order_id: int) -> Dict[str, Any]:
    """Look up the current status of an order by its number.

    Args:
        order_id: The numeric order number, e.g. 104.

    Returns:
        The order in "data" (id, status, total_price, items) or "error" if not found.
    """
    return _call("GET", f"/orders/{int(order_id)}")


def cancel_order(order_id: int) -> Dict[str, Any]:
    """Cancel an active order and automatically return the reserved quantities to stock.

    Args:
        order_id: The numeric order number to cancel.

    Returns:
        The cancelled order in "data", or "error" if it does not exist or cannot be cancelled.
    """
    current = _call("GET", f"/orders/{int(order_id)}")
    if "error" in current:
        return current
    status = str(current["data"].get("status", "")).lower()
    if status in ("cancelled", "delivered"):
        return {"error": f"Order {int(order_id)} is already '{status}' and cannot be cancelled.",
                "status_code": 409}
    return _call("PUT", f"/orders/{int(order_id)}/cancel")


ALL_TOOLS = [
    list_categories, search_products, get_product_details, get_customer_cart, add_item_to_cart,
    remove_cart_item, clear_customer_cart, checkout_cart, track_order, cancel_order,
]