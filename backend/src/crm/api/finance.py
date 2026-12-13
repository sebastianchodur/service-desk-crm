"""Finance API: approvals of supplier invoices, expenses and credit notes; bank statements
matched to the invoices we issued; reminders for unpaid invoices.

Who sees what: accounting (the BILL department), managers and admins see everything.
Everyone else sees approvals they asked for or have to decide, and nothing about the bank.
"""

from __future__ import annotations

import copy
import csv
import io
import random
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from crm import clock, finance, webhooks
from crm.api.core import DB, ROLE_RANK, Me, audit, iso
from crm.finance import CENT, RULE_TEXT, Line, Match, OpenInvoice, OpenPayable
from crm.models import (
    Agent,
    Approval,
    BankPayment,
    BankStatement,
    Company,
    Contact,
    Department,
    Email,
    Order,
    Task,
)

router = APIRouter(prefix="/api/finance", tags=["finance"])

PAYMENT_DAYS = 14  # the same due date the customer portal shows
REMINDER_GAP_DAYS = 7
MAX_REMINDERS = 3
PAID_STATES = ("matched", "partial", "overpaid")
TODO_STATES = ("suggested", "unmatched")

APPROVAL_STATUS = {
    "pending": "Čaká na schválenie",
    "approved": "Schválené, čaká na úhradu",
    "rejected": "Zamietnuté",
    "paid": "Uhradené",
}
PAYMENT_STATUS = {
    "matched": "Spárované",
    "partial": "Čiastočná úhrada",
    "overpaid": "Preplatok",
    "suggested": "Návrh, treba potvrdiť",
    "unmatched": "Nespárované",
    "ignored": "Nie je úhrada faktúry",
    "outgoing": "Odchádzajúca platba",
}


# ---- who is who -------------------------------------------------------------------------------
def bill_id(s: Session) -> int:
    return s.scalars(select(Department.id).where(Department.code == "BILL")).one()


def is_finance(s: Session, me: Agent) -> bool:
    return ROLE_RANK[me.role] >= ROLE_RANK["manager"] or me.department_id == bill_id(s)


def require_finance(s: Session, me: Agent) -> None:
    if not is_finance(s, me):
        raise HTTPException(403, "Platby a pohľadávky vidí len Fakturácia a vedenie.")


def org(s: Session) -> finance.Org:
    agents = list(s.scalars(select(Agent).where(Agent.active.is_(True)).order_by(Agent.id)))
    board = next(a for a in agents if a.role == "admin")
    deputy = next((a for a in agents if a.role == "manager"), board)
    head_of: dict[int, finance.Person] = {}
    for d in s.scalars(select(Department)):
        staff = [
            a for a in agents if a.department_id == d.id and a.role in ("manager", "supervisor")
        ]
        staff.sort(key=lambda a: (-ROLE_RANK[a.role], a.id))
        head = staff[0] if staff else board
        head_of[d.id] = finance.Person(head.id, head.name)
    bill = bill_id(s)
    return finance.Org(
        head_of=head_of,
        finance=head_of[bill],
        board=finance.Person(board.id, board.name),
        deputy=finance.Person(deputy.id, deputy.name),
    )


def names(s: Session) -> dict[int, str]:
    return {i: n for i, n in s.execute(select(Agent.id, Agent.name))}


# ---- invoices we issued -----------------------------------------------------------------------
def invoice_no(o: Order) -> str:
    return "FA-" + o.number.split("-")[1]


def vs_of(o: Order) -> str:
    return o.number.split("-")[1].lstrip("0")


def paid_sums(s: Session) -> dict[int, float]:
    rows = s.execute(
        select(BankPayment.order_id, func.sum(BankPayment.amount))
        .where(BankPayment.order_id.is_not(None), BankPayment.status.in_(PAID_STATES))
        .group_by(BankPayment.order_id)
    )
    return {oid: float(total) for oid, total in rows if oid is not None}


def open_invoices(s: Session) -> list[OpenInvoice]:
    paid = paid_sums(s)
    rows = s.execute(
        select(Order, Company)
        .join(Company, Company.id == Order.company_id)
        .where(Order.status == "invoiced", Order.paid_at.is_(None))
    )
    return [
        OpenInvoice(o.id, vs_of(o), c.id, c.name, round(o.total - paid.get(o.id, 0.0), 2), c.iban)
        for o, c in rows
    ]


def open_payables(s: Session) -> list[OpenPayable]:
    return [
        OpenPayable(a.id, a.supplier_vs, a.supplier, a.amount)
        for a in s.scalars(select(Approval).where(Approval.status == "approved"))
    ]


def refresh_order(s: Session, o: Order) -> None:
    """An invoice is paid once its payments cover the total."""
    s.flush()
    rows = list(
        s.scalars(
            select(BankPayment).where(
                BankPayment.order_id == o.id, BankPayment.status.in_(PAID_STATES)
            )
        )
    )
    total = sum(p.amount for p in rows)
    o.paid_at = max(p.booked_at for p in rows) if rows and total >= o.total - CENT else None


def book(s: Session, p: BankPayment, m: Match, now: datetime) -> None:
    p.status, p.rule, p.note = m.status, m.rule, m.note
    if m.status == "suggested":
        p.suggested_order_id = m.order_id
    elif m.order_id is not None:
        p.order_id = m.order_id
        o = s.get(Order, m.order_id)
        if o:
            refresh_order(s, o)
    if m.approval_id is not None:
        p.approval_id = m.approval_id
        a = s.get(Approval, m.approval_id)
        if a:
            a.status, a.paid_at = "paid", p.booked_at
    if m.status in ("matched", "outgoing", "ignored", "partial", "overpaid"):
        p.resolved_at = now


