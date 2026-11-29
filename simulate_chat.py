"""Terminal chat simulator: test the agent + tools without WhatsApp.

Usage:  python simulate_chat.py [phone_number]
Commands:  /reset  clear this phone's session   |   /exit  quit
"""
import sys

from agent import handle_message, reset_session


def main() -> None:
    phone = sys.argv[1] if len(sys.argv) > 1 else "201000000001"
    print(f"Simulated WhatsApp chat as {phone}. Type /exit to quit, /reset to clear history.\n")
    while True:
        try:
            text = input("You  > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            continue
        if text == "/exit":
            break
        if text == "/reset":
            reset_session(phone)
            print("[session reset]\n")
            continue
        print(f"Agent> {handle_message(phone, text)}\n")


if __name__ == "__main__":
    main()
