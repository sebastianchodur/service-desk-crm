"""Public demo mode: the internet copy never calls servers someone else chooses."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from crm import webhooks
from crm.models import Webhook, WebhookDelivery
from tests.conftest import as_user

ADMIN = 1


@pytest.fixture
def public(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("CRM_PUBLIC_DEMO", "1")
    yield


def test_meta_says_public_demo(client: TestClient, public: None) -> None:
    assert client.get("/api/meta", headers=as_user(ADMIN)).json()["public_demo"] is True


def test_webhooks_cannot_be_added_changed_or_tested(client: TestClient, public: None) -> None:
    new = {"name": "Môj server", "url": "https://example.org/hook", "events": ["ticket.created"]}
    r = client.post("/api/integrations/webhooks", json=new, headers=as_user(ADMIN))
    assert r.status_code == 403 and "verejnom deme" in r.json()["detail"]
    hooks = client.get("/api/integrations/webhooks", headers=as_user(ADMIN)).json()["items"]
    hid = hooks[0]["id"]
    r = client.patch(
        f"/api/integrations/webhooks/{hid}",
        json={"url": "http://169.254.169.254/", "active": True},
        headers=as_user(ADMIN),
    )
    assert r.status_code == 403
    assert (
        client.post(f"/api/integrations/webhooks/{hid}/test", headers=as_user(ADMIN)).status_code
        == 403
    )


def test_queued_deliveries_are_never_sent(client: TestClient, public: None) -> None:
    sent: list[str] = []

    def sender(url: str, body: bytes, headers: dict[str, str]) -> webhooks.Response:
        sent.append(url)
        raise AssertionError("the public demo must not send")

    db = client.app.state.db  # type: ignore[attr-defined]
    with db.sessions() as s:
        hook = s.query(Webhook).first()
        assert hook is not None
        hook.active = True
        webhooks.emit(s, "webhook.test", {"message": "test"}, only=hook.id)
        s.commit()
        pending = s.query(WebhookDelivery).filter(WebhookDelivery.status == "pending").count()
        assert pending > 0
        assert webhooks.dispatch_due(s, send=sender) == 0
        assert not sent
        assert (
            s.query(WebhookDelivery).filter(WebhookDelivery.status == "pending").count() == pending
        )
        hook.active = False
        s.commit()


def test_local_copy_keeps_webhooks(client: TestClient) -> None:
    assert client.get("/api/meta", headers=as_user(ADMIN)).json()["public_demo"] is False
    new = {"name": "Lokálny test", "url": "http://localhost:9/hook", "events": ["ticket.created"]}
    assert (
        client.post("/api/integrations/webhooks", json=new, headers=as_user(ADMIN)).status_code
        == 200
    )
