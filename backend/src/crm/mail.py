"""Real e-mail through a mail server, used when CRM_SMTP_HOST is set.

Outgoing: e-mails the CRM sends are stored as `queued` and a background loop hands
them to the SMTP server (in Docker that is Mailpit, which keeps every message and
never delivers outside).

Incoming: the loop reads new messages from the Mailpit HTTP API. A message addressed
to a department mailbox goes through the same path as any inbound e-mail: a reply
with [TK-…] in the subject joins its ticket, otherwise routing rules may create a
new ticket. Mailpit has no IMAP; with a real provider only `MailpitInbox` would be
swapped for an IMAP or provider-API reader.

Without CRM_SMTP_HOST nothing here runs and e-mails stay inside the demo database.
"""

from __future__ import annotations

import json
import os
import smtplib
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid, parseaddr
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from crm import clock

_suppressed = False


@dataclass
class Status:
    last_poll: datetime | None = None
    last_error: str | None = None
    received: int = 0
    errors: list[str] = field(default_factory=list)


status = Status()


def smtp_host() -> str | None:
    return os.environ.get("CRM_SMTP_HOST") or None


def smtp_port() -> int:
    return int(os.environ.get("CRM_SMTP_PORT", "1025"))


def mailpit_api() -> str | None:
    return os.environ.get("CRM_MAILPIT_API") or None


def enabled() -> bool:
    return smtp_host() is not None


def should_queue() -> bool:
    return enabled() and not _suppressed


@contextmanager
def suppressed() -> Iterator[None]:
    """Seed data is history: it must not be sent."""
    global _suppressed
    old, _suppressed = _suppressed, True
    try:
        yield
    finally:
        _suppressed = old


# ---- outgoing ------------------------------------------------------------------------------
def build_message(
    from_addr: str, to: str, cc: str, subject: str, body: str, msg_id: str | None = None
) -> EmailMessage:
    m = EmailMessage()
    m["From"] = from_addr
    m["To"] = to
    if cc:
        m["Cc"] = cc
    m["Subject"] = subject
    m["Date"] = format_datetime(clock.now().astimezone())
    m["Message-ID"] = msg_id or make_msgid(domain="crm.vektra.demo")
    m.set_content(body)
    return m


def smtp_send(m: EmailMessage) -> None:
    host = smtp_host()
    if host is None:
        raise RuntimeError("CRM_SMTP_HOST nie je nastavený")
    with smtplib.SMTP(host, smtp_port(), timeout=5) as conn:
        conn.send_message(m)


def send_queued(s: Session, limit: int = 20) -> int:
    from crm.models import Email

    rows = s.scalars(select(Email).where(Email.transport == "queued").limit(limit)).all()
    for e in rows:
        m = build_message(e.from_addr, e.to_addr, e.cc, e.subject, e.body)
        try:
            smtp_send(m)
            e.transport, e.transport_error = "smtp", None
            e.external_id = str(m["Message-ID"])
        except (OSError, smtplib.SMTPException) as err:
            e.transport, e.transport_error = "smtp_failed", str(err)[:300]
        s.commit()
    return len(rows)


# ---- incoming ------------------------------------------------------------------------------
class MailpitInbox:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")

    def _get(self, path: str) -> Any:
        with urllib.request.urlopen(self.base + path, timeout=5) as r:
            return json.load(r)

    def latest(self, limit: int = 100) -> list[dict[str, Any]]:
        data = self._get(f"/api/v1/messages?limit={limit}")
        return list(data.get("messages") or [])

    def text(self, mailpit_id: str) -> str:
        return str(self._get(f"/api/v1/message/{mailpit_id}").get("Text") or "")


def poll_inbound(s: Session, inbox: MailpitInbox | None = None) -> int:
    """Turn new messages for department mailboxes into CRM e-mails. Returns how many."""
    from crm.api.comms import receive_email
    from crm.models import Department, Email

    if inbox is None:
        api = mailpit_api()
        if api is None:
            return 0
        inbox = MailpitInbox(api)
    boxes = {d.mailbox.lower(): d for d in s.scalars(select(Department))}
    new = 0
    for msg in reversed(inbox.latest()):  # oldest first
        sender = (msg.get("From") or {}).get("Address", "").lower()
        if sender in boxes:
            continue  # our own outgoing mail
        to = [a.get("Address", "").lower() for a in (msg.get("To") or [])]
        dept = next((boxes[a] for a in to if a in boxes), None)
        if dept is None:
            continue  # e.g. n8n notifications for people, not for a mailbox
        ext = f"mailpit:{msg['ID']}"
        if s.scalar(select(Email.id).where(Email.external_id == ext)):
            continue
        name = (msg.get("From") or {}).get("Name") or ""
        receive_email(
            s,
            from_name=name,
            from_addr=sender,
            dept=dept,
            subject=str(msg.get("Subject") or "(bez predmetu)"),
            body=inbox.text(msg["ID"]).strip(),
            transport="mailpit",
            external_id=ext,
        )
        s.commit()
        new += 1
    status.received += new
    return new


def tick(s: Session) -> None:
    """One round of the background loop."""
    if not enabled():
        return
    try:
        send_queued(s)
        poll_inbound(s)
        status.last_error = None
    except (OSError, urllib.error.URLError, ValueError) as e:
        status.last_error = str(e)[:300]
        s.rollback()
    status.last_poll = clock.now()


def customer_message(
    from_name: str, from_addr: str, to: str, subject: str, body: str
) -> EmailMessage:
    """What a customer's mail client would send; used by the demo button and script."""
    name, addr = parseaddr(f"{from_name} <{from_addr}>")
    return build_message(f"{name} <{addr}>", to, "", subject, body)
