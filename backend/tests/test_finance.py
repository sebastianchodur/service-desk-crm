"""Finance: bank statements matched to invoices, approvals, payment reminders."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from crm import finance
from crm.finance import Line, OpenInvoice, OpenPayable, Org, Person
from crm.models import Agent, BankPayment, Company, Department, Email, Order, Task
from tests.conftest import as_user

ADMIN = 1
TECH_HEAD = 2  # Martin Oravec, manager of the technical centre
DAY = datetime(2026, 12, 13)


def db(client: TestClient) -> Any:
    return client.app.state.db.sessions()  # type: ignore[attr-defined]


def people(client: TestClient) -> dict[str, int]:
    with db(client) as s:
        bill = s.scalars(select(Department.id).where(Department.code == "BILL")).one()
        tech = s.scalars(select(Department.id).where(Department.code == "TECH")).one()
        return {
            "finance": s.scalars(
                select(Agent.id).where(Agent.department_id == bill, Agent.role == "supervisor")
            ).first(),
            "bill_agent": s.scalars(
                select(Agent.id).where(Agent.department_id == bill, Agent.role == "agent")
            ).first(),
            "tech_agent": s.scalars(
                select(Agent.id).where(Agent.department_id == tech, Agent.role == "agent")
            ).first(),
        }


# ---- reading a statement ----------------------------------------------------------------------
def test_statement_reads_what_a_slovak_bank_exports() -> None:
    csv = (
        "﻿Dátum;Suma;Mena;Variabilný symbol;Protiúčet;Názov protistrany;Správa;Referencia\n"
        "13.12.2026;1 234,50;EUR;0002600153;SK12 3456;Bistro s.r.o.;FA;R1\n"
        "2026-12-12;-12,90;EUR;;;Banka;Poplatok;R2\n"
        "nie je datum;10,00;EUR;;;X;;R3\n"
    )
    lines, problems = finance.parse_statement(csv)
    assert [ln.amount for ln in lines] == [1234.5, -12.9]
    assert lines[0].vs == "2600153"  # leading zeros are not part of the symbol
    assert lines[0].iban == "SK123456"
    assert lines[1].booked_at == datetime(2026, 12, 12)
    assert problems == ["Riadok 4: neviem prečítať dátum alebo sumu."]
    assert finance.parse_statement("a;b\n1;2")[1][0].startswith("Chýba stĺpec")


def test_the_same_transaction_gives_the_same_key() -> None:
    a = Line(DAY, 10.0, vs="1", message="x")
    assert a.key == Line(DAY, 10.0, vs="1", message="x").key
    assert a.key != Line(DAY, 10.0, vs="2", message="x").key
    assert Line(DAY, 10.0, ref="R1").key == Line(DAY, 99.0, ref="R1").key  # the bank's id wins


# ---- matching ---------------------------------------------------------------------------------
INV = [
    OpenInvoice(1, "2600011", 1, "Bistro Starý trh s.r.o.", 200.0, "SK11"),
    OpenInvoice(2, "2600022", 2, "Pekáreň Klások spol. s r.o.", 350.0, None),
    OpenInvoice(3, "2600033", 3, "Hotel Dunaj a.s.", 99.0, None),
    OpenInvoice(4, "2600044", 4, "Kaviareň Mlyn s.r.o.", 99.0, None),
]


def test_matching_from_the_surest_clue_to_the_weakest() -> None:
    def m(**kw: Any) -> tuple[str, str, int | None]:
        r = finance.match(Line(DAY, **kw), INV)
        return r.status, r.rule, r.order_id

    assert m(amount=200.0, vs="2600011") == ("matched", "vs", 1)
    assert m(amount=200.0, message="uhrada FA 2600011, dakujeme") == ("matched", "vs_in_message", 1)
    assert m(amount=150.0, vs="2600011") == ("partial", "vs", 1)
    assert m(amount=225.0, vs="2600011") == ("overpaid", "vs", 1)
    # a typo in the symbol, but the company paid from this account before
    assert m(amount=200.0, vs="2600012", iban="SK11") == ("matched", "iban_amount", 1)
    # no symbol, new account: the name and the amount fit -> only a suggestion
    assert m(amount=350.0, name="PEKAREN KLASOK") == ("suggested", "name_amount", 2)
    assert m(amount=350.0, name="Neznámy") == ("suggested", "amount", 2)
    # two invoices with the same amount and no other clue: never guess
    assert m(amount=99.0, name="Neznámy") == ("unmatched", "", None)
    assert m(amount=-12.9, name="Banka", message="Poplatok za vedenie účtu")[0] == "ignored"
    assert m(amount=200.0, vs="2600011", currency="CZK")[0] == "unmatched"


def test_money_going_out_needs_an_approved_invoice() -> None:
    pay = [OpenPayable(7, "2026555", "Dielex s.r.o.", 480.0)]
    hit = finance.match(Line(DAY, -480.0, vs="2026555"), INV, pay)
    assert (hit.status, hit.approval_id) == ("outgoing", 7)
    miss = finance.match(Line(DAY, -1850.0, vs="999", name="Iný dodávateľ"), INV, pay)
    assert miss.status == "unmatched" and "bez schválenej" in miss.note


# ---- who approves -----------------------------------------------------------------------------
ORG = Org(
    head_of={1: Person(2, "Vedúci techniky"), 5: Person(38, "Vedúca fakturácie")},
    finance=Person(38, "Vedúca fakturácie"),
    board=Person(1, "Konateľka"),
    deputy=Person(2, "Vedúci techniky"),
)


def approvers(kind: str, amount: float, dept: int, requester: int) -> list[int]:
    return [
        int(str(s["approver_id"]))
        for s in finance.approval_steps(kind, amount, dept, requester, ORG)
    ]


def test_approval_chain_grows_with_the_amount_and_nobody_signs_their_own() -> None:
    assert approvers("expense", 300, 1, 99) == [2]
    assert approvers("supplier_invoice", 1500, 1, 99) == [2, 38]
    assert approvers("supplier_invoice", 7000, 1, 99) == [2, 38, 1]
    assert approvers("credit_note", 50, 1, 99) == [2, 38]  # money back to a customer
    # the head of the department asks: their step goes to the management
    assert approvers("expense", 300, 1, 2) == [1]
    # accounting asks for itself: head and finance are the same person, so one step up only
    assert approvers("supplier_invoice", 1500, 5, 38) == [1]
    # the management asks for a big sum: the deputy stands in, nobody approves twice
    assert approvers("supplier_invoice", 7000, 1, 1) == [2, 38]


# ---- the API ----------------------------------------------------------------------------------
def test_demo_statement_books_payments_once(client: TestClient) -> None:
    fin = as_user(people(client)["finance"])
    st = client.get("/api/finance/bank/demo-statement", headers=fin).json()
    out = client.post("/api/finance/bank/import", headers=fin, json=st).json()
    assert out["duplicates"] == 1  # the bank sent one line twice
    assert out["counts"]["matched"] >= 4
    assert out["counts"]["outgoing"] == 2  # two approved supplier invoices got paid
    again = client.post("/api/finance/bank/import", headers=fin, json=st).json()
    assert again["new"] == 0 and again["duplicates"] == out["lines"]
    items = client.get("/api/finance/bank/payments?show=all", headers=fin).json()["items"]
    partial = next(p for p in items if p["status"] == "partial")
    assert partial["invoice"]["paid"] is False  # half paid is not paid
    matched = next(p for p in items if p["status"] == "matched" and p["rule_text"])
    assert matched["invoice"]["paid"] is True


def test_a_person_confirms_a_suggestion_and_the_account_is_remembered(client: TestClient) -> None:
    fin = as_user(people(client)["finance"])
    todo = client.get("/api/finance/bank/payments", headers=fin).json()
    sug = next(p for p in todo["items"] if p["status"] == "suggested")
    out = client.post(
        f"/api/finance/bank/payments/{sug['id']}/confirm",
        headers=fin,
        json={"order_id": sug["suggested"]["order_id"]},
    ).json()
    assert out["status"] == "matched" and "zapamätalo" in out["message"]
    with db(client) as s:
        co = s.get(Company, sug["suggested"]["company"]["id"])
        assert co.iban == sug["iban"]
    unknown = next(p for p in todo["items"] if p["status"] == "unmatched" and p["amount"] > 0)
    r = client.post(
        f"/api/finance/bank/payments/{unknown['id']}/ignore", headers=fin, json={"note": "x"}
    )
    assert r.status_code == 422  # a reason is required
    r = client.post(
        f"/api/finance/bank/payments/{unknown['id']}/ignore",
        headers=fin,
        json={"note": "Záloha na budúcu objednávku, vyrieši obchod."},
    )
    assert r.json()["status"] == "ignored"


def test_bank_and_receivables_only_for_accounting(client: TestClient) -> None:
    p = people(client)
    for path in ("/api/finance/bank/payments", "/api/finance/receivables"):
        assert client.get(path, headers=as_user(p["tech_agent"])).status_code == 403
        assert client.get(path, headers=as_user(p["bill_agent"])).status_code == 200
    assert (
        client.get("/api/finance/overview", headers=as_user(p["tech_agent"])).json()["finance"]
        is False
    )


def test_approval_goes_step_by_step_and_a_rejection_needs_a_reason(client: TestClient) -> None:
    p = people(client)
    me = as_user(p["tech_agent"])
    body = {
        "kind": "supplier_invoice",
        "title": "Ventily pre umývačky Hydra",
        "supplier": "Dielex s.r.o.",
        "supplier_vs": "2026777",
        "amount": 1500,
        "due_date": "2026-12-28",
    }
    a = client.post("/api/finance/approvals", headers=me, json=body).json()
    assert [st["label"] for st in a["steps"]] == ["Vedúci oddelenia", "Fakturácia"]
    url = f"/api/finance/approvals/{a['id']}/decide"
    assert client.post(url, headers=me, json={"decision": "approved"}).status_code == 403
    a = client.post(url, headers=as_user(TECH_HEAD), json={"decision": "approved"}).json()
    assert a["status"] == "pending" and a["progress"] == "1/2"
    fin = as_user(p["finance"])
    r = client.post(url, headers=fin, json={"decision": "rejected", "comment": "nie"})
    assert r.status_code == 422
    a = client.post(
        url, headers=fin, json={"decision": "rejected", "comment": "Chýba dodací list."}
    ).json()
    assert a["status"] == "rejected"
    again = client.get(f"/api/finance/approvals/{a['id']}", headers=me).json()
    assert again["reject_reason"] == "Chýba dodací list."  # the steps were saved, not just changed
    assert again["steps"][0]["decision"] == "approved"
    # an agent of another department does not see it
    other = as_user(p["bill_agent"])
    assert client.get(f"/api/finance/approvals/{a['id']}", headers=other).status_code == 200
    with db(client) as s:
        it = s.scalars(
            select(Agent.id).where(Agent.department_id == 3, Agent.role == "agent")
        ).first()
    assert client.get(f"/api/finance/approvals/{a['id']}", headers=as_user(it)).status_code == 404


def test_head_of_department_cannot_approve_own_request(client: TestClient) -> None:
    body = {"kind": "expense", "title": "Školenie konvektomatov", "amount": 400}
    a = client.post("/api/finance/approvals", headers=as_user(TECH_HEAD), json=body).json()
    assert a["steps"][0]["approver"] != "Martin Oravec"
    assert a["can_decide"] is False


def test_reminding_an_approver_makes_a_task_once_a_day(client: TestClient) -> None:
    me = as_user(people(client)["tech_agent"])
    a = client.post(
        "/api/finance/approvals",
        headers=me,
        json={"kind": "expense", "title": "Cestovné", "amount": 80},
    ).json()
    r = client.post(f"/api/finance/approvals/{a['id']}/remind", headers=me)
    assert r.status_code == 200
    with db(client) as s:
        task = s.scalars(select(Task).where(Task.title.startswith(f"Schváliť {a['number']}"))).one()
        assert task.assignee_id == TECH_HEAD
    assert client.post(f"/api/finance/approvals/{a['id']}/remind", headers=me).status_code == 409


def test_payment_reminder_goes_once_a_week_and_only_after_due_date(client: TestClient) -> None:
    fin = as_user(people(client)["finance"])
    rows = client.get("/api/finance/receivables?show=unpaid", headers=fin).json()["items"]
    late = next(x for x in rows if x["can_remind"])
    fresh = next(x for x in rows if not x["overdue"])
    out = client.post(f"/api/finance/receivables/{late['order_id']}/reminder", headers=fin).json()
    assert out["reminder_level"] == late["reminder_level"] + 1
    with db(client) as s:
        mail = s.scalars(select(Email).where(Email.thread_key == f"fa-{late['order_id']}")).one()
        assert late["vs"] in mail.body and mail.direction == "out"
    url = f"/api/finance/receivables/{late['order_id']}/reminder"
    assert client.post(url, headers=fin).status_code == 409  # not again this week
    url = f"/api/finance/receivables/{fresh['order_id']}/reminder"
    assert client.post(url, headers=fin).status_code == 409  # not due yet


def test_every_paid_invoice_has_payments_that_cover_it(client: TestClient) -> None:
    with db(client) as s:
        for o in s.scalars(select(Order).where(Order.paid_at.is_not(None))):
            paid = sum(
                p.amount
                for p in s.scalars(select(BankPayment).where(BankPayment.order_id == o.id))
                if p.status in ("matched", "partial", "overpaid")
            )
            assert paid >= o.total - 0.01, o.number
