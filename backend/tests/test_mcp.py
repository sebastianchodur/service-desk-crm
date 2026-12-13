"""MCP server: an assistant works through the CRM API with one user's rights, safely."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi.testclient import TestClient
from mcp import Client

from crm.mcp_server import UNTRUSTED, Crm, build_server
from tests.conftest import as_user

SUPERVISOR = 3  # Zuzana Bieliková, customer care (CUST)
FINANCE = 38  # Simona Ďuricová, head of accounting (BILL)


def run(
    client: TestClient, agent: int, calls: list[tuple[str, dict[str, Any]]], write: bool = False
) -> list[Any]:
    """Call tools in-process; returns parsed JSON results, or "ERROR: ..." strings."""

    async def go() -> list[Any]:
        server = build_server(Crm(client, agent), allow_write=write)
        out: list[Any] = []
        async with Client(server) as c:
            for name, args in calls:
                r = await c.call_tool(name, args)
                text = r.content[0].text if r.content else ""  # type: ignore[union-attr]
                out.append(f"ERROR: {text}" if r.is_error else json.loads(text))
        return out

    return asyncio.run(go())


def tool_names(client: TestClient, write: bool) -> set[str]:
    async def go() -> set[str]:
        async with Client(build_server(Crm(client, 1), allow_write=write)) as c:
            return {t.name for t in (await c.list_tools()).tools}

    return asyncio.run(go())


def a_ticket(client: TestClient, agent: int, status: str = "open") -> dict[str, Any]:
    rows = client.get("/api/tickets", params={"status": status}, headers=as_user(agent)).json()
    found: list[dict[str, Any]] = [t for t in rows["items"] if t["contact"]]
    assert found
    return found[0]


def test_read_only_by_default(client: TestClient) -> None:
    read = tool_names(client, write=False)
    assert {"whoami", "get_ticket", "approvals_waiting_for_me"} <= read
    assert not read & {
        "add_internal_note",
        "reply_to_customer",
        "decide_approval",
        "set_ticket_status",
    }
    assert {"reply_to_customer", "decide_approval"} <= tool_names(client, write=True)


def test_the_assistant_has_exactly_the_users_rights(client: TestClient) -> None:
    me, tickets, money = run(
        client,
        SUPERVISOR,
        [("whoami", {}), ("list_tickets", {"status": "", "limit": 50}), ("unpaid_invoices", {})],
    )
    assert me["role"] == "supervisor" and me["sees_all_departments"] is False
    assert tickets["tickets"]
    depts = {
        client.get(f"/api/tickets/{t['id']}", headers=as_user(1)).json()["department_id"]
        for t in tickets["tickets"]
    }
    assert depts == {2}  # only her own department
    assert money.startswith("ERROR") and "403" in money  # receivables are for accounting
    (finance,) = run(client, FINANCE, [("unpaid_invoices", {"overdue_only": False})])
    assert finance["invoices"] and finance["sum"] > 0


def test_ticket_by_number_and_customer_text_is_marked_untrusted(client: TestClient) -> None:
    t = a_ticket(client, SUPERVISOR)
    (detail,) = run(client, SUPERVISOR, [("get_ticket", {"ticket": t["number"]})])
    assert detail["id"] == t["id"]
    customer = [m for m in detail["messages"] if m["kind"] == "customer"]
    assert customer and all(UNTRUSTED in m and "text" not in m for m in customer)
    (missing,) = run(client, SUPERVISOR, [("get_ticket", {"ticket": "TK-00000"})])
    assert missing.startswith("ERROR") and "nenašiel" in missing


def test_reply_needs_a_confirmed_second_call(client: TestClient) -> None:
    t = a_ticket(client, SUPERVISOR)
    count = len(client.get(f"/api/tickets/{t['id']}", headers=as_user(1)).json()["messages"])
    text = "Dobrý deň, technik príde zajtra medzi 9. a 12. hodinou."
    (preview,) = run(
        client,
        SUPERVISOR,
        [("reply_to_customer", {"ticket": t["number"], "text": text})],
        write=True,
    )
    assert preview["preview"] is True and preview["to"] == t["contact"]["email"]
    after = client.get(f"/api/tickets/{t['id']}", headers=as_user(1)).json()["messages"]
    assert len(after) == count  # nothing sent yet
    (sent,) = run(
        client,
        SUPERVISOR,
        [("reply_to_customer", {"ticket": t["number"], "text": text, "confirm": True})],
        write=True,
    )
    assert sent["sent"] is True
    after = client.get(f"/api/tickets/{t['id']}", headers=as_user(1)).json()["messages"]
    assert [m for m in after if m["kind"] == "reply" and m["body"] == text]


def test_changes_are_marked_in_the_audit_log(client: TestClient) -> None:
    t = a_ticket(client, SUPERVISOR)
    run(
        client,
        SUPERVISOR,
        [("add_internal_note", {"ticket": str(t["id"]), "text": "Zákazník chce termín ráno."})],
        write=True,
    )
    log = client.get("/api/audit", params={"entity": "ticket"}, headers=as_user(1)).json()
    rows = log["items"] if isinstance(log, dict) else log
    mine = [r for r in rows if r["entity_id"] == t["id"] and r["action"] == "ticket.note"]
    assert mine and "MCP" in mine[0]["summary"]
    # the same note from the web app is not marked
    client.post(
        f"/api/tickets/{t['id']}/messages",
        json={"kind": "note", "body": "Z webu."},
        headers=as_user(SUPERVISOR),
    )
    log = client.get("/api/audit", params={"entity": "ticket"}, headers=as_user(1)).json()
    rows = log["items"] if isinstance(log, dict) else log
    latest = next(r for r in rows if r["entity_id"] == t["id"] and r["action"] == "ticket.note")
    assert "MCP" not in latest["summary"]


def test_approval_only_by_the_current_approver_and_after_confirm(client: TestClient) -> None:
    (todo,) = run(client, FINANCE, [("approvals_waiting_for_me", {})])
    assert todo["approvals"]
    aid = todo["approvals"][0]["id"]
    (other,) = run(
        client,
        SUPERVISOR,
        [("decide_approval", {"approval_id": aid, "decision": "approved"})],
        write=True,
    )
    assert other.startswith("ERROR")  # not hers to decide (or not even visible)
    (preview,) = run(
        client,
        FINANCE,
        [("decide_approval", {"approval_id": aid, "decision": "approved"})],
        write=True,
    )
    assert preview["preview"] is True
    assert client.get(f"/api/finance/approvals/{aid}", headers=as_user(FINANCE)).json()[
        "can_decide"
    ]
    (no_reason,) = run(
        client,
        FINANCE,
        [("decide_approval", {"approval_id": aid, "decision": "rejected", "confirm": True})],
        write=True,
    )
    assert no_reason.startswith("ERROR") and "dôvod" in no_reason  # the API's own rule
    (done,) = run(
        client,
        FINANCE,
        [("decide_approval", {"approval_id": aid, "decision": "approved", "confirm": True})],
        write=True,
    )
    assert done["done"] is True
    assert not client.get(f"/api/finance/approvals/{aid}", headers=as_user(FINANCE)).json()[
        "can_decide"
    ]


def test_bad_status_is_refused(client: TestClient) -> None:
    t = a_ticket(client, SUPERVISOR)
    (bad,) = run(
        client,
        SUPERVISOR,
        [("set_ticket_status", {"ticket": t["number"], "status": "deleted"})],
        write=True,
    )
    assert bad.startswith("ERROR")
    (ok,) = run(
        client,
        SUPERVISOR,
        [("set_ticket_status", {"ticket": t["number"], "status": "pending"})],
        write=True,
    )
    assert ok["status"] == "pending"
