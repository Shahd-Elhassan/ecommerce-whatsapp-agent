# WhatsApp AI Sales Agent

An autonomous customer-service agent that sells through WhatsApp. It understands Arabic and English, manages carts, places, tracks and cancels orders, and answers only from live store data. One customer message can trigger several backend actions in a single turn.

**Stack:** Python · FastAPI · SQLite / SQLAlchemy · Google Gemini (function calling, `v1beta`) · neonize (WhatsApp)

**Demo video:** [Watch the 5-minute walkthrough](*REMOVED*)

## Example

A single message asking about two products, adding one of each to the cart and checking out:

> Do you have the Mechanical Keyboard and Gaming Mouse? Add one of each and checkout to Cairo - Maadi

The agent runs the tools in order within one turn:

```
search_products("Mechanical Keyboard")  ->  in stock
search_products("Gaming Mouse")         ->  in stock
add_item_to_cart(product 1, qty 1)
add_item_to_cart(product 2, qty 1)
checkout_cart("Cairo - Maadi")          ->  order created, stock deducted
```

and replies with one confirmation containing the real prices, order number and total.

## Architecture

```
WhatsApp --> bot.py --> agent.py --> tools.py --> backend/ (FastAPI + SQLite)
 (neonize)   ingress    Gemini chat   10 tools     catalog, cart, orders, stock
                        per phone     (HTTP)
```

| Layer | File | Responsibility |
|---|---|---|
| Ingress | `bot.py` | WhatsApp connection (QR pairing), message routing |
| Reasoner | `agent.py` | Gemini chat sessions, system prompt, automatic function calling, retries |
| Tools | `tools.py` | 10 typed, documented functions wrapping the REST API |
| Backend | `backend/` | Store API: categories, products, cart, checkout, orders |

## Design decisions

- **No hallucinated data.** Prices, stock, cart contents and order status come only from tool results; the system prompt forbids answering from memory.
- **Session isolation.** One Gemini chat per sender in `customer_sessions[phone]`, so carts and conversations never mix.
- **Real inventory.** Checkout is all-or-nothing and deducts stock; cancelling restores it and a second cancel is rejected.
- **Safe retries.** Temporary Gemini errors (503/429) are retried with backoff, but never after a store-changing call has already succeeded, which prevents duplicate orders.
- **Graceful edge cases.** Out-of-stock items trigger in-stock alternatives, empty-cart checkout is reported, tool errors are explained to the customer.
- **Language matching.** Replies follow the language of the customer's latest message, formatted for WhatsApp (`*bold*`, minimal emoji).

## Getting started

Requires Python 3.11+ and a [Gemini API key](https://aistudio.google.com).

```bash
# 1. Install
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Configure
cp .env.example .env               # Windows: copy .env.example .env
# set GEMINI_API_KEY in .env
```

| Variable | Description |
|---|---|
| `GEMINI_API_KEY` | Gemini API key |
| `GEMINI_MODEL` | Model name, e.g. `gemini-3.5-flash-lite` (any model with function calling works) |
| `BACKEND_URL` | Store API address, default `http://127.0.0.1:8000` |

### 1. Start the store backend (terminal 1)

```bash
cd backend
python seed_data.py                # creates and seeds ecommerce.db (first run only)
uvicorn main:app --port 8000
```

Expected output: `Uvicorn running on http://127.0.0.1:8000`. Interactive API docs: <http://localhost:8000/docs>

### 2. Chat in the terminal (terminal 2)

Simulates a WhatsApp customer in the terminal, so the agent can be tested without a phone. Open a second terminal with the virtual environment active, in the project root:

python simulate_chat.py                 # default simulated customer
python simulate_chat.py 201000000002    # a specific simulated customer ID

Each customer ID has its own cart and conversation. Use `/reset` to clear the session and `/exit` to quit.

### 3. Connect WhatsApp (terminal 2)

```bash
python bot.py
```

Scan the QR code from *WhatsApp > Linked devices > Link a device*. Once the terminal shows `WhatsApp connected`, send messages to the linked number from another account. Group chats and the account's own messages are ignored. The session is stored locally in `whatsapp_session.sqlite3` (git-ignored); delete it to pair again. Use a dedicated number for testing.

## Tools

| Tool | Endpoint |
|---|---|
| `list_categories()` | `GET /categories` |
| `search_products(keyword, category_id, in_stock_only)` | `GET /products` |
| `get_product_details(product_id)` | `GET /products/{id}` |
| `get_customer_cart(customer_name)` | `GET /cart/{name}` |
| `add_item_to_cart(customer_name, product_id, quantity=1)` | `POST /cart/items` |
| `remove_cart_item(item_id)` | `DELETE /cart/items/{id}` |
| `clear_customer_cart(customer_name)` | `DELETE /cart/{name}` |
| `checkout_cart(customer_name, shipping_address)` | `POST /orders/checkout` |
| `track_order(order_id)` | `GET /orders/{id}` |
| `cancel_order(order_id)` | `PUT /orders/{id}/cancel` |

`customer_name` is the sender's WhatsApp ID, supplied by the agent from the session.

## Project structure

```
backend/            FastAPI store (main, models, database, schemas, seed_data)
tools.py            Agent tools
agent.py            Gemini agent and session management
bot.py              WhatsApp gateway
simulate_chat.py    Terminal simulator
tests/              Automated tests
```

## Testing

```bash
pytest -q
```

Covers the full purchase flow (cart, checkout, stock deduction, cancel, stock restore) and the edge cases: out-of-stock item, empty-cart checkout, unknown order, double cancel.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `404 ... model is no longer available` | Set a currently available model in `GEMINI_MODEL` |
| `503 ... high demand` | Temporary Gemini overload; retried automatically, or switch model |
| "Backend unreachable" | Start the store (step 1) |
| No QR code appears | Remove old linked devices and delete `whatsapp_session.sqlite3` |