# ---- approvals --------------------------------------------------------------------------------
def can_see(s: Session, me: Agent, a: Approval) -> bool:
    return (
        is_finance(s, me)
        or a.requested_by_id == me.id
        or any(st["approver_id"] == me.id for st in a.steps)
        or (me.role == "supervisor" and me.department_id == a.department_id)
    )


def current(a: Approval) -> dict[str, Any] | None:
    return a.steps[a.step] if a.status == "pending" and a.step < len(a.steps) else None


def approval_out(
    s: Session, a: Approval, me: Agent, who: dict[int, str], now: datetime, detail: bool = False
) -> dict[str, Any]:
    cur = current(a)
    waiting_days = (now - a.step_since).days if cur else 0
    due_in = (a.due_at.date() - now.date()).days if a.due_at else None
    rejected = next((st for st in a.steps if st["decision"] == "rejected"), None)
    company = s.get(Company, a.company_id) if a.company_id else None
    dept = s.get(Department, a.department_id)
    out: dict[str, Any] = {
        "id": a.id,
        "number": a.number,
        "kind": a.kind,
        "kind_text": finance.KIND[a.kind],
        "title": a.title,
        "supplier": a.supplier,
        "supplier_vs": a.supplier_vs,
        "company": {"id": company.id, "name": company.name} if company else None,
        "amount": a.amount,
        "department": dept.name if dept else "",
        "requested_by": who.get(a.requested_by_id, ""),
        "mine": a.requested_by_id == me.id,
        "created_at": iso(a.created_at),
        "due_at": iso(a.due_at),
        "due_in_days": due_in,
        "status": a.status,
        "status_text": APPROVAL_STATUS[a.status],
        "waiting_on": who.get(cur["approver_id"], "") if cur else None,
        "waiting_label": cur["label"] if cur else None,
        "waiting_days": waiting_days,
        "stuck": bool(cur) and waiting_days > finance.STUCK_DAYS,
        "due_soon": bool(cur) and due_in is not None and due_in <= finance.DUE_SOON_DAYS,
        "can_decide": bool(cur) and cur is not None and cur["approver_id"] == me.id,
        "can_remind": bool(cur)
        and (a.requested_by_id == me.id or is_finance(s, me))
        and (a.reminded_at is None or now - a.reminded_at > timedelta(hours=24)),
        "reject_reason": rejected["comment"] if rejected else None,
        "paid_at": iso(a.paid_at),
        "progress": f"{sum(1 for st in a.steps if st['decision'] == 'approved')}/{len(a.steps)}",
    }
    if detail:
        out["description"] = a.description
        out["steps"] = [
            {
                "label": st["label"],
                "approver": who.get(st["approver_id"], ""),
                "decision": st["decision"],
                "at": st["at"],
                "comment": st["comment"],
                "current": i == a.step and a.status == "pending",
            }
            for i, st in enumerate(a.steps)
        ]
        out["reminded_at"] = iso(a.reminded_at)
    return out


def visible_approvals(s: Session, me: Agent) -> list[Approval]:
    rows = s.scalars(select(Approval).order_by(Approval.created_at.desc()))
    return [a for a in rows if can_see(s, me, a)]


@router.get("/overview")
def overview(s: DB, me: Me) -> dict[str, Any]:
    now = clock.now()
    mine = visible_approvals(s, me)
    to_me = [a for a in mine if (c := current(a)) and c["approver_id"] == me.id]
    out: dict[str, Any] = {
        "finance": is_finance(s, me),
        "to_approve": len(to_me),
        "my_pending": sum(1 for a in mine if a.requested_by_id == me.id and a.status == "pending"),
        "rules": finance.rules_text(),
        "limits": {"finance": finance.FINANCE_LIMIT, "board": finance.BOARD_LIMIT},
    }
    if not out["finance"]:
        return out
    pending = [a for a in mine if a.status == "pending"]
    payable = [a for a in mine if a.status == "approved"]
    inv = open_invoices(s)
    due = {o.id: o.created_at + timedelta(days=PAYMENT_DAYS) for o in s.scalars(select(Order))}
    overdue = [i for i in inv if due[i.order_id] < now]
    out.update(
        {
            "stuck": sum(1 for a in pending if (now - a.step_since).days > finance.STUCK_DAYS),
            "pending": len(pending),
            "payable": len(payable),
            "payable_sum": round(sum(a.amount for a in payable), 2),
            "payments_todo": s.scalar(
                select(func.count())
                .select_from(BankPayment)
                .where(BankPayment.status.in_(TODO_STATES))
            ),
            "receivable_sum": round(sum(i.remaining for i in inv), 2),
            "overdue": len(overdue),
            "overdue_sum": round(sum(i.remaining for i in overdue), 2),
        }
    )
    return out


@router.get("/approvals")
def list_approvals(s: DB, me: Me, scope: str = "todo", status: str = "") -> list[dict[str, Any]]:
    """scope: todo (waiting for me) | mine (I asked) | all (everything I can see)."""
    now = clock.now()
    who = names(s)
    rows = visible_approvals(s, me)
    if scope == "todo":
        rows = [a for a in rows if (c := current(a)) and c["approver_id"] == me.id]
        rows.sort(key=lambda a: (a.due_at or datetime.max, a.step_since))
    elif scope == "mine":
        rows = [a for a in rows if a.requested_by_id == me.id]
    if status:
        rows = [a for a in rows if a.status == status]
    return [approval_out(s, a, me, who, now) for a in rows]


def get_approval(s: Session, me: Agent, aid: int) -> Approval:
    a = s.get(Approval, aid)
    if a is None or not can_see(s, me, a):
        raise HTTPException(404, "Žiadosť neexistuje.")
    return a


@router.get("/approvals/{aid}")
def approval_detail(aid: int, s: DB, me: Me) -> dict[str, Any]:
    return approval_out(s, get_approval(s, me, aid), me, names(s), clock.now(), detail=True)


class NewApproval(BaseModel):
    kind: str = Field(pattern="^(supplier_invoice|expense|credit_note)$")
    title: str = Field(min_length=3, max_length=160)
    description: str = Field(default="", max_length=2000)
    supplier: str = Field(default="", max_length=120)
    supplier_vs: str = Field(default="", max_length=10)
    company_id: int | None = None
    amount: float = Field(gt=0, le=1_000_000)
    due_date: str | None = None


def next_number(s: Session, now: datetime) -> str:
    n = s.scalar(select(func.count()).select_from(Approval)) or 0
    return f"SCH-{now.year}-{n + 1:04d}"


def create(s: Session, me: Agent, body: NewApproval, now: datetime) -> Approval:
    if body.kind == "supplier_invoice" and (not body.supplier.strip() or not body.due_date):
        raise HTTPException(422, "Pri faktúre dodávateľa vyplňte dodávateľa a splatnosť.")
    if body.kind == "credit_note" and not (body.company_id and s.get(Company, body.company_id)):
        raise HTTPException(422, "Pri dobropise vyberte zákazníka.")
    due = None
    if body.due_date:
        try:
            due = datetime.fromisoformat(body.due_date[:10])
        except ValueError as e:
            raise HTTPException(422, "Splatnosť nie je platný dátum.") from e
    steps = finance.approval_steps(body.kind, body.amount, me.department_id, me.id, org(s))
    a = Approval(
        number=next_number(s, now),
        kind=body.kind,
        title=body.title.strip(),
        description=body.description.strip(),
        supplier=body.supplier.strip() or (me.name if body.kind == "expense" else ""),
        supplier_vs=finance.digits(body.supplier_vs),
        company_id=body.company_id if body.kind == "credit_note" else None,
        amount=round(body.amount, 2),
        department_id=me.department_id,
        requested_by_id=me.id,
        created_at=now,
        due_at=due,
        status="pending",
        steps=steps,
        step=0,
        step_since=now,
    )
    s.add(a)
    s.flush()
    return a


@router.post("/approvals")
def new_approval(body: NewApproval, s: DB, me: Me) -> dict[str, Any]:
    now = clock.now()
    a = create(s, me, body, now)
    who = names(s)
    cur = current(a)
    audit(s, me, "approval.create", "approval", a.id, f"{a.number}: {a.title}, {a.amount:.2f} €")
    webhooks.emit(s, "approval.requested", event_data(a, who))
    s.commit()
    return {
        **approval_out(s, a, me, who, now, detail=True),
        "message": f"Žiadosť {a.number} čaká na: {who.get(cur['approver_id'], '') if cur else ''}.",
    }


def event_data(a: Approval, who: dict[int, str]) -> dict[str, Any]:
    cur = current(a)
    return {
        "number": a.number,
        "kind": a.kind,
        "title": a.title,
        "amount": a.amount,
        "status": a.status,
        "waiting_on": who.get(cur["approver_id"]) if cur else None,
        "requested_by": who.get(a.requested_by_id),
    }


