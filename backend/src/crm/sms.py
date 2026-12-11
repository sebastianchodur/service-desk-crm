"""Simulated SMS gateway: encoding, segments, price, delivery states.

Nothing is sent. A message moves queued -> sent -> delivered as time passes, so the
delivery log changes while you watch it. Numbers that cannot exist fail at once, and
numbers ending in 99 fail at the operator (to show what a failed delivery looks like).
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timedelta

GSM7 = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
GSM7_EXT = set("^{}\\[~]|€")
PRICE_PER_SEGMENT_EUR = 0.045
SENT_AFTER = timedelta(seconds=2)
DELIVERED_AFTER = timedelta(seconds=6)
PHONE_RE = re.compile(r"^\+42[01]\d{9}$")


def encoding(text: str) -> str:
    return "GSM-7" if all(c in GSM7 or c in GSM7_EXT for c in text) else "UCS-2"


def segments(text: str) -> int:
    if not text:
        return 1
    if encoding(text) == "GSM-7":
        units = sum(2 if c in GSM7_EXT else 1 for c in text)
        return 1 if units <= 160 else math.ceil(units / 153)
    units = sum(2 if ord(c) > 0xFFFF else 1 for c in text)
    return 1 if units <= 70 else math.ceil(units / 67)


def price(text: str) -> float:
    return round(segments(text) * PRICE_PER_SEGMENT_EUR, 3)


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"[^\d+]", "", raw)
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    if digits.startswith("0") and len(digits) == 10:
        digits = "+421" + digits[1:]
    return digits


def validate_phone(phone: str) -> str | None:
    """Return an error message, or None when the number looks valid."""
    if not PHONE_RE.match(phone):
        return "Neplatné číslo (očakáva sa +421 alebo +420 a 9 číslic)"
    return None


def progress(
    status: str, phone: str, created: datetime, now: datetime
) -> tuple[str, datetime | None, datetime | None, str | None]:
    """Delivery state at time `now` for an outbound message created at `created`.

    Returns (status, sent_at, delivered_at, error).
    """
    if status in {"failed", "received"}:
        return status, None, None, None
    sent_at = created + SENT_AFTER
    done_at = created + DELIVERED_AFTER
    if now < sent_at:
        return "queued", None, None, None
    if now < done_at:
        return "sent", sent_at, None, None
    if phone.endswith("99"):
        return "failed", sent_at, None, "Účastník nedostupný u operátora"
    return "delivered", sent_at, done_at, None
