"""P12 customer portal: sign-in by link, and a customer sees only their own company."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from crm import clock
from crm.models import Contact, PortalLink, Ticket
from tests.conftest import as_user

ADMIN = 1


def forget_links(client: TestClient) -> None:
    """Tests sign in more often than the hourly limit allows."""
    with db_session(client) as s:
        s.execute(delete(PortalLink))
        s.commit()


def sign_in(client: TestClient, email: str) -> None:
    client.cookies.clear()
    forget_links(client)
    out = client.post("/api/portal/login", json={"email": email}).json()
    token = out["demo_link"].split("/login/")[1]
    assert client.post("/api/portal/session", json={"token": token}).status_code == 200


def two_customers(client: TestClient) -> tuple[dict[str, str], dict[str, str]]:
    accounts = client.get("/api/portal/demo-accounts").json()
    a, b = accounts[0], next(x for x in accounts if x["company"] != accounts[0]["company"])
    return a, b


def db_session(client: TestClient) -> Any:
    return client.app.state.db.sessions()  # type: ignore[attr-defined]


def test_login_does_not_reveal_who_is_a_customer_and_links_work_once(client: TestClient) -> None:
    a, _ = two_customers(client)
    forget_links(client)
    unknown = client.post("/api/portal/login", json={"email": "nikto@nikde.sk"}).json()
    known = client.post("/api/portal/login", json={"email": a["email"].upper()}).json()
    assert unknown["message"] == known["message"]
    assert "demo_link" not in unknown
    token = known["demo_link"].split("/login/")[1]
    client.cookies.clear()
    assert client.get("/api/portal/me").status_code == 401
    assert client.post("/api/portal/session", json={"token": token}).status_code == 200
    assert client.get("/api/portal/me").json()["company"]["name"] == a["company"]
    client.cookies.clear()
    assert client.post("/api/portal/session", json={"token": token}).status_code == 401
    assert client.post("/api/portal/session", json={"token": "x" * 40}).status_code == 401


def test_logout_ends_the_session(client: TestClient) -> None:
    a, _ = two_customers(client)
    sign_in(client, a["email"])
    cookie = client.cookies.get("portal_session")
    assert client.post("/api/portal/logout").status_code == 200
    client.cookies.set("portal_session", cookie or "", path="/api/portal")
    assert client.get("/api/portal/me").status_code == 401


def test_a_customer_never_sees_another_companys_data(client: TestClient) -> None:
    a, b = two_customers(client)
    sign_in(client, b["email"])
    b_tickets = client.get("/api/portal/tickets?status=all").json()["items"]
    b_equipment = client.get("/api/portal/equipment").json()["items"]
    sign_in(client, a["email"])
    mine = {t["number"] for t in client.get("/api/portal/tickets?status=all").json()["items"]}
    assert not mine & {t["number"] for t in b_tickets}
    if b_tickets:
        number = b_tickets[0]["number"]
        assert client.get(f"/api/portal/tickets/{number}").status_code == 404
        assert (
            client.post(f"/api/portal/tickets/{number}/reply", json={"body": "ahoj"}).status_code
            == 404
        )
    if b_equipment:
        bad = {
            "topic": "porucha",
            "urgency": "otazka",
            "subject": "Test",
            "body": "Cudzie zariadenie.",
            "equipment_id": b_equipment[0]["id"],
        }
        assert client.post("/api/portal/tickets", json=bad).status_code == 422
    orders = client.get("/api/portal/orders").json()["items"]
    with db_session(client) as s:
        company = s.scalars(select(Contact).where(Contact.email == a["email"])).one().company_id
        assert all(
            t.company_id == company
            for t in s.scalars(select(Ticket).where(Ticket.number.in_(mine)))
        )
    assert len(orders) <= 60


def test_internal_notes_stay_internal(client: TestClient) -> None:
    a, _ = two_customers(client)
    sign_in(client, a["email"])
    new = {
        "topic": "porucha",
        "urgency": "stoji",
        "subject": "Kávovar netečie",
        "body": "Od rána nejde voda cez skupinu.",
    }
    t = client.post("/api/portal/tickets", json=new).json()
    with db_session(client) as s:
        tid = s.scalars(select(Ticket).where(Ticket.number == t["number"])).one().id
    secret = "INTERNE: zákazník dlhuje, najprv zavolať účtovníčke"
    client.post(
        f"/api/tickets/{tid}/messages",
        json={"kind": "note", "body": secret},
        headers=as_user(ADMIN),
    )
    client.post(
        f"/api/tickets/{tid}/messages",
        json={"kind": "reply", "body": "Technik príde zajtra o 9:00."},
        headers=as_user(ADMIN),
    )
    seen = client.get(f"/api/portal/tickets/{t['number']}").json()
    bodies = " ".join(m["body"] for m in seen["messages"])
    assert "Technik príde" in bodies and "INTERNE" not in bodies
    assert "priority" not in seen and "assignee" not in seen


def test_a_portal_ticket_lands_in_the_right_department_and_can_be_followed(
    client: TestClient,
) -> None:
    a, _ = two_customers(client)
    sign_in(client, a["email"])
    eq = client.get("/api/portal/equipment").json()["items"][0]
    new = {
        "topic": "faktura",
        "urgency": "otazka",
        "subject": "Faktúra nesedí",
        "body": "Na faktúre je o kus viac.",
        "equipment_id": eq["id"],
        "callback_phone": "+421 900 111 222",
    }
    t = client.post("/api/portal/tickets", json=new).json()
    assert t["status_text"] == "Prijaté" and t["equipment"]["id"] == eq["id"]
    row = client.get(f"/api/tickets?q={t['number']}", headers=as_user(ADMIN)).json()["items"][0]
    assert row["channel"] == "portal"
    with db_session(client) as s:
        tk = s.scalars(select(Ticket).where(Ticket.number == t["number"])).one()
        assert (tk.department_id, tk.priority, tk.equipment_id) == (5, "normal", eq["id"])
    assert (
        client.post(f"/api/portal/tickets/{t['number']}/rating", json={"score": 5}).status_code
        == 409
    )
    reply = client.post(
        f"/api/portal/tickets/{t['number']}/reply", json={"body": "Posielam aj číslo faktúry."}
    ).json()
    assert reply["messages"][-1]["body"] == "Posielam aj číslo faktúry."


def test_resolved_tickets_can_be_rated_once_and_reopened_for_two_weeks(client: TestClient) -> None:
    a, _ = two_customers(client)
    sign_in(client, a["email"])
    new = {
        "topic": "porucha",
        "urgency": "obmedzuje",
        "subject": "Chladenie hučí",
        "body": "Box v sklade hlasno hučí.",
    }
    t = client.post("/api/portal/tickets", json=new).json()
    with db_session(client) as s:
        tk = s.scalars(select(Ticket).where(Ticket.number == t["number"])).one()
        tk.status, tk.resolved_at = "resolved", clock.now()
        s.commit()
    rated = client.post(
        f"/api/portal/tickets/{t['number']}/rating", json={"score": 4, "comment": "Rýchle"}
    ).json()
    assert rated["satisfaction"] == 4 and not rated["can_rate"]
    assert (
        client.post(f"/api/portal/tickets/{t['number']}/rating", json={"score": 1}).status_code
        == 409
    )
    again = client.post(
        f"/api/portal/tickets/{t['number']}/reply", json={"body": "Zase to hučí."}
    ).json()
    assert again["status"] == "open"
    with db_session(client) as s:
        tk = s.scalars(select(Ticket).where(Ticket.number == t["number"])).one()
        tk.status = "closed"
        s.commit()
    assert (
        client.post(
            f"/api/portal/tickets/{t['number']}/reply", json={"body": "Ešte niečo."}
        ).status_code
        == 409
    )


def test_orders_use_list_prices_and_help_answers_only_from_public_articles(
    client: TestClient,
) -> None:
    a, _ = two_customers(client)
    sign_in(client, a["email"])
    cat = client.get("/api/portal/catalog").json()["items"]
    o = client.post(
        "/api/portal/orders", json={"items": [{"name": cat[0]["name"], "qty": 3}]}
    ).json()
    assert o["total"] == round(3 * cat[0]["price"], 2)
    assert (
        client.post(
            "/api/portal/orders", json={"items": [{"name": "Zlatý kávovar", "qty": 1}]}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/portal/orders", json={"items": [{"name": cat[0]["name"], "qty": 999}]}
        ).status_code
        == 422
    )
    assert o["number"] in {x["number"] for x in client.get("/api/portal/orders").json()["items"]}
    arts = client.get("/api/portal/articles").json()["items"]
    with db_session(client) as s:
        from crm.models import Article

        public = {
            x.id
            for x in s.scalars(
                select(Article).where(Article.status == "published", Article.visibility == "public")
            )
        }
    assert {x["id"] for x in arts} == public
    answer = client.post(
        "/api/portal/ask", json={"question": "Aká je cena zlatého jednorožca na Marse?"}
    ).json()
    assert answer["answered"] is False


def test_sign_in_links_are_limited_per_hour(client: TestClient) -> None:
    a, _ = two_customers(client)
    forget_links(client)
    got = [client.post("/api/portal/login", json={"email": a["email"]}).json() for _ in range(7)]
    assert sum("demo_link" in g for g in got) == 5
    assert len({g["message"] for g in got}) == 1


def test_an_agent_can_take_access_away_and_that_signs_the_customer_out(client: TestClient) -> None:
    a, _ = two_customers(client)
    sign_in(client, a["email"])
    with db_session(client) as s:
        cid = s.scalars(select(Contact).where(Contact.email == a["email"])).one().id
    off = client.put(
        f"/api/contacts/{cid}/portal-access", json={"allowed": False}, headers=as_user(ADMIN)
    )
    assert off.json() == {"portal_access": False}
    assert client.get("/api/portal/me").status_code == 401
    assert "demo_link" not in client.post("/api/portal/login", json={"email": a["email"]}).json()
    client.put(f"/api/contacts/{cid}/portal-access", json={"allowed": True}, headers=as_user(ADMIN))
    company = client.get(
        f"/api/companies/{client.get('/api/contacts/' + str(cid), headers=as_user(ADMIN)).json()['company_id']}",
        headers=as_user(ADMIN),
    ).json()
    assert company["equipment"] and any(p["portal_access"] for p in company["contacts"])


def test_internal_tickets_like_call_coaching_never_reach_the_portal(client: TestClient) -> None:
    from crm.api.coaching import CATEGORY

    with db_session(client) as s:
        t = s.scalars(
            select(Ticket).where(Ticket.category == CATEGORY, Ticket.company_id.is_not(None))
        ).first()
        assert t is not None
        c = s.scalars(select(Contact).where(Contact.company_id == t.company_id)).first()
        assert c is not None
        c.portal_access, number, email = True, t.number, c.email
        s.commit()
    sign_in(client, email)
    seen = {x["number"] for x in client.get("/api/portal/tickets?status=all").json()["items"]}
    assert number not in seen
    assert client.get(f"/api/portal/tickets/{number}").status_code == 404


def test_only_your_own_messages_are_marked_as_yours(client: TestClient) -> None:
    a, _ = two_customers(client)
    sign_in(client, a["email"])
    new = {
        "topic": "zmluva",
        "urgency": "otazka",
        "subject": "Zmena kontaktu",
        "body": "Prosím zmeniť kontaktnú osobu.",
    }
    t = client.post("/api/portal/tickets", json=new).json()
    assert t["messages"][0]["mine"] is True
    with db_session(client) as s:
        me = s.scalars(select(Contact).where(Contact.email == a["email"])).one()
        email = "kolega@test.demo"
        s.add(
            Contact(
                company_id=me.company_id,
                name="Kolega Testovací",
                position="kuchár",
                email=email,
                phone="+421 900 000 001",
                preferred_channel="email",
                portal_access=True,
            )
        )
        s.commit()
    sign_in(client, email)
    seen = client.get(f"/api/portal/tickets/{t['number']}").json()
    assert seen["messages"][0]["mine"] is False
