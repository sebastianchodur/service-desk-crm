"""Outbound webhooks: signed JSON events with retries.

An event is stored as one delivery row per subscribed webhook, in the same transaction
as the change that caused it, so nothing is lost if the process stops. A background
loop sends due deliveries. A failed attempt is retried after 30 s, 2 min, 10 min and
1 h; after the fifth failed attempt the delivery is marked failed and can be retried
by hand.

Signature: header `X-CRM-Signature: t=<unix time>,v1=<hex>` where v1 is
HMAC-SHA256(secret, "<t>.<raw body>"). The receiver recomputes it and rejects old
timestamps, which also stops replays.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from crm import clock
from crm.demo import public_demo
from crm.models import Agent, Company, Department, Ticket, Webhook, WebhookDelivery

EVENTS = {
    "ticket.created": "Nový tiket",
    "ticket.escalated": "Eskalovaný tiket",
    "ticket.resolved": "Vyriešený tiket",
    "call.reviewed": "Ohodnotený obchodný hovor",
    "candidate.applied": "Nový uchádzač o prácu",
    "candidate.stage_changed": "Uchádzač v ďalšej fáze náboru",
    "knowledge.gap": "Otázka, na ktorú znalostná báza nemá odpoveď",
    "voice.transferred": "Hlasový asistent prepojil hovor na človeka",
    "approval.requested": "Žiadosť čaká na schválenie",
    "approval.decided": "Žiadosť bola schválená alebo zamietnutá",
    "webhook.test": "Testovacia udalosť",
}
RETRY_AFTER = [
    timedelta(seconds=30),
    timedelta(minutes=2),
    timedelta(minutes=10),
    timedelta(hours=1),
]
MAX_ATTEMPTS = len(RETRY_AFTER) + 1
TIMEOUT_S = 5
PUBLIC_URL = os.environ.get("CRM_PUBLIC_URL", "http://localhost:8020")


@dataclass
class Response:
    code: int | None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.code is not None and 200 <= self.code < 300


Sender = Callable[[str, bytes, dict[str, str]], Response]


def new_secret() -> str:
    return "whsec_" + secrets.token_hex(16)


def sign(secret: str, timestamp: int, body: bytes) -> str:
    msg = f"{timestamp}.".encode() + body
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


def verify(secret: str, header: str, body: bytes, now: int, tolerance_s: int = 300) -> bool:
    """What a receiver does. Used in tests; n8n runs the same check in JavaScript."""
    parts = dict(p.split("=", 1) for p in header.split(",") if "=" in p)
    try:
        ts = int(parts["t"])
    except (KeyError, ValueError):
        return False
    if abs(now - ts) > tolerance_s:
        return False
    return hmac.compare_digest(sign(secret, ts, body), parts.get("v1", ""))


def http_post(url: str, body: bytes, headers: dict[str, str]) -> Response:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            return Response(r.status)
    except urllib.error.HTTPError as e:
        return Response(e.code, f"HTTP {e.code}")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        reason = getattr(e, "reason", e)
        return Response(None, str(reason)[:300])


def ticket_data(s: Session, t: Ticket) -> dict[str, Any]:
    dept = s.get(Department, t.department_id)
    company = s.get(Company, t.company_id) if t.company_id else None
    assignee = s.get(Agent, t.assignee_id) if t.assignee_id else None
    return {
        "id": t.id,
        "number": t.number,
        "subject": t.subject,
        "status": t.status,
        "priority": t.priority,
        "category": t.category,
        "channel": t.channel,
        "department": dept.code if dept else None,
        "department_name": dept.name if dept else None,
        "company": company.name if company else None,
        "company_tier": company.tier if company else None,
        "assignee": assignee.name if assignee else None,
        "escalated": t.escalated,
        "resolution_due": t.resolution_due.isoformat(),
        "url": f"{PUBLIC_URL}/#/tickets/{t.id}",
    }


def emit(s: Session, event: str, data: dict[str, Any], only: int | None = None) -> int:
    """Queue the event for every active webhook subscribed to it. Returns how many."""
    now = clock.now()
    hooks = s.scalars(select(Webhook).where(Webhook.active.is_(True))).all()
    n = 0
    for h in hooks:
        if (only is not None and h.id != only) or (only is None and event not in h.events):
            continue
        s.add(
            WebhookDelivery(
                webhook_id=h.id,
                event=event,
                payload={"event": event, "created_at": now.isoformat(), "data": data},
                status="pending",
                next_attempt_at=now,
                created_at=now,
            )
        )
        n += 1
    return n


def emit_ticket(s: Session, event: str, t: Ticket) -> int:
    s.flush()
    return emit(s, event, ticket_data(s, t))


def deliver(s: Session, d: WebhookDelivery, send: Sender = http_post) -> WebhookDelivery:
    hook = s.get(Webhook, d.webhook_id)
    now = clock.now()
    if hook is None:
        d.status, d.error, d.next_attempt_at = "failed", "Webhook neexistuje", None
        return d
    body = json.dumps({"id": f"dlv_{d.id}", **d.payload}, ensure_ascii=False).encode()
    ts = int(now.timestamp())
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "VektraCRM-Webhooks/1.0",
        "X-CRM-Event": d.event,
        "X-CRM-Delivery": str(d.id),
        "X-CRM-Signature": f"t={ts},v1={sign(hook.secret, ts, body)}",
    }
    r = send(hook.url, body, headers)
    d.attempts += 1
    d.response_code, d.error = r.code, r.error
    if r.ok:
        d.status, d.delivered_at, d.next_attempt_at = "delivered", now, None
    elif d.attempts >= MAX_ATTEMPTS:
        d.status, d.next_attempt_at = "failed", None
    else:
        d.status, d.next_attempt_at = "pending", now + RETRY_AFTER[d.attempts - 1]
    return d


def dispatch_due(s: Session, send: Sender = http_post, limit: int = 20) -> int:
    """Send deliveries whose time has come. Returns how many were attempted."""
    if public_demo():  # the internet copy never calls other servers
        return 0
    now = clock.now()
    due = s.scalars(
        select(WebhookDelivery)
        .where(WebhookDelivery.status == "pending", WebhookDelivery.next_attempt_at <= now)
        .order_by(WebhookDelivery.next_attempt_at)
        .limit(limit)
    ).all()
    for d in due:
        deliver(s, d, send)
        s.commit()
    return len(due)


def seed_hooks(s: Session, now: datetime) -> None:
    """One webhook pointing at the bundled n8n workflow, off until n8n runs."""
    url = os.environ.get("CRM_N8N_WEBHOOK_URL", "http://localhost:5678/webhook/crm-events")
    s.add(
        Webhook(
            name="n8n: oznámenia o eskaláciách",
            url=url,
            secret=os.environ.get("CRM_WEBHOOK_SECRET") or new_secret(),
            events=["ticket.created", "ticket.escalated", "ticket.resolved"],
            active=os.environ.get("CRM_N8N_ENABLED") == "1",
            created_at=now,
        )
    )
