"""Outbound webhooks: signing, queueing on ticket events, retries and the API."""

from __future__ import annotations

import json
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from crm import webhooks
from crm.db import Database
from crm.models import Webhook, WebhookDelivery
from tests.conftest import as_user

ADMIN, AGENT_TECH = 1, 4


class FakeReceiver:
    """Collects requests and answers with the codes it is given, then 200."""

    def __init__(self, codes: list[int | None] | None = None) -> None:
        self.codes = list(codes or [])
        self.calls: list[tuple[str, bytes, dict[str, str]]] = []

    def __call__(self, url: str, body: bytes, headers: dict[str, str]) -> webhooks.Response:
        self.calls.append((url, body, headers))
        code = self.codes.pop(0) if self.codes else 200
        return webhooks.Response(code, None if code else "connection refused")


def test_signature_round_trip_and_rejections() -> None:
    body = b'{"event":"ticket.created"}'
    header = f"t=1000,v1={webhooks.sign('whsec_x', 1000, body)}"
    assert webhooks.verify("whsec_x", header, body, now=1100)
    assert not webhooks.verify("whsec_y", header, body, now=1100)  # wrong secret
    assert not webhooks.verify("whsec_x", header, body + b" ", now=1100)  # changed body
    assert not webhooks.verify("whsec_x", header, body, now=2000)  # too old, a replay
    assert not webhooks.verify("whsec_x", "garbage", body, now=1000)


def _db(client: TestClient) -> Session:
    db: Database = client.app.state.db  # type: ignore[attr-defined]
    return db.sessions()


def _hook(client: TestClient, events: list[str]) -> dict[str, Any]:
    r = client.post(
        "/api/integrations/webhooks",
        json={"name": "Test", "url": "http://receiver.test/hook", "events": events},
        headers=as_user(ADMIN),
    )
    assert r.status_code == 200, r.text
    data: dict[str, Any] = r.json()
    return data


def test_only_admin_creates_webhooks(client: TestClient) -> None:
    body = {"name": "Iný systém", "url": "http://x.test", "events": ["ticket.created"]}
    r = client.post("/api/integrations/webhooks", json=body, headers=as_user(AGENT_TECH))
    assert r.status_code == 403
    bad = {**body, "events": ["ticket.deleted"]}
    assert (
        client.post("/api/integrations/webhooks", json=bad, headers=as_user(ADMIN)).status_code
        == 422
    )


def test_new_ticket_is_queued_signed_and_delivered(client: TestClient) -> None:
    hook = _hook(client, ["ticket.created"])
    assert hook["secret"].startswith("whsec_")  # shown in full once
    listed = client.get("/api/integrations/webhooks").json()["items"]
    assert next(h for h in listed if h["id"] == hook["id"])["secret"].startswith("…")

    t = client.post(
        "/api/tickets",
        json={"subject": "Nefunguje VPN", "body": "Od rána.", "department_id": 3},
        headers=as_user(ADMIN),
    ).json()
    receiver = FakeReceiver()
    with _db(client) as s:
        assert webhooks.dispatch_due(s, receiver) >= 1
        d = s.scalars(select(WebhookDelivery).where(WebhookDelivery.webhook_id == hook["id"])).one()
        assert d.status == "delivered" and d.attempts == 1

    _url, body, headers = next(c for c in receiver.calls if c[0] == "http://receiver.test/hook")
    payload = json.loads(body)
    assert payload["event"] == "ticket.created"
    assert payload["data"]["number"] == t["number"] and payload["data"]["department"] == "IT"
    sig = headers["X-CRM-Signature"]
    ts = int(sig.split(",")[0][2:])
    assert webhooks.verify(hook["secret"], sig, body, now=ts)
    client.patch(
        f"/api/integrations/webhooks/{hook['id']}", json={"active": False}, headers=as_user(ADMIN)
    )


def test_failed_delivery_is_retried_with_backoff_then_gives_up(client: TestClient) -> None:
    hook = _hook(client, ["webhook.test"])
    with _db(client) as s:
        webhooks.emit(s, "webhook.test", {"n": 1}, only=hook["id"])
        s.commit()
        d = s.scalars(select(WebhookDelivery).where(WebhookDelivery.webhook_id == hook["id"])).one()
        receiver = FakeReceiver([500, None, 500, 503, 502])
        webhooks.deliver(s, d, receiver)
        assert d.status == "pending" and d.attempts == 1 and d.response_code == 500
        assert d.next_attempt_at is not None
        first_gap = (d.next_attempt_at - d.created_at).total_seconds()
        assert 25 <= first_gap <= 40
        for _ in range(4):
            webhooks.deliver(s, d, receiver)
        assert d.status == "failed" and d.attempts == webhooks.MAX_ATTEMPTS
        assert d.next_attempt_at is None
        h = s.get(Webhook, hook["id"])
        assert h is not None
        h.active = False
        s.commit()


def test_escalation_and_resolution_emit_events(client: TestClient) -> None:
    hook = _hook(client, ["ticket.escalated", "ticket.resolved"])
    t = client.post(
        "/api/tickets",
        json={"subject": "Faktúra nesedí", "body": "Prosím o kontrolu.", "department_id": 2},
        headers=as_user(ADMIN),
    ).json()
    client.post(
        f"/api/tickets/{t['id']}/escalate",
        json={"department_id": 5, "reason": "Patrí na fakturáciu"},
        headers=as_user(ADMIN),
    )
    client.patch(f"/api/tickets/{t['id']}", json={"status": "resolved"}, headers=as_user(ADMIN))
    with _db(client) as s:
        events = s.scalars(
            select(WebhookDelivery.event).where(WebhookDelivery.webhook_id == hook["id"])
        ).all()
    assert sorted(events) == ["ticket.escalated", "ticket.resolved"]


def test_seeded_n8n_webhook_is_off_by_default(client: TestClient) -> None:
    hooks = client.get("/api/integrations/webhooks").json()["items"]
    n8n = next(h for h in hooks if h["name"].startswith("n8n"))
    assert n8n["active"] is False and "ticket.escalated" in n8n["events"]
