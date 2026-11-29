# WhatsApp AI Sales Agent for E-Commerce (Multi-Tool Calling)

An autonomous WhatsApp agent that understands Arabic and English, manages carts, places, tracks and cancels
orders, and relies **only on real backend data** (zero hallucination).

**Stack:** FastAPI, SQLite (SQLAlchemy), Gemini 2.5 (`google-genai`, `v1beta`), neonize (WhatsApp)

The `backend/` folder is the **official Starter Backend Repository, unchanged**.

## Architecture

```
WhatsApp --> bot.py (neonize) --> agent.py (Gemini chat per phone) --> tools.py (10 tools) --> backend/ (FastAPI + SQLite)
                                        ^
               simulate_chat.py --------+   (terminal testing, no phone needed)
```

| Layer | File | Role |
|---|---|---|
| Ingress | `bot.py` | Receives/sends WhatsApp messages, QR pairing |
| Reasoner | `agent.py` | Gemini with automatic function calling; `customer_sessions[phone]` isolates every customer |
| Tools | `tools.py` | 10 typed, documented functions calling the REST API |
| Backend | `backend/` | Catalog, cart, checkout (real stock deduction), orders, cancel (stock restore) |

**Multi-tool in one turn:** one message asking to check a keyboard and a mouse, add one of each and check out
to "Cairo - Maadi" triggers `search_products` x2, `add_item_to_cart` x2, `checkout_cart`, then one unified reply.

## Setup

```bash
# 1. Install
git clone <your-repo-url> && cd ecommerce-whatsapp-agent
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Configure
cp .env.example .env        # then put your GEMINI_API_KEY inside

# 3. Create + seed the database, then start the backend (terminal 1)
cd backend
python seed_data.py
uvicorn main:app --reload --port 8000                   # API docs: http://localhost:8000/docs

# 4a. Test in the terminal (terminal 2, from the project root)
python simulate_chat.py 201000000001

# 4b. Or run the live WhatsApp bot (terminal 2, from the project root)
python bot.py               # scan the QR: WhatsApp > Linked devices > Link a device
```

Run tests: `pytest -q`

## Tools

| # | Tool | Endpoint |
|---|---|---|
| 1 | `list_categories()` | `GET /categories` |
| 2 | `search_products(keyword, category_id, in_stock_only)` | `GET /products` |
| 3 | `get_product_details(product_id)` | `GET /products/{id}` |
| 4 | `get_customer_cart(customer_name)` | `GET /cart/{name}` |
| 5 | `add_item_to_cart(customer_name, product_id, quantity=1)` | `POST /cart/items` |
| 6 | `remove_cart_item(item_id)` | `DELETE /cart/items/{id}` |
| 7 | `clear_customer_cart(customer_name)` | `DELETE /cart/{name}` |
| 8 | `checkout_cart(customer_name, shipping_address)` | `POST /orders/checkout` |
| 9 | `track_order(order_id)` | `GET /orders/{id}` |
| 10 | `cancel_order(order_id)` | `PUT /orders/{id}/cancel` |

## Governance rules implemented

- **Zero hallucination:** prices, stock and order data come only from tool results.
- **`v1beta`:** client created with `http_options={"api_version": "v1beta"}`.
- **Session isolation:** one Gemini chat per phone in `customer_sessions[phone]`; the phone is injected into the system prompt and used as `customer_name`.
- **Language and format:** replies in the customer's language, `*bold*` for products/orders, minimal emoji.
- **Critical cases:** out-of-stock items refused with in-stock alternatives, empty-cart checkout reported, cancelling restores stock and a second cancel is rejected (no double restore).
- **Clean config:** secrets live in `.env` (git-ignored); DB and WhatsApp session files are git-ignored too.

## Notes

- The starter backend has no `shipping_address` column, so `checkout_cart` sends it with the request and returns it in the tool result for the agent's confirmation message; it is not stored in the database.
- The starter backend creates orders with status `pending`.

## Demo script (3-5 min video)

1. Run `python seed_data.py`, start the backend, open `/docs`, show Mechanical Keyboard stock (12).
2. Run `bot.py` and scan the QR code.
3. Send a Franco-Arabic message such as the example in the project spec (keyboard + mouse + checkout to Cairo - Maadi).
4. Refresh `/products/1` (stock is now 11) and open the new order at `/orders/{id}`.
5. Optional: ask the bot to cancel the order; stock returns to 12.
