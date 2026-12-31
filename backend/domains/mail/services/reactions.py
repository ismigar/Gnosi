"""Translate a standalone Gnosi reaction reply into interoperable mail parts."""

from __future__ import annotations

import json
import re
from email.message import Message
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

# Match only the complete markup produced by the reaction picker. A quoted
# reaction in an ordinary reply must never turn that reply into a reaction.
_REACTION = re.compile(r'<span data-gnosi-reaction="1">(👍|❤️|🎉|😂|😮|😢)</span>')


def reaction_emoji(body: str) -> str | None:
    match = _REACTION.fullmatch(body)
    return match[1] if match else None


def set_reply_headers(msg: Message, parent: str | None) -> bool:
    if not parent or not parent.isascii() or not re.fullmatch(r"[^<>\s@]+@[^<>\s@]+", parent):
        return False
    msg["In-Reply-To"] = msg["References"] = f"<{parent}>"
    return True


def reaction_message(emoji: str, parent: str | None) -> Message:
    """Build RFC 9078 and Gmail alternatives with a readable HTML fallback."""
    msg = MIMEMultipart("alternative")
    if not set_reply_headers(msg, parent):
        # No RFC Message-ID: a reply is still readable, but cannot be attached
        # to a specific message by a client that aggregates reactions.
        return MIMEText(emoji, "plain", "utf-8")
    plain = MIMEText(emoji + "\r\n", "plain", "utf-8")
    plain.add_header("Content-Disposition", "reaction")
    msg.attach(plain)
    data = json.dumps({"version": 1, "emoji": emoji}, ensure_ascii=False)
    msg.attach(MIMEText(data, "vnd.google.email-reaction+json", "utf-8"))
    msg.attach(MIMEText(f"<span>{emoji}</span>", "html", "utf-8"))
    return msg
