"""End to end through the HTTP API on a freshly seeded database."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from tests.conftest import as_user

ADMIN, MANAGER, SUPERVISOR, AGENT_TECH, AGENT_IT = 1, 2, 3, 4, 5
TECH, CUST, IT = 1, 2, 3


def new_ticket(client: TestClient, **kw: object) -> dict[str, Any]:
    body = {
        "subject": "Umývačka netesní pri dverách",
        "body": "Po každom cykle je pod umývačkou voda.",
        "company_id": 1,
        "department_id": TECH,
        "priority": "high",
        "category": "Inštalácia",
        "channel": "phone",
    }
    body.update(kw)
    r = client.post("/api/tickets", json=body)
    assert r.status_code == 200, r.text
    data: dict[str, Any] = r.json()
    return data


def test_health_and_meta(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}
    meta = client.get("/api/meta").json()
    assert meta["me"]["role"] == "admin"
    assert len(meta["departments"]) == 6
    assert len(meta["agents"]) > 30


def test_every_list_endpoint_answers(client: TestClient) -> None:
    for path in [
        "/api/dashboard",
        "/api/tickets",
        "/api/emails",
        "/api/sms",
        "/api/sms/stats",
        "/api/calls",
        "/api/companies",
        "/api/contacts",
        "/api/deals",
        "/api/tasks",
        "/api/articles",
        "/api/templates",
        "/api/reports",
        "/api/audit",
        "/api/settings/sla",
        "/api/settings/routing",
        "/api/views",
        "/api/search?q=bistro",
    ]:
        assert client.get(path).status_code == 200, path


def test_create_ticket_auto_assigns_inside_department(client: TestClient) -> None:
    contact = client.get("/api/companies/1").json()["contacts"][0]
    t = new_ticket(client, contact_id=contact["id"], notify_email=True)
    assert t["number"].startswith("TK-")
    assert t["assignee"] is not None
    meta = client.get("/api/meta").json()
    agent = next(a for a in meta["agents"] if a["id"] == t["assignee"]["id"])
    assert agent["department_id"] == TECH
    detail = client.get(f"/api/tickets/{t['id']}").json()
    assert detail["status"] == "new"
    assert any("Prijali sme" in e["subject"] for e in detail["emails"])


def test_reply_records_first_response_and_shows_in_timeline(client: TestClient) -> None:
    t = new_ticket(client)
    r = client.post(
        f"/api/tickets/{t['id']}/messages",
        json={"kind": "reply", "body": "Technik príde zajtra o 9:00.", "send_email": True},
    )
    assert r.status_code == 200, r.text
    d = client.get(f"/api/tickets/{t['id']}").json()
    assert d["first_responded_at"] is not None
    assert d["status"] == "open"
    assert d["sla"]["first_response"]["state"] == "met"
    company = client.get("/api/companies/1").json()
    kinds = {e["type"] for e in company["timeline"]}
    assert "ticket" in kinds


def test_internal_note_does_not_count_as_response(client: TestClient) -> None:
    t = new_ticket(client)
    client.post(
        f"/api/tickets/{t['id']}/messages", json={"kind": "note", "body": "Overiť sériové číslo."}
    )
    d = client.get(f"/api/tickets/{t['id']}").json()
    assert d["first_responded_at"] is None
    assert d["emails"] == [] or all("Overiť" not in e["subject"] for e in d["emails"])


def test_pending_pauses_sla(client: TestClient) -> None:
    t = new_ticket(client)
    client.patch(f"/api/tickets/{t['id']}", json={"status": "pending"})
    d = client.get(f"/api/tickets/{t['id']}").json()
    assert d["sla"]["resolution"]["state"] in {"paused", "breached"}


def test_escalation_moves_ticket_to_supervisor_of_target(client: TestClient) -> None:
    t = new_ticket(client)
    r = client.post(
        f"/api/tickets/{t['id']}/escalate",
        json={"department_id": IT, "reason": "Chyba je v pokladničnom softvéri"},
    )
    assert r.status_code == 200, r.text
    d = client.get(f"/api/tickets/{t['id']}").json()
    assert d["department_id"] == IT and d["escalated"] is True
    meta = client.get("/api/meta").json()
    assignee = next(a for a in meta["agents"] if a["id"] == d["assignee"]["id"])
    assert assignee["role"] == "supervisor" and assignee["department_id"] == IT


def test_merge_closes_source_and_links_target(client: TestClient) -> None:
    a, b = new_ticket(client), new_ticket(client)
    assert (
        client.post(f"/api/tickets/{a['id']}/merge", json={"target_id": b["id"]}).status_code == 200
    )
    src = client.get(f"/api/tickets/{a['id']}").json()
    dst = client.get(f"/api/tickets/{b['id']}").json()
    assert src["merged_into_id"] == b["id"]
    assert src["status"] == "closed"
    assert any(c["id"] == a["id"] for c in dst["merged_children"])
    assert (
        client.post(f"/api/tickets/{a['id']}/merge", json={"target_id": a["id"]}).status_code == 422
    )


def test_bulk_change(client: TestClient) -> None:
    ids = [new_ticket(client)["id"] for _ in range(3)]
    r = client.post("/api/tickets/bulk", json={"ids": ids, "changes": {"priority": "urgent"}})
    assert r.status_code == 200
    for tid in ids:
        assert client.get(f"/api/tickets/{tid}").json()["priority"] == "urgent"


def test_agent_sees_only_own_department(client: TestClient) -> None:
    rows = client.get("/api/tickets?page_size=200", headers=as_user(AGENT_IT)).json()["items"]
    assert rows
    assert {r["department_id"] for r in rows} == {IT}


def test_roles_guard_settings_and_reset(client: TestClient) -> None:
    sla_rules = client.get("/api/settings/sla").json()
    body = [{"id": sla_rules[0]["id"], "first_response_min": 20, "resolution_min": 240}]
    assert (
        client.put("/api/settings/sla", json=body, headers=as_user(AGENT_TECH)).status_code == 403
    )
    assert client.put("/api/settings/sla", json=body, headers=as_user(MANAGER)).status_code == 200
    assert client.post("/api/admin/reset", headers=as_user(SUPERVISOR)).status_code == 403


def test_inbound_email_is_routed_into_a_ticket(client: TestClient) -> None:
    before = client.get("/api/tickets").json()["total"]
    r = client.post("/api/simulate/inbound-email")
    assert r.status_code == 200, r.text
    after = client.get("/api/tickets").json()["total"]
    # The demo text is random: a matching rule makes a ticket, otherwise it stays in the inbox.
    assert after == before + (1 if r.json()["ticket_id"] else 0)


def test_routing_rule_picks_department(client: TestClient) -> None:
    from crm.api.comms import route

    with client.app.state.db.sessions() as s:  # type: ignore[attr-defined]
        rule = route(s, "Kávovar hlási chybu E12 a nevydá kávu")
        assert rule is not None and rule.department_id == TECH
        assert route(s, "Dobrý deň, ďakujeme za spoluprácu") is None


def test_sms_send_validates_numbers(client: TestClient) -> None:
    r = client.post(
        "/api/sms", json={"body": "Technik je na ceste.", "phones": ["+421905123456", "12345"]}
    )
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    statuses = sorted(i["status"] for i in items)
    assert statuses == ["failed", "queued"]
    preview = client.get("/api/sms/preview", params={"text": "Dobrý deň"}).json()
    assert preview["encoding"] == "UCS-2" and preview["segments"] == 1


def test_logged_call_with_follow_up_and_ticket(client: TestClient) -> None:
    calls_before = client.get("/api/calls").json()["total"]
    tasks_before = len(client.get("/api/tasks?assignee=all").json()["items"])
    tickets_before = client.get("/api/tickets").json()["total"]
    r = client.post(
        "/api/calls",
        json={
            "phone": "+421905123456",
            "direction": "in",
            "duration_s": 95,
            "outcome": "answered",
            "notes": "Zákazník hlási poruchu chladenia.",
            "follow_up_title": "Zavolať späť po diagnostike",
            "follow_up_due": "2026-12-20T10:00",
            "create_ticket": True,
        },
    )
    assert r.status_code == 200, r.text
    assert client.get("/api/calls").json()["total"] == calls_before + 1
    assert len(client.get("/api/tasks?assignee=all").json()["items"]) == tasks_before + 1
    assert client.get("/api/tickets").json()["total"] == tickets_before + 1


def test_reports_count_new_tickets(client: TestClient) -> None:
    before = client.get("/api/reports?days=7").json()["summary"]["created"]
    new_ticket(client)
    after = client.get("/api/reports?days=7").json()["summary"]["created"]
    assert after == before + 1


def test_assistant_works_without_api_key(client: TestClient, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("CRM_AI_ENABLED", raising=False)
    t = new_ticket(client)
    for mode in ("summary", "draft"):
        r = client.post(f"/api/tickets/{t['id']}/assist", json={"mode": mode})
        assert r.status_code == 200
        body = r.json()
        assert body["engine"].startswith("pravidlá") and body["text"]
        assert body["ai_available"] is False


def test_audit_records_changes(client: TestClient) -> None:
    t = new_ticket(client)
    rows = client.get("/api/audit", params={"entity": "ticket"}).json()["items"]
    assert any(t["number"] in r["summary"] for r in rows[:20])


def test_reset_restores_seed(client: TestClient) -> None:
    r = client.post("/api/admin/reset", headers=as_user(ADMIN))
    assert r.status_code == 200
    assert r.json()["tickets"] > 300


def test_business_tier_ticket_uses_business_hours(client: TestClient) -> None:
    companies = client.get("/api/companies?page_size=100").json()["items"]
    std = next(c for c in companies if c["tier"] == "standard")
    prem = next(c for c in companies if c["tier"] == "premium")
    assert new_ticket(client, company_id=std["id"])["sla"]["calendar"] == "business"
    assert new_ticket(client, company_id=prem["id"])["sla"]["calendar"] == "24x7"


def test_business_hours_settings(client: TestClient) -> None:
    h = client.get("/api/settings/hours").json()
    assert h["opens"] == "08:00" and any(d["name"] == "Veľký piatok" for d in h["days_of_rest"])
    body = {"opens": "07:30", "closes": "15:30"}
    assert (
        client.put("/api/settings/hours", json=body, headers=as_user(AGENT_TECH)).status_code == 403
    )
    assert (
        client.put("/api/settings/hours", json=body, headers=as_user(MANAGER)).json()["opens"]
        == "07:30"
    )
    bad = {"opens": "16:00", "closes": "08:00"}
    assert client.put("/api/settings/hours", json=bad, headers=as_user(MANAGER)).status_code == 422
    client.put(
        "/api/settings/hours", json={"opens": "08:00", "closes": "16:00"}, headers=as_user(MANAGER)
    )
