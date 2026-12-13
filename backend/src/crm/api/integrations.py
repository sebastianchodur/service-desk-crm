"""Integrations: outbound webhooks (n8n) and their delivery log."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from crm import clock, mail, webhooks
from crm.api.core import DB, Me, audit, iso, require
from crm.demo import WEBHOOKS_OFF, public_demo
from crm.models import Email, Webhook, WebhookDelivery

router = APIRouter(prefix="/api/integrations", tags=["integrations"])


def hook_row(s: DB, h: Webhook, show_secret: bool = False) -> dict[str, Any]:
    counts = dict(
        s.execute(
            select(WebhookDelivery.status, func.count())
            .where(WebhookDelivery.webhook_id == h.id)
            .group_by(WebhookDelivery.status)
        ).all()
    )
    return {
        "id": h.id,
        "name": h.name,
        "url": h.url,
        "events": h.events,
        "active": h.active,
        "secret": h.secret if show_secret else f"…{h.secret[-4:]}",
        "created_at": iso(h.created_at),
        "delivered": counts.get("delivered", 0),
        "pending": counts.get("pending", 0),
        "failed": counts.get("failed", 0),
    }


def delivery_row(d: WebhookDelivery) -> dict[str, Any]:
    return {
        "id": d.id,
        "webhook_id": d.webhook_id,
        "event": d.event,
        "status": d.status,
        "attempts": d.attempts,
        "response_code": d.response_code,
        "error": d.error,
        "next_attempt_at": iso(d.next_attempt_at),
        "created_at": iso(d.created_at),
        "delivered_at": iso(d.delivered_at),
        "subject": d.payload.get("data", {}).get("number"),
    }


@router.get("/webhooks")
def list_hooks(s: DB, me: Me) -> dict[str, Any]:
    hooks = s.scalars(select(Webhook).order_by(Webhook.id)).all()
    return {"items": [hook_row(s, h) for h in hooks], "events": webhooks.EVENTS}


class HookIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    url: str = Field(pattern=r"^https?://", max_length=300)
    events: list[str] = Field(min_length=1)


def no_webhooks_in_public_demo() -> None:
    if public_demo():
        raise HTTPException(403, WEBHOOKS_OFF)


def _check_events(events: list[str]) -> None:
    unknown = [e for e in events if e not in webhooks.EVENTS]
    if unknown:
        raise HTTPException(422, f"Neznáma udalosť: {', '.join(unknown)}")


@router.post("/webhooks")
def create_hook(body: HookIn, s: DB, me: Me) -> dict[str, Any]:
    """The secret is shown in full only in this response."""
    require(me, "admin")
    no_webhooks_in_public_demo()
    _check_events(body.events)
    h = Webhook(
        name=body.name,
        url=body.url,
        events=body.events,
        secret=webhooks.new_secret(),
        active=True,
        created_at=clock.now(),
    )
    s.add(h)
    s.flush()
    audit(s, me, "webhook.created", "webhook", h.id, f"Webhook {h.name} na {h.url}")
    s.commit()
    return hook_row(s, h, show_secret=True)


class HookPatch(BaseModel):
    name: str | None = None
    url: str | None = Field(default=None, pattern=r"^https?://", max_length=300)
    events: list[str] | None = None
    active: bool | None = None


@router.patch("/webhooks/{hid}")
def patch_hook(hid: int, body: HookPatch, s: DB, me: Me) -> dict[str, Any]:
    require(me, "admin")
    no_webhooks_in_public_demo()
    h = s.get(Webhook, hid)
    if h is None:
        raise HTTPException(404, "Webhook neexistuje")
    if body.events is not None:
        _check_events(body.events)
        h.events = body.events
    if body.name:
        h.name = body.name
    if body.url:
        h.url = body.url
    if body.active is not None and body.active != h.active:
        h.active = body.active
        state = "zapnutý" if h.active else "vypnutý"
        audit(s, me, "webhook.toggled", "webhook", h.id, f"Webhook {h.name} {state}")
    s.commit()
    return hook_row(s, h)


@router.post("/webhooks/{hid}/test")
def test_hook(hid: int, s: DB, me: Me) -> dict[str, Any]:
    """Queue a test event and try to send it right away."""
    require(me, "admin")
    no_webhooks_in_public_demo()
    h = s.get(Webhook, hid)
    if h is None:
        raise HTTPException(404, "Webhook neexistuje")
    webhooks.emit(s, "webhook.test", {"message": "Test z CRM", "by": me.name}, only=h.id)
    s.flush()
    d = s.scalars(
        select(WebhookDelivery)
        .where(WebhookDelivery.webhook_id == h.id)
        .order_by(WebhookDelivery.id.desc())
    ).first()
    assert d is not None
    webhooks.deliver(s, d)
    s.commit()
    return delivery_row(d)


@router.get("/deliveries")
def list_deliveries(
    s: DB, me: Me, webhook_id: int | None = None, limit: int = 50
) -> dict[str, Any]:
    q = select(WebhookDelivery).order_by(WebhookDelivery.id.desc()).limit(min(limit, 200))
    if webhook_id:
        q = q.where(WebhookDelivery.webhook_id == webhook_id)
    return {"items": [delivery_row(d) for d in s.scalars(q)]}


@router.post("/deliveries/{did}/retry")
def retry_delivery(did: int, s: DB, me: Me) -> dict[str, Any]:
    require(me, "supervisor")
    d = s.get(WebhookDelivery, did)
    if d is None:
        raise HTTPException(404, "Doručenie neexistuje")
    d.status, d.next_attempt_at = "pending", clock.now()
    webhooks.deliver(s, d)
    s.commit()
    return delivery_row(d)


@router.get("/mail")
def mail_status(s: DB, me: Me) -> dict[str, Any]:
    counts = dict(s.execute(select(Email.transport, func.count()).group_by(Email.transport)).all())
    return {
        "enabled": mail.enabled(),
        "smtp": f"{mail.smtp_host()}:{mail.smtp_port()}" if mail.enabled() else None,
        "inbox_api": mail.mailpit_api(),
        "last_poll": iso(mail.status.last_poll),
        "last_error": mail.status.last_error,
        "sent": counts.get("smtp", 0),
        "queued": counts.get("queued", 0),
        "failed": counts.get("smtp_failed", 0),
        "received": counts.get("mailpit", 0),
    }


@router.post("/mail/retry-failed")
def retry_failed_mail(s: DB, me: Me) -> dict[str, int]:
    require(me, "supervisor")
    rows = s.scalars(select(Email).where(Email.transport == "smtp_failed")).all()
    for e in rows:
        e.transport, e.transport_error = "queued", None
    s.commit()
    return {"queued": len(rows)}
