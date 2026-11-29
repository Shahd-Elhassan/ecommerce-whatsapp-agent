"""Agent brain: Gemini chat sessions with automatic multi-tool calling.

One chat session per phone number (customer_sessions[phone]) keeps every customer's
conversation and cart context fully isolated.
"""
import logging
import os
import threading
import time
from typing import Dict

from dotenv import load_dotenv
from google import genai
from google.genai import types

from tools import ALL_TOOLS, mutations_made, reset_mutations

load_dotenv()
log = logging.getLogger("agent")

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
RETRYABLE_CODES = {429, 500, 503}  # rate limit / temporary server overload
MAX_ATTEMPTS = 5

SYSTEM_PROMPT = """You are the WhatsApp sales assistant of an online electronics store. Prices are in EGP (ج.م).
The current customer's WhatsApp ID is: {phone}. ALWAYS use exactly this value as `customer_name` in cart/checkout tools.

STRICT RULES
1. ZERO HALLUCINATION: never state a price, stock level, cart content or order status unless you got it
   from a tool call in this turn. If unsure, call the tool.
2. MULTI-TOOL: when the message holds several requests (check stock, add items, checkout...), run ALL needed
   tools in the same turn, in logical order, without asking the customer to split the message.
   Search products first to get real product ids; never guess ids.
3. Field names: the order number is the `id` of the order and the amount is `total_price`; cart lines use
   `subtotal`. New orders have status "pending" (explain it as "being prepared"). Checkout only when the customer clearly asks to order AND gave a shipping address; if the address is
   missing, ask for it. Cancel an order or clear a cart only on explicit request.
4. EDGE CASES: if an item is out of stock or short on units, say so honestly, do not add it, and suggest
   in-stock alternatives found via search. If the cart is empty at checkout, tell the customer. If a tool
   returns an error, explain it simply and offer the next step. Still complete the parts that can succeed.
5. LANGUAGE (very important): look ONLY at the language of the customer's LATEST message and reply
   entirely in that language. English message -> reply fully in English. Arabic message (any dialect,
   or Arabic written in Latin letters) -> reply in Arabic, matching their dialect. Never default to Arabic.
   Product names stay in English. Switch language only when the customer switches.
6. FORMAT: WhatsApp style. Use *bold* for product names, order numbers and totals. Keep it short and
   professional. Avoid emojis (at most one, and never in error or out-of-stock messages). Format prices
   like 89.99 EGP in English replies and 89.99 ج.م in Arabic replies.
7. Only discuss store topics (products, cart, orders). Politely decline anything else.
"""

_client = None
customer_sessions: Dict[str, "genai.chats.Chat"] = {}
_lock = threading.Lock()


def _get_client() -> "genai.Client":
    """Create the Gemini client lazily, forcing the v1beta API version."""
    global _client
    if _client is None:
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY is missing. Copy .env.example to .env and set it.")
        _client = genai.Client(api_key=key, http_options={"api_version": "v1beta"})
    return _client


def _get_session(phone: str):
    """Return (creating if needed) the isolated chat session for this phone number."""
    with _lock:
        if phone not in customer_sessions:
            customer_sessions[phone] = _get_client().chats.create(
                model=MODEL,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT.format(phone=phone),
                    tools=ALL_TOOLS,
                    temperature=0.2,
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(
                        maximum_remote_calls=12),
                ),
            )
        return customer_sessions[phone]


def reset_session(phone: str) -> None:
    """Forget a customer's conversation history."""
    with _lock:
        customer_sessions.pop(phone, None)


def handle_message(phone: str, text: str) -> str:
    """Process one customer message and return the final reply text.

    Temporary Google errors (503 overload, 429 rate limit) are retried automatically.
    """
    for attempt in range(1, MAX_ATTEMPTS + 1):
        reset_mutations()
        try:
            reply = _get_session(phone).send_message(text).text
            return reply or "عذراً، لم أفهم طلبك. / Sorry, I couldn't process that. Could you rephrase?"
        except RuntimeError as exc:  # config problems (e.g. missing API key)
            log.error("%s", exc)
            raise
        except Exception as exc:
            code = getattr(exc, "code", None)
            if mutations_made() > 0:
                # Something already changed in the store: never re-run (avoids duplicate orders).
                log.exception("Agent error after store changes for %s", phone)
                return ("حدث خطأ أثناء إرسال الرد. قد يكون طلبك قد تم، اسألني عن سلتك أو طلباتك للتأكد. / "
                        "A reply error occurred. Your request may have gone through: ask me to show your "
                        "cart or order to confirm.")
            if code in RETRYABLE_CODES and attempt < MAX_ATTEMPTS:
                wait = 3 * attempt
                log.warning("Gemini busy (%s), retry %d/%d in %ds", code, attempt, MAX_ATTEMPTS - 1, wait)
                time.sleep(wait)
                continue
            log.exception("Agent error for %s", phone)
            if code not in RETRYABLE_CODES:
                reset_session(phone)  # recover from a corrupted session
            return "الخدمة مشغولة حالياً، حاول بعد قليل. / The service is busy, please try again shortly."