"""Live WhatsApp gateway using neonize. Scan the QR code printed in the terminal."""
import logging

from neonize.client import NewClient
from neonize.events import ConnectedEv, MessageEv, PairStatusEv

from agent import handle_message

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("bot")

client = NewClient("whatsapp_session.sqlite3")


@client.event(ConnectedEv)
def on_connected(_: NewClient, __: ConnectedEv) -> None:
    log.info("WhatsApp connected. The agent is live.")


@client.event(PairStatusEv)
def on_pair(_: NewClient, event: PairStatusEv) -> None:
    log.info("Paired as %s", event.ID.User)


@client.event(MessageEv)
def on_message(cl: NewClient, event: MessageEv) -> None:
    """Route each incoming text to the agent; the sender's number isolates the session."""
    source = event.Info.MessageSource
    if source.IsFromMe or source.IsGroup:
        return
    msg = event.Message
    text = (msg.conversation or msg.extendedTextMessage.text or "").strip()
    if not text:
        return
    phone = source.Sender.User
    log.info("<- %s: %s", phone, text)
    reply = handle_message(phone, text)
    log.info("-> %s: %s", phone, reply)
    cl.send_message(source.Chat, reply)


if __name__ == "__main__":
    client.connect()