class Decision(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    comment: str = Field(default="", max_length=500)


@router.post("/approvals/{aid}/decide")
def decide(aid: int, body: Decision, s: DB, me: Me) -> dict[str, Any]:
    now = clock.now()
    a = get_approval(s, me, aid)
    cur = current(a)
    if cur is None:
        raise HTTPException(409, "Žiadosť už nečaká na schválenie.")
    if cur["approver_id"] != me.id:
        raise HTTPException(403, "Táto žiadosť teraz čaká na iného schvaľovateľa.")
    if body.decision == "rejected" and len(body.comment.strip()) < 5:
        raise HTTPException(422, "Pri zamietnutí napíšte dôvod, žiadateľ ho dostane.")
    steps = copy.deepcopy(a.steps)  # a JSON column only saves when the value is replaced
    steps[a.step].update(decision=body.decision, at=now.isoformat(), comment=body.comment.strip())
    a.steps = steps
    if body.decision == "rejected":
        a.status, a.decided_at = "rejected", now
    elif a.step + 1 < len(steps):
        a.step, a.step_since, a.reminded_at = a.step + 1, now, None
    else:
        a.status, a.decided_at = "approved", now
    who = names(s)
    verb = "zamietol(a)" if body.decision == "rejected" else "schválil(a)"
    audit(s, me, f"approval.{body.decision}", "approval", a.id, f"{me.name} {verb} {a.number}")
    if a.status == "pending":
        webhooks.emit(s, "approval.requested", event_data(a, who))
    else:
        webhooks.emit(s, "approval.decided", event_data(a, who))
    s.commit()
    return approval_out(s, a, me, who, now, detail=True)


@router.post("/approvals/{aid}/remind")
def remind(aid: int, s: DB, me: Me) -> dict[str, Any]:
    """A task for the approver, at most once a day."""
    now = clock.now()
    a = get_approval(s, me, aid)
    cur = current(a)
    if cur is None:
        raise HTTPException(409, "Žiadosť už nečaká na schválenie.")
    if a.requested_by_id != me.id and not is_finance(s, me):
        raise HTTPException(403, "Pripomenúť môže žiadateľ alebo Fakturácia.")
    if a.reminded_at and now - a.reminded_at < timedelta(hours=24):
        raise HTTPException(409, "Pripomienka už odišla dnes.")
    s.add(
        Task(
            title=f"Schváliť {a.number}: {a.title} ({a.amount:.2f} €)",
            kind="todo",
            due_at=now,
            priority="high"
            if a.due_at and (a.due_at - now).days <= finance.DUE_SOON_DAYS
            else "normal",
            assignee_id=cur["approver_id"],
            company_id=a.company_id,
            created_at=now,
        )
    )
    a.reminded_at = now
    who = names(s)
    audit(
        s,
        me,
        "approval.remind",
        "approval",
        a.id,
        f"Pripomienka pre {who.get(cur['approver_id'])}: {a.number}",
    )
    s.commit()
    return {"ok": True, "message": f"{who.get(cur['approver_id'])} má úlohu v Úlohách a kalendári."}


@router.get("/payables/export.csv")
def export_payables(s: DB, me: Me) -> Response:
    """Approved, unpaid items as a CSV for the bank's bulk payment import."""
    require_finance(s, me)
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow(["Príjemca", "Suma", "Mena", "VS", "Správa pre prijímateľa", "Splatnosť"])
    for a in s.scalars(
        select(Approval).where(Approval.status == "approved").order_by(Approval.due_at)
    ):
        w.writerow(
            [
                a.supplier,
                f"{a.amount:.2f}".replace(".", ","),
                "EUR",
                a.supplier_vs,
                f"{a.number} {a.title}"[:140],
                a.due_at.strftime("%d.%m.%Y") if a.due_at else "",
            ]
        )
    return Response(
        "﻿" + out.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="prikaz-na-uhradu.csv"'},
    )


# ---- bank statement ---------------------------------------------------------------------------
def payment_out(s: Session, p: BankPayment, who: dict[int, str]) -> dict[str, Any]:
    def inv(oid: int | None) -> dict[str, Any] | None:
        o = s.get(Order, oid) if oid else None
        if o is None:
            return None
        c = s.get(Company, o.company_id)
        return {
            "order_id": o.id,
            "number": invoice_no(o),
            "company": {"id": c.id, "name": c.name} if c else None,
            "total": o.total,
            "paid": o.paid_at is not None,
        }

    a = s.get(Approval, p.approval_id) if p.approval_id else None
    return {
        "id": p.id,
        "booked_at": iso(p.booked_at),
        "amount": p.amount,
        "currency": p.currency,
        "vs": p.vs,
        "iban": p.counter_iban,
        "name": p.counter_name,
        "message": p.message,
        "status": p.status,
        "status_text": PAYMENT_STATUS[p.status],
        "rule_text": RULE_TEXT.get(p.rule, ""),
        "note": p.note,
        "invoice": inv(p.order_id),
        "suggested": inv(p.suggested_order_id),
        "approval": {"id": a.id, "number": a.number, "title": a.title} if a else None,
        "resolved_by": who.get(p.resolved_by_id) if p.resolved_by_id else None,
        "todo": p.status in TODO_STATES,
    }


@router.get("/bank/payments")
def list_payments(s: DB, me: Me, show: str = "todo") -> dict[str, Any]:
    """show: todo | in | out | all (the latest 200)."""
    require_finance(s, me)
    q = select(BankPayment).order_by(BankPayment.booked_at.desc(), BankPayment.id.desc())
    if show == "todo":
        q = q.where(BankPayment.status.in_(TODO_STATES))
    elif show == "in":
        q = q.where(BankPayment.amount > 0)
    elif show == "out":
        q = q.where(BankPayment.amount < 0)
    who = names(s)
    stmts = list(s.scalars(select(BankStatement).order_by(BankStatement.id.desc()).limit(5)))
    return {
        "items": [payment_out(s, p, who) for p in s.scalars(q.limit(200))],
        "statements": [
            {
                "id": st.id,
                "filename": st.filename,
                "imported_at": iso(st.imported_at),
                "lines": st.lines,
                "new": st.new,
                "duplicates": st.duplicates,
                "by": who.get(st.imported_by_id) if st.imported_by_id else None,
            }
            for st in stmts
        ],
        "open_invoices": [
            {"order_id": i.order_id, "vs": i.vs, "company": i.company, "remaining": i.remaining}
            for i in sorted(open_invoices(s), key=lambda i: i.company)
        ],
    }


class Statement(BaseModel):
    filename: str = Field(default="vypis.csv", max_length=120)
    content: str = Field(min_length=1, max_length=2_000_000)


def import_lines(
    s: Session, me: Agent | None, filename: str, lines: list[Line], now: datetime
) -> dict[str, Any]:
    st = BankStatement(
        filename=filename,
        imported_at=now,
        imported_by_id=me.id if me else None,
        lines=len(lines),
        new=0,
        duplicates=0,
    )
    s.add(st)
    s.flush()
    seen = set(s.scalars(select(BankPayment.line_hash)))
    counts: dict[str, int] = {}
    for line in lines:
        if line.key in seen:
            st.duplicates += 1
            continue
        seen.add(line.key)
        m = finance.match(line, open_invoices(s), open_payables(s))
        p = BankPayment(
            statement_id=st.id,
            line_hash=line.key,
            booked_at=line.booked_at,
            amount=line.amount,
            currency=line.currency,
            vs=line.vs,
            counter_iban=line.iban,
            counter_name=line.name[:120],
            message=line.message[:200],
            status=m.status,
        )
        s.add(p)
        book(s, p, m, now)
        st.new += 1
        counts[m.status] = counts.get(m.status, 0) + 1
    return {
        "statement_id": st.id,
        "lines": st.lines,
        "new": st.new,
        "duplicates": st.duplicates,
        "counts": counts,
    }


@router.post("/bank/import")
def import_statement(body: Statement, s: DB, me: Me) -> dict[str, Any]:
    require_finance(s, me)
    lines, problems = finance.parse_statement(body.content)
    if not lines:
        raise HTTPException(422, problems[0] if problems else "Vo výpise nie sú žiadne platby.")
    result = import_lines(s, me, body.filename, lines, clock.now())
    audit(
        s,
        me,
        "bank.import",
        "bank_statement",
        result["statement_id"],
        f"Výpis {body.filename}: {result['new']} nových platieb, {result['duplicates']} už načítaných",
    )
    s.commit()
    return {**result, "problems": problems}


def iban_for(r: random.Random) -> str:
    return "SK" + "".join(str(r.randint(0, 9)) for _ in range(22))


def money(v: float) -> str:
    return f"{v:.2f}".replace(".", ",")


@router.get("/bank/demo-statement")
def demo_statement(s: DB, me: Me) -> dict[str, str]:
    """A statement built from today's open invoices, so every matching case shows up once."""
    require_finance(s, me)
    now = clock.now()
    r = random.Random(1000 + (s.scalar(select(func.count()).select_from(BankStatement)) or 0))
    inv = sorted(open_invoices(s), key=lambda i: i.order_id)
    r.shuffle(inv)
    rows: list[list[str]] = []
    day = now.strftime("%d.%m.%Y")
    ref = iter(range(r.randint(100000, 800000), 10**7))

    def add(amount: float, vs: str, iban: str, name: str, msg: str) -> None:
        rows.append([day, money(amount), "EUR", vs, iban, name, msg, f"BNK{next(ref)}"])

    with_iban = [i for i in inv if i.iban]
    without = [i for i in inv if not i.iban]
    used: set[int] = set()

    def take(pool: list[OpenInvoice]) -> OpenInvoice | None:
        for i in pool:
            if i.order_id not in used and not any(
                abs(j.remaining - i.remaining) < CENT for j in inv if j.order_id != i.order_id
            ):
                used.add(i.order_id)
                return i
        return None

    for _ in range(3):  # paid by the book
        if i := take(inv):
            add(i.remaining, i.vs, i.iban or iban_for(r), i.company, f"Úhrada faktúry {i.vs}")
    if i := take(inv):  # VS only in the message
        add(i.remaining, "", i.iban or iban_for(r), i.company, f"FA {i.vs} dakujeme")
    if i := take(inv):  # half now
        add(round(i.remaining / 2, 2), i.vs, i.iban or iban_for(r), i.company, "Prvá splátka")
    if i := take(inv):  # paid twice the fee
        add(
            round(i.remaining + 25, 2),
            i.vs,
            i.iban or iban_for(r),
            i.company,
            "Úhrada vrátane dopravy",
        )
    if i := take(with_iban):  # a typo in the VS, but we know the account
        add(
            i.remaining,
            i.vs[:-1] + str((int(i.vs[-1]) + 3) % 10),
            i.iban or "",
            i.company,
            "Faktúra",
        )
    if i := take(without):  # no VS, a new account, but the name and the amount fit
        add(i.remaining, "", iban_for(r), i.company.upper(), "platba za tovar")
    add(round(r.uniform(150, 900), 2), "", iban_for(r), "Ing. Marek Holub", "zálohová platba")
    add(-12.90, "", "", "Banka", "Poplatok za vedenie účtu")
    for a in sorted(open_payables(s), key=lambda a: a.approval_id)[:2]:
        add(-a.amount, a.vs, iban_for(r), a.supplier, a.supplier)
    add(-1850.00, "20261207", iban_for(r), "Rýchla Preprava s.r.o.", "faktura 20261207")
    rows.append(list(rows[0]))  # the bank sent one line twice: it is booked once
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow(
        [
            "Dátum",
            "Suma",
            "Mena",
            "VS",
            "Protiúčet",
            "Názov protistrany",
            "Správa pre prijímateľa",
            "Referencia",
        ]
    )
    w.writerows(rows)
    return {"filename": f"vypis-{now:%Y-%m-%d}.csv", "content": out.getvalue()}


def get_payment(s: Session, pid: int) -> BankPayment:
    p = s.get(BankPayment, pid)
    if p is None:
        raise HTTPException(404, "Platba neexistuje.")
    return p


class Confirm(BaseModel):
    order_id: int


@router.post("/bank/payments/{pid}/confirm")
def confirm(pid: int, body: Confirm, s: DB, me: Me) -> dict[str, Any]:
    """A person decides which invoice an incoming payment pays. The account is remembered."""
    require_finance(s, me)
    now = clock.now()
    p = get_payment(s, pid)
    if p.status not in TODO_STATES or p.amount <= 0:
        raise HTTPException(409, "Táto platba už je vyriešená.")
    inv = next((i for i in open_invoices(s) if i.order_id == body.order_id), None)
    if inv is None:
        raise HTTPException(422, "Faktúra už je uhradená alebo neexistuje.")
    diff = round(p.amount - inv.remaining, 2)
    status = "matched" if abs(diff) < CENT else "partial" if diff < 0 else "overpaid"
    rule = p.rule if p.suggested_order_id == inv.order_id else "manual"
    note = (
        ""
        if status == "matched"
        else (f"Chýba ešte {-diff:.2f} €." if diff < 0 else f"Preplatok {diff:.2f} €.")
    )
    book(s, p, Match(status, rule, inv.order_id, note=note), now)
    p.suggested_order_id, p.resolved_by_id = None, me.id
    learned = ""
    co = s.get(Company, inv.company_id)
    if co and p.counter_iban and not co.iban:
        co.iban = p.counter_iban
        learned = " Účet firmy si CRM zapamätalo pre ďalšie platby."
    o = s.get(Order, inv.order_id)
    audit(
        s,
        me,
        "bank.confirm",
        "bank_payment",
        p.id,
        f"Platba {p.amount:.2f} € spárovaná s {invoice_no(o) if o else ''}",
    )
    s.commit()
    return {
        **payment_out(s, p, names(s)),
        "message": f"Spárované s faktúrou {invoice_no(o) if o else ''}.{learned}",
    }


class Ignore(BaseModel):
    note: str = Field(min_length=5, max_length=200)


@router.post("/bank/payments/{pid}/ignore")
def ignore(pid: int, body: Ignore, s: DB, me: Me) -> dict[str, Any]:
    require_finance(s, me)
    p = get_payment(s, pid)
    if p.status not in TODO_STATES:
        raise HTTPException(409, "Táto platba už je vyriešená.")
    p.status, p.note, p.suggested_order_id = "ignored", body.note.strip(), None
    p.resolved_by_id, p.resolved_at = me.id, clock.now()
    audit(s, me, "bank.ignore", "bank_payment", p.id, f"Platba {p.amount:.2f} € odložená: {p.note}")
    s.commit()
    return payment_out(s, p, names(s))


# ---- receivables ------------------------------------------------------------------------------
REMINDER = {
    1: (
        "Pripomienka úhrady faktúry {no}",
        "dovoľujeme si pripomenúť faktúru {no}, ktorá bola splatná {due}. "
        "Na úhradu zostáva {rest} €, variabilný symbol {vs}.\n\n"
        "Ak ste ju medzičasom uhradili, považujte túto správu za bezpredmetnú.",
    ),
    2: (
        "Druhá upomienka: faktúra {no}",
        "faktúra {no} je {days} dní po splatnosti a na úhradu zostáva {rest} € "
        "(variabilný symbol {vs}). Prosíme o úhradu do 7 dní alebo o krátku správu, "
        "ak je s faktúrou niečo v neporiadku.",
    ),
    3: (
        "Posledná upomienka pred pozastavením dodávok: {no}",
        "faktúra {no} je {days} dní po splatnosti, na úhradu zostáva {rest} € "
        "(variabilný symbol {vs}). Ak ju neuhradíte do 7 dní, budeme musieť pozastaviť "
        "ďalšie dodávky. Ak potrebujete splátky, ozvite sa nám a dohodneme sa.",
    ),
}


def receivable_out(o: Order, c: Company, remaining: float, now: datetime) -> dict[str, Any]:
    due = o.created_at + timedelta(days=PAYMENT_DAYS)
    days = (now.date() - due.date()).days
    recent = o.reminded_at is not None and now - o.reminded_at < timedelta(days=REMINDER_GAP_DAYS)
    return {
        "order_id": o.id,
        "number": invoice_no(o),
        "vs": vs_of(o),
        "company": {"id": c.id, "name": c.name},
        "total": o.total,
        "remaining": remaining,
        "partly_paid": remaining < o.total - CENT,
        "issued_at": iso(o.created_at),
        "due_at": iso(due),
        "days_overdue": max(days, 0),
        "overdue": days > 0,
        "paid_at": iso(o.paid_at),
        "reminder_level": o.reminder_level,
        "reminded_at": iso(o.reminded_at),
        "can_remind": o.paid_at is None
        and days > 0
        and o.reminder_level < MAX_REMINDERS
        and not recent,
    }


@router.get("/receivables")
def receivables(s: DB, me: Me, show: str = "unpaid") -> dict[str, Any]:
    """show: unpaid | overdue | paid (the latest 100)."""
    require_finance(s, me)
    now = clock.now()
    paid = paid_sums(s)
    q = (
        select(Order, Company)
        .join(Company, Company.id == Order.company_id)
        .where(Order.status == "invoiced")
    )
    q = q.where(Order.paid_at.is_not(None)) if show == "paid" else q.where(Order.paid_at.is_(None))
    rows = [
        receivable_out(
            o, c, round(o.total - paid.get(o.id, 0.0), 2) if o.paid_at is None else 0.0, now
        )
        for o, c in s.execute(q.order_by(Order.created_at))
    ]
    if show == "overdue":
        rows = [x for x in rows if x["overdue"]]
    if show == "paid":
        rows = sorted(rows, key=lambda x: x["paid_at"] or "", reverse=True)[:100]
    else:
        rows.sort(key=lambda x: -x["days_overdue"])
    return {"items": rows, "sum": round(sum(x["remaining"] for x in rows), 2)}


@router.post("/receivables/{oid}/reminder")
def send_reminder(oid: int, s: DB, me: Me) -> dict[str, Any]:
    require_finance(s, me)
    now = clock.now()
    o = s.get(Order, oid)
    if o is None or o.status != "invoiced":
        raise HTTPException(404, "Faktúra neexistuje.")
    c = s.get(Company, o.company_id)
    assert c is not None
    row = receivable_out(o, c, round(o.total - paid_sums(s).get(o.id, 0.0), 2), now)
    if not row["can_remind"]:
        raise HTTPException(
            409,
            "Upomienku teraz poslať nemožno: faktúra je uhradená, nie je po splatnosti, "
            f"odišli už {MAX_REMINDERS} upomienky, alebo posledná odišla pred menej ako "
            f"{REMINDER_GAP_DAYS} dňami.",
        )
    contact = s.scalars(
        select(Contact)
        .where(Contact.company_id == c.id)
        .order_by(Contact.is_primary.desc(), Contact.id)
    ).first()
    if contact is None:
        raise HTTPException(422, "Firma nemá kontakt, kam poslať upomienku.")
    level = o.reminder_level + 1
    due = o.created_at + timedelta(days=PAYMENT_DAYS)
    subject, text = REMINDER[level]
    fill = {
        "no": invoice_no(o),
        "due": f"{due.day}. {due.month}. {due.year}",
        "rest": money(row["remaining"]),
        "vs": vs_of(o),
        "days": row["days_overdue"],
    }
    dept = s.get(Department, bill_id(s))
    assert dept is not None
    body = f"Dobrý deň,\n\n{text.format(**fill)}\n\nS pozdravom\n{me.name}\nFakturácia, Vektra Servis s.r.o."
    s.add(
        Email(
            thread_key=f"fa-{o.id}",
            direction="out",
            folder="sent",
            mailbox_department_id=dept.id,
            from_addr=f"Fakturácia Vektra Servis <{dept.mailbox}>",
            to_addr=f"{contact.name} <{contact.email}>",
            subject=subject.format(**fill),
            body=body,
            read=True,
            company_id=c.id,
            contact_id=contact.id,
            agent_id=me.id,
            created_at=now,
        )
    )
    o.reminder_level, o.reminded_at = level, now
    audit(
        s,
        me,
        "invoice.reminder",
        "order",
        o.id,
        f"{level}. upomienka k {invoice_no(o)} pre {c.name}",
    )
    s.commit()
    return {
        **receivable_out(o, c, row["remaining"], now),
        "message": f"{level}. upomienka odišla na {contact.email}.",
    }


# ---- demo data --------------------------------------------------------------------------------
SUPPLIERS = [
    # kind, supplier, title, low, high, department
    (
        "supplier_invoice",
        "Dielex s.r.o.",
        "Náhradné diely pre kávovary, december",
        380,
        2400,
        "TECH",
    ),
    (
        "supplier_invoice",
        "Chladtech Slovakia s.r.o.",
        "Kompresory do chladiacich vitrín, 4 ks",
        1800,
        4200,
        "TECH",
    ),
    ("supplier_invoice", "Kancelária Plus s.r.o.", "Kancelárske potreby a toner", 90, 420, "CUST"),
    ("supplier_invoice", "Rýchla Preprava s.r.o.", "Doprava zásielok, november", 900, 3100, "LOG"),
    (
        "supplier_invoice",
        "NetSieť a.s.",
        "Servisná zmluva na sieť a pokladnice, Q1",
        1200,
        2600,
        "IT",
    ),
    (
        "supplier_invoice",
        "Servisné vozidlá Mlynár s.r.o.",
        "Leasing servisných dodávok, 3 vozidlá",
        5200,
        7800,
        "TECH",
    ),
    (
        "supplier_invoice",
        "Softvér Pre Firmy s.r.o.",
        "Licencie na účtovný program, rok 2027",
        2800,
        6400,
        "BILL",
    ),
    (
        "supplier_invoice",
        "Veľtrhy Gastro s.r.o.",
        "Stánok na veľtrhu Gastro 2027",
        3900,
        9800,
        "SALES",
    ),
    ("expense", "", "Cestovné náhrady, servisné výjazdy Košice", 60, 340, "TECH"),
    ("expense", "", "Školenie konvektomatov Vapor u výrobcu", 450, 1350, "TECH"),
    ("expense", "", "Občerstvenie na stretnutie so zákazníkom", 40, 160, "SALES"),
    ("expense", "", "Náradie: sada momentových kľúčov", 180, 620, "TECH"),
    ("credit_note", "", "Dobropis: reklamácia mlynčeka, vrátenie 1 ks", 150, 900, "CUST"),
    ("credit_note", "", "Dobropis: zľava za oneskorený servisný zásah", 60, 400, "CUST"),
    ("credit_note", "", "Dobropis: vrátený tovar, chybná dodávka", 300, 1600, "LOG"),
]
REJECT_REASONS = [
    "Rovnaký tovar máme na sklade, objednajte najprv odtiaľ.",
    "Chýba dodací list, bez neho faktúru nepodpíšem.",
    "Suma nesedí s ponukou, dodávateľ ponúkol o 12 % menej.",
    "Zľava za meškanie patrí len pri zmluve Premium.",
]


def seed_finance(s: Session, r: random.Random, now: datetime) -> None:
    """Known accounts, unpaid recent invoices, payment history and approvals in every state."""
    companies = list(s.scalars(select(Company).order_by(Company.id)))
    for c in companies:
        if r.random() < 0.6:
            c.iban = iban_for(r)
    # The newest invoices are still unpaid: the demo statement pays some of them.
    recent = list(
        s.scalars(
            select(Order)
            .where(Order.status == "invoiced", Order.created_at > now - timedelta(days=24))
            .order_by(Order.created_at.desc())
        )
    )
    for o in recent[:10]:
        o.paid_at = None
    # History: every paid invoice came on a weekly statement.
    by_co = {c.id: c for c in companies}
    weeks: dict[str, BankStatement] = {}
    for n, o in enumerate(
        s.scalars(
            select(Order)
            .where(Order.status == "invoiced", Order.paid_at.is_not(None))
            .order_by(Order.paid_at)
        ),
        start=1,
    ):
        assert o.paid_at is not None
        wk = o.paid_at.strftime("%G-%V")
        if wk not in weeks:
            weeks[wk] = BankStatement(
                filename=f"vypis-{wk}.csv", imported_at=o.paid_at, lines=0, new=0, duplicates=0
            )
            s.add(weeks[wk])
            s.flush()
        st = weeks[wk]
        st.lines += 1
        st.new += 1
        c = by_co[o.company_id]
        rule = r.choices(["vs", "iban_amount", "manual"], weights=[86, 9, 5])[0]
        if rule == "iban_amount" and not c.iban:
            rule = "vs"
        s.add(
            BankPayment(
                statement_id=st.id,
                line_hash=f"seed-{n:06d}",
                booked_at=o.paid_at,
                amount=o.total,
                vs="" if rule != "vs" else vs_of(o),
                counter_iban=c.iban or iban_for(r),
                counter_name=c.name,
                message="Úhrada faktúry" if rule == "vs" else "platba",
                status="matched",
                rule=rule,
                order_id=o.id,
                resolved_at=o.paid_at,
            )
        )
    for o in s.scalars(select(Order).where(Order.status == "invoiced", Order.paid_at.is_(None))):
        late = (now - o.created_at).days - PAYMENT_DAYS
        if late > 20:
            o.reminder_level = min(MAX_REMINDERS, late // 25 + 1)
            o.reminded_at = now - timedelta(days=r.randint(8, 20))
    seed_approvals(s, r, now)


def seed_approvals(s: Session, r: random.Random, now: datetime) -> None:
    o = org(s)
    depts = {d.code: d for d in s.scalars(select(Department))}
    staff: dict[int, list[Agent]] = {}
    for ag in s.scalars(select(Agent).where(Agent.active.is_(True), Agent.role == "agent")):
        staff.setdefault(ag.department_id, []).append(ag)
    customers = list(s.scalars(select(Company.id)))
    # (how many, final state); pending ones stop at a random step
    plan = ["pending"] * 11 + ["approved"] * 6 + ["paid"] * 7 + ["rejected"] * 3
    r.shuffle(plan)
    for k, state in enumerate(plan, start=1):
        kind, supplier, title, lo, hi, code = SUPPLIERS[(k * 7) % len(SUPPLIERS)]
        dept = depts[code]
        requester = r.choice(staff.get(dept.id) or [s.get(Agent, o.head_of[dept.id].id)])
        assert requester is not None
        amount = round(r.uniform(lo, hi), 2)
        age = r.randint(1, 6) if state == "pending" else r.randint(6, 40)
        created = now - timedelta(days=age, hours=r.randint(0, 8))
        steps = finance.approval_steps(kind, amount, dept.id, requester.id, o)
        a = Approval(
            number=f"SCH-{created.year}-{k:04d}",
            kind=kind,
            title=title,
            description="",
            supplier=supplier or (requester.name if kind == "expense" else ""),
            supplier_vs=str(r.randint(20260000, 20269999)) if kind == "supplier_invoice" else "",
            company_id=r.choice(customers) if kind == "credit_note" else None,
            amount=amount,
            department_id=dept.id,
            requested_by_id=requester.id,
            created_at=created,
            due_at=created + timedelta(days=14) if kind == "supplier_invoice" else None,
            status=state,
            steps=steps,
            step=0,
            step_since=created,
        )
        if kind == "credit_note":
            co = s.get(Company, a.company_id)
            a.supplier = co.name if co else ""
        at = created
        stop = r.randint(0, len(steps) - 1) if state == "pending" else len(steps)
        for i, st in enumerate(steps):
            if i == stop:
                break
            at = at + timedelta(hours=r.randint(3, 40))
            reject = state == "rejected" and i == len(steps) - 1
            st.update(
                decision="rejected" if reject else "approved",
                at=at.isoformat(),
                comment=r.choice(REJECT_REASONS) if reject else "",
            )
        if state == "pending":
            a.step, a.step_since = stop, at
        else:
            a.step, a.decided_at = len(steps) - 1, at
        s.add(a)
        s.flush()
        if state == "paid":
            a.paid_at = at + timedelta(days=r.randint(1, 5))
            s.add(
                BankPayment(
                    line_hash=f"seed-out-{k:04d}",
                    booked_at=a.paid_at,
                    amount=-a.amount,
                    vs=a.supplier_vs,
                    counter_iban=iban_for(r),
                    counter_name=a.supplier,
                    message=a.supplier_vs or a.title[:60],
                    status="outgoing",
                    rule="payable",
                    approval_id=a.id,
                    resolved_at=a.paid_at,
                )
            )
    # One supplier invoice falls due in two days and still waits: the overview must say so.
    first = s.scalars(
        select(Approval)
        .where(Approval.status == "pending", Approval.kind == "supplier_invoice")
        .order_by(Approval.id)
    ).first()
    if first:
        first.due_at = now + timedelta(days=2)
