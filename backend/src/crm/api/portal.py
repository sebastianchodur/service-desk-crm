"""P12 customer portal: what a customer may see and do, for their own company only.

The portal is a separate app at /portal with its own sign-in: no password, a one-time link
sent by e-mail (valid 15 minutes, single use), then an HttpOnly session cookie. Every query
below is filtered by the signed-in contact's company; internal notes, priorities set by
agents and other companies' data never leave this module.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import random
import secrets
from datetime import datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from crm import clock, learning, mail, orders
from crm.api import coaching
from crm.api.core import DB, Me, audit, iso
from crm.api.tickets import TicketCreate, create_ticket
from crm.models import (
    Agent,
    Article,
    Company,
    Contact,
    Contract,
    Department,
    Equipment,
    Order,
    PortalLink,
    PortalSession,
    Ticket,
    TicketMessage,
)

router = APIRouter(prefix="/api/portal", tags=["portal"])
staff = APIRouter(prefix="/api/contacts", tags=["portal"])  # agents grant or take away access

COOKIE = "portal_session"
INTERNAL_CATEGORIES = [coaching.CATEGORY]
LINK_TTL = timedelta(minutes=15)
SESSION_TTL = timedelta(days=7)
LINKS_PER_HOUR = 5
REOPEN_DAYS = 14
PAYMENT_DAYS = 14
PORTAL_URL = os.environ.get("CRM_PORTAL_URL", "http://localhost:8020/portal")
LOGIN_SENT = (
    "Ak je e-mail u nás registrovaný, poslali sme naň odkaz na prihlásenie. Platí 15 minút."
)

STATUS = {
    "new": "Prijaté",
    "open": "Riešime",
    "pending": "Čakáme na vás",
    "on_hold": "Pozastavené",
    "resolved": "Vyriešené",
    "closed": "Uzavreté",
}
ORDER_STATUS = {
    "new": "Prijatá",
    "shipped": "Na ceste",
    "delivered": "Doručená",
    "invoiced": "Vyfakturovaná",
    "returned": "Vrátená",
}
# What the customer picks -> which department and category the ticket gets.
TOPICS: dict[str, tuple[str, str, str]] = {
    "porucha": ("TECH", "Porucha zariadenia", "Zariadenie nefunguje alebo hlási chybu"),
    "pokladnica": ("IT", "Pokladnica a IT", "Pokladnica, eKasa, sieť, tlačiareň bločkov"),
    "faktura": ("BILL", "Faktúra a platby", "Faktúra, platba, dobropis"),
    "dorucenie": ("LOG", "Doručenie a vrátenie", "Zásielka, poškodený tovar, vrátenie dielu"),
    "zmluva": ("CUST", "Zmluva a iné", "Servisná zmluva, zmena kontaktu, iná otázka"),
}
URGENCY: dict[str, tuple[str, str]] = {
    "stoji": ("urgent", "Prevádzka stojí"),
    "obmedzuje": ("high", "Obmedzuje nás to"),
    "otazka": ("normal", "Otázka alebo drobnosť"),
}
TIER = {
    "premium": ("Premium", "Zásah do 4 hodín, 24/7, náhradné zariadenie zdarma."),
    "business": ("Business", "Zásah do 8 hodín v pracovné dni."),
    "standard": ("Standard", "Zásah podľa voľnej kapacity v pracovné dni."),
}


def customer_tickets(company_id: int) -> tuple[ColumnElement[bool], ...]:
    """The company's tickets the customer may see: not internal ones like call coaching (P8)."""
    return (Ticket.company_id == company_id, Ticket.category.not_in(INTERNAL_CATEGORIES))


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def sk_date(d: datetime | None) -> str | None:
    return f"{d.day}. {d.month}. {d.year}" if d else None


# ---- sign-in -------------------------------------------------------------------------------
def current_contact(request: Request, s: DB) -> Contact:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Prihláste sa")
    ps = s.scalars(select(PortalSession).where(PortalSession.token_hash == digest(token))).first()
    if ps is None or ps.ended_at is not None or ps.expires_at < clock.now():
        raise HTTPException(401, "Prihlásenie vypršalo, prihláste sa znova")
    c = s.get(Contact, ps.contact_id)
    if c is None or not c.portal_access:
        raise HTTPException(401, "Prístup do portálu bol zrušený")
    return c


Customer = Annotated[Contact, Depends(current_contact)]


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=120)


def send_link(s: Session, c: Contact, token: str) -> None:
    """Straight to SMTP, not into the CRM mailbox: agents must not see a working sign-in link."""
    if not mail.enabled():
        return
    cust = s.scalars(select(Department).where(Department.code == "CUST")).one()
    body = (
        f"Dobrý deň,\n\nprihláste sa do zákazníckeho portálu Vektra Servis týmto odkazom:\n\n"
        f"{PORTAL_URL}#/login/{token}\n\n"
        "Odkaz platí 15 minút a dá sa použiť raz. Ak ste o prihlásenie nežiadali, "
        "e-mail ignorujte.\n\nVektra Servis"
    )
    with contextlib.suppress(OSError):  # same answer either way; the customer can ask again
        mail.smtp_send(
            mail.build_message(
                f"Vektra Servis <{cust.mailbox}>",
                c.email,
                "",
                "Prihlásenie do zákazníckeho portálu",
                body,
            )
        )


@router.post("/login")
def login(data: LoginIn, s: DB) -> dict[str, Any]:
    """The same answer whether the e-mail exists or not, so nobody can probe for customers."""
    now = clock.now()
    out: dict[str, Any] = {"message": LOGIN_SENT}
    c = s.scalars(
        select(Contact).where(
            func.lower(Contact.email) == data.email.strip().lower(), Contact.portal_access.is_(True)
        )
    ).first()
    if c is not None:
        recent = s.scalar(
            select(func.count())
            .select_from(PortalLink)
            .where(PortalLink.contact_id == c.id, PortalLink.created_at > now - timedelta(hours=1))
        )
        if (recent or 0) < LINKS_PER_HOUR:
            token = secrets.token_urlsafe(32)
            s.add(
                PortalLink(
                    contact_id=c.id,
                    token_hash=digest(token),
                    created_at=now,
                    expires_at=now + LINK_TTL,
                )
            )
            send_link(s, c, token)
            if not mail.enabled():  # local demo without a mail server: show the link instead
                out["demo_link"] = f"#/login/{token}"
    if mail.enabled():
        out["demo_inbox"] = os.environ.get("CRM_PORTAL_INBOX_URL", "http://localhost:8025")
    s.commit()
    return out


class SessionIn(BaseModel):
    token: str = Field(min_length=20, max_length=100)


@router.post("/session")
def start_session(data: SessionIn, response: Response, s: DB) -> dict[str, Any]:
    now = clock.now()
    link = s.scalars(select(PortalLink).where(PortalLink.token_hash == digest(data.token))).first()
    if link is None or link.used_at is not None or link.expires_at < now:
        raise HTTPException(401, "Odkaz už neplatí. Vyžiadajte si nový.")
    link.used_at = now
    token = secrets.token_urlsafe(32)
    s.add(
        PortalSession(
            contact_id=link.contact_id,
            token_hash=digest(token),
            created_at=now,
            expires_at=now + SESSION_TTL,
        )
    )
    c = s.get(Contact, link.contact_id)
    assert c is not None
    audit(
        s,
        None,
        "portal.login",
        "contact",
        c.id,
        f"{c.name} sa prihlásil(a) do zákazníckeho portálu",
    )
    s.commit()
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=os.environ.get("CRM_SECURE_COOKIES") == "1",
        path="/api/portal",
    )
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response, s: DB) -> dict[str, Any]:
    token = request.cookies.get(COOKIE)
    if token:
        ps = s.scalars(
            select(PortalSession).where(PortalSession.token_hash == digest(token))
        ).first()
        if ps and ps.ended_at is None:
            ps.ended_at = clock.now()
            s.commit()
    response.delete_cookie(COOKIE, path="/api/portal")
    return {"ok": True}


@router.get("/demo-accounts")
def demo_accounts(s: DB) -> list[dict[str, str]]:
    """Made-up customers to try the portal with. A real portal would not have this."""
    rows = s.scalars(
        select(Contact)
        .where(Contact.portal_access.is_(True), Contact.is_primary.is_(True))
        .order_by(Contact.id)
        .limit(4)
    )
    return [{"email": c.email, "name": c.name, "company": c.company.name} for c in rows]


class AccessIn(BaseModel):
    allowed: bool


@staff.put("/{cid}/portal-access")
def set_access(cid: int, data: AccessIn, s: DB, me: Me) -> dict[str, Any]:
    """Taking access away also ends every open portal session of that contact."""
    c = s.get(Contact, cid)
    if c is None:
        raise HTTPException(404, "Kontakt neexistuje")
    c.portal_access = data.allowed
    if not data.allowed:
        for ps in s.scalars(
            select(PortalSession).where(
                PortalSession.contact_id == cid, PortalSession.ended_at.is_(None)
            )
        ):
            ps.ended_at = clock.now()
    what = "povolil(a)" if data.allowed else "zrušil(a)"
    audit(
        s, me, "portal.access", "contact", cid, f"{me.name} {what} prístup do portálu pre {c.name}"
    )
    s.commit()
    return {"portal_access": c.portal_access}


# ---- overview ------------------------------------------------------------------------------
def invoice_of(o: Order, now: datetime) -> dict[str, Any] | None:
    if o.status != "invoiced":
        return None
    due = o.created_at + timedelta(days=PAYMENT_DAYS)
    return {
        "number": "FA-" + o.number.split("-")[1],
        "due": sk_date(due),
        "paid": o.paid_at is not None,
        "paid_at": sk_date(o.paid_at),
        "overdue": o.paid_at is None and due < now,
    }


@router.get("/me")
def me(c: Customer, s: DB) -> dict[str, Any]:
    now = clock.now()
    co = c.company
    open_tickets = s.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(*customer_tickets(co.id), Ticket.status.in_(["new", "open", "pending", "on_hold"]))
    )
    waiting = s.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(*customer_tickets(co.id), Ticket.status == "pending")
    )
    unpaid = [
        inv
        for o in s.scalars(
            select(Order).where(
                Order.company_id == co.id, Order.status == "invoiced", Order.paid_at.is_(None)
            )
        )
        if (inv := invoice_of(o, now))
    ]
    service = s.scalars(
        select(Equipment)
        .where(Equipment.company_id == co.id)
        .order_by(Equipment.next_service_at)
        .limit(1)
    ).first()
    contract = s.scalars(
        select(Contract)
        .where(Contract.company_id == co.id, Contract.status != "ended")
        .order_by(Contract.end.desc())
    ).first()
    tier, promise = TIER.get(co.tier, TIER["standard"])
    return {
        "contact": {"name": c.name, "email": c.email, "phone": c.phone, "position": c.position},
        "company": {
            "name": co.name,
            "address": co.address,
            "ico": co.ico,
            "tier": tier,
            "promise": promise,
        },
        "contract": {
            "number": contract.number,
            "product": contract.product,
            "end": sk_date(contract.end),
        }
        if contract
        else None,
        "open_tickets": open_tickets or 0,
        "waiting_for_you": waiting or 0,
        "unpaid": {"count": len(unpaid), "overdue": sum(i["overdue"] for i in unpaid)},
        "next_service": {"model": service.model, "date": sk_date(service.next_service_at)}
        if service
        else None,
        "topics": [{"key": k, "label": v[1], "hint": v[2]} for k, v in TOPICS.items()],
        "urgency": [{"key": k, "label": v[1]} for k, v in URGENCY.items()],
    }


# ---- tickets -------------------------------------------------------------------------------
def own_ticket(s: Session, c: Contact, number: str) -> Ticket:
    t = s.scalars(
        select(Ticket).where(Ticket.number == number, *customer_tickets(c.company_id))
    ).first()
    if t is None or t.merged_into_id is not None:
        raise HTTPException(404, "Hlásenie neexistuje")
    return t


def can_reopen(t: Ticket, now: datetime) -> bool:
    return (
        t.status == "resolved"
        and t.resolved_at is not None
        and now - t.resolved_at <= timedelta(days=REOPEN_DAYS)
    )


def ticket_out(
    s: Session, t: Ticket, now: datetime, *, detail: bool = False, viewer: int | None = None
) -> dict[str, Any]:
    dept = s.get(Department, t.department_id)
    eq = s.get(Equipment, t.equipment_id) if t.equipment_id else None
    out: dict[str, Any] = {
        "number": t.number,
        "subject": t.subject,
        "status": t.status,
        "status_text": STATUS[t.status],
        "category": t.category,
        "department": dept.name if dept else "",
        "created_at": iso(t.created_at),
        "updated_at": iso(t.updated_at),
        "promise": iso(t.resolution_due) if t.status in ("new", "open", "on_hold") else None,
        "late": t.status in ("new", "open", "on_hold") and t.resolution_due < now,
        "equipment": {"id": eq.id, "model": eq.model, "location": eq.location} if eq else None,
        "satisfaction": t.satisfaction,
        "can_rate": t.status in ("resolved", "closed") and t.satisfaction is None,
        "can_reply": t.status in ("new", "open", "pending", "on_hold") or can_reopen(t, now),
    }
    if detail:
        msgs = s.scalars(
            select(TicketMessage)
            .where(TicketMessage.ticket_id == t.id, TicketMessage.kind.in_(["customer", "reply"]))
            .order_by(TicketMessage.created_at, TicketMessage.id)
        )
        rows = []
        for m in msgs:
            if m.kind == "reply":
                a = s.get(Agent, m.agent_id) if m.agent_id else None
                who = (
                    f"{a.name.split()[0]}, {dept.name if dept else 'Vektra Servis'}"
                    if a
                    else "Vektra Servis"
                )
            else:
                ct = s.get(Contact, m.contact_id) if m.contact_id else None
                who = ct.name if ct else "Vy"
            rows.append(
                {
                    "from": "us" if m.kind == "reply" else "customer",
                    "who": who,
                    "mine": m.kind != "reply" and m.contact_id == viewer,
                    "body": m.body,
                    "at": iso(m.created_at),
                }
            )
        out["messages"] = rows
    return out


@router.get("/tickets")
def tickets(c: Customer, s: DB, status: str = "open") -> dict[str, Any]:
    now = clock.now()
    q = select(Ticket).where(*customer_tickets(c.company_id), Ticket.merged_into_id.is_(None))
    if status == "open":
        q = q.where(Ticket.status.in_(["new", "open", "pending", "on_hold"]))
    elif status == "closed":
        q = q.where(Ticket.status.in_(["resolved", "closed"]))
    rows = list(s.scalars(q.order_by(Ticket.updated_at.desc()).limit(100)))
    return {"items": [ticket_out(s, t, now) for t in rows]}


@router.get("/tickets/{number}")
def ticket(number: str, c: Customer, s: DB) -> dict[str, Any]:
    return ticket_out(s, own_ticket(s, c, number), clock.now(), detail=True, viewer=c.id)


class NewTicketIn(BaseModel):
    topic: str
    urgency: str
    subject: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=10, max_length=4000)
    equipment_id: int | None = None
    callback_phone: str | None = Field(default=None, max_length=32)


@router.post("/tickets")
def new_ticket(data: NewTicketIn, c: Customer, s: DB) -> dict[str, Any]:
    if data.topic not in TOPICS or data.urgency not in URGENCY:
        raise HTTPException(422, "Vyberte, čoho sa hlásenie týka a ako veľmi to súri")
    eq = None
    if data.equipment_id is not None:
        eq = s.get(Equipment, data.equipment_id)
        if eq is None or eq.company_id != c.company_id:
            raise HTTPException(422, "Zariadenie nepatrí vašej firme")
    code, category, _hint = TOPICS[data.topic]
    dept = s.scalars(select(Department).where(Department.code == code)).one()
    body = data.body.strip()
    if eq:
        body += f"\n\nZariadenie: {eq.model}, výrobné číslo {eq.serial}, {eq.location}."
    if data.callback_phone:
        body += f"\nTelefón na spätné volanie: {data.callback_phone.strip()}"
    now = clock.now()
    t = create_ticket(
        s,
        None,
        TicketCreate(
            subject=data.subject.strip(),
            body=body,
            contact_id=c.id,
            department_id=dept.id,
            priority=URGENCY[data.urgency][0],
            category=category,
            channel="portal",
            tags=["portál"],
            notify_email=True,
        ),
        created_at=now,
    )
    t.equipment_id = eq.id if eq else None
    audit(
        s,
        None,
        "portal.ticket",
        "ticket",
        t.id,
        f"{t.number} nahlásil(a) {c.name} cez zákaznícky portál",
    )
    s.commit()
    return ticket_out(s, t, now, detail=True, viewer=c.id)


class ReplyIn(BaseModel):
    body: str = Field(min_length=2, max_length=4000)


@router.post("/tickets/{number}/reply")
def reply(number: str, data: ReplyIn, c: Customer, s: DB) -> dict[str, Any]:
    now = clock.now()
    t = own_ticket(s, c, number)
    if t.status == "closed" or (t.status == "resolved" and not can_reopen(t, now)):
        raise HTTPException(409, "Hlásenie je uzavreté. Založte prosím nové.")
    s.add(
        TicketMessage(
            ticket_id=t.id, kind="customer", contact_id=c.id, body=data.body.strip(), created_at=now
        )
    )
    if t.status in ("pending", "resolved"):
        reopened = t.status == "resolved"
        t.status, t.resolved_at = "open", None
        if reopened:
            audit(
                s,
                None,
                "ticket.reopened",
                "ticket",
                t.id,
                f"{t.number} znovu otvoril(a) {c.name} v portáli",
            )
    t.updated_at = now
    s.commit()
    return ticket_out(s, t, now, detail=True, viewer=c.id)


class RatingIn(BaseModel):
    score: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)


@router.post("/tickets/{number}/rating")
def rate(number: str, data: RatingIn, c: Customer, s: DB) -> dict[str, Any]:
    now = clock.now()
    t = own_ticket(s, c, number)
    if t.status not in ("resolved", "closed") or t.satisfaction is not None:
        raise HTTPException(409, "Hodnotiť sa dá raz, po vyriešení")
    t.satisfaction = data.score
    text = f"Hodnotenie zo zákazníckeho portálu: {data.score}/5."
    if data.comment.strip():
        text += f" {data.comment.strip()}"
    s.add(TicketMessage(ticket_id=t.id, kind="note", contact_id=c.id, body=text, created_at=now))
    s.commit()
    return ticket_out(s, t, now, detail=True, viewer=c.id)


# ---- equipment, orders, invoices, contracts ------------------------------------------------
@router.get("/equipment")
def equipment(c: Customer, s: DB) -> dict[str, Any]:
    now = clock.now()
    open_by_eq = dict(
        s.execute(
            select(Ticket.equipment_id, func.count())
            .where(
                *customer_tickets(c.company_id),
                Ticket.status.in_(["new", "open", "pending", "on_hold"]),
            )
            .group_by(Ticket.equipment_id)
        ).all()
    )
    rows = s.scalars(
        select(Equipment)
        .where(Equipment.company_id == c.company_id)
        .order_by(Equipment.kind, Equipment.id)
    )
    return {
        "items": [
            {
                "id": e.id,
                "kind": e.kind,
                "model": e.model,
                "serial": e.serial,
                "location": e.location,
                "installed": sk_date(e.installed_at),
                "warranty_until": sk_date(e.warranty_until),
                "in_warranty": e.warranty_until >= now,
                "last_service": sk_date(e.last_service_at),
                "next_service": sk_date(e.next_service_at),
                "service_soon": e.next_service_at <= now + timedelta(days=30),
                "open_tickets": open_by_eq.get(e.id, 0),
            }
            for e in rows
        ]
    }


@router.get("/orders")
def order_list(c: Customer, s: DB) -> dict[str, Any]:
    now = clock.now()
    rows = s.scalars(
        select(Order)
        .where(Order.company_id == c.company_id)
        .order_by(Order.created_at.desc())
        .limit(60)
    )
    return {
        "items": [
            {
                "number": o.number,
                "date": sk_date(o.created_at),
                "summary": o.summary,
                "total": o.total,
                "status": o.status,
                "status_text": ORDER_STATUS.get(o.status, o.status),
                "invoice": invoice_of(o, now),
            }
            for o in rows
        ]
    }


@router.get("/catalog")
def catalog(c: Customer) -> dict[str, Any]:
    return {"items": orders.catalog()}


class OrderItem(BaseModel):
    name: str
    qty: int = Field(ge=1, le=orders.MAX_QTY)


class OrderIn(BaseModel):
    items: list[OrderItem] = Field(min_length=1, max_length=20)
    note: str = Field(default="", max_length=500)


@router.post("/orders")
def new_order(data: OrderIn, c: Customer, s: DB) -> dict[str, Any]:
    try:
        o = orders.place_order(
            s, c.company_id, [i.model_dump() for i in data.items], clock.now(), f"portál, {c.name}"
        )
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    s.commit()
    return {"number": o.number, "total": o.total, "summary": o.summary}


@router.get("/contracts")
def contracts(c: Customer, s: DB) -> dict[str, Any]:
    rows = s.scalars(
        select(Contract).where(Contract.company_id == c.company_id).order_by(Contract.end.desc())
    )
    status = {"active": "Platná", "expiring": "Končí čoskoro", "ended": "Skončená"}
    return {
        "items": [
            {
                "number": k.number,
                "product": k.product,
                "monthly": k.monthly_value,
                "start": sk_date(k.start),
                "end": sk_date(k.end),
                "status": k.status,
                "status_text": status.get(k.status, k.status),
            }
            for k in rows
        ]
    }


# ---- help: public articles and the bot from P10 --------------------------------------------
def public_articles(s: Session) -> list[Article]:
    return list(
        s.scalars(
            select(Article)
            .where(Article.status == "published", Article.visibility == "public")
            .order_by(Article.title)
        )
    )


@router.get("/articles")
def articles(c: Customer, s: DB) -> dict[str, Any]:
    return {
        "items": [
            {"id": a.id, "title": a.title, "category": a.category, "body": a.body}
            for a in public_articles(s)
        ]
    }


class AskIn(BaseModel):
    question: str = Field(min_length=5, max_length=300)


@router.post("/ask")
def ask(data: AskIn, c: Customer, s: DB) -> dict[str, Any]:
    arts = public_articles(s)
    a = learning.by_rules(
        learning.Index([learning.Doc(x.id, x.title, x.body) for x in arts]), data.question
    )
    if not a.answered:
        return {
            "answered": False,
            "text": "V našich návodoch odpoveď nemáme. Napíšte nám hlásenie, odpovieme vám.",
            "source": None,
        }
    best = next(x for x in arts if x.id == a.sources[0]["id"])
    best.views += 1
    s.commit()
    # Guides are short, so the customer gets the whole procedure, not one sentence of it.
    return {
        "answered": True,
        "text": a.text,
        "source": {"id": best.id, "title": best.title, "body": best.body},
    }


# ---- demo data -----------------------------------------------------------------------------
DEVICES: list[tuple[str, str, str]] = [
    ("Kávovar", "Kávovar Barista Pro", "Bar"),
    ("Mlynček", "Mlynček na kávu Gran 64", "Bar"),
    ("Konvektomat", "Konvektomat Vapor 10", "Kuchyňa"),
    ("Umývačka", "Umývačka riadu Hydra 600", "Umyváreň"),
    ("Chladenie", "Chladiaca vitrína Arktis 1200", "Predajňa"),
    ("Chladenie", "Chladiaci box CB-200", "Sklad"),
    ("Pokladnica", "Dotykový POS terminál T15", "Pult"),
]
MATCH = {
    "Kávovar": "kávovar",
    "Konvektomat": "konvektomat",
    "Umývačka": "umývač",
    "Chladenie": "chlad",
    "Pokladnica": "pokladnic",
}


# Agent procedures stay internal; these three are fine for customers as they are.
PUBLIC_AS_IS = {
    "Rozdiely medzi zmluvami Business a Premium",
    "Pravidlá vernostného programu",
    "Vrátenie dielu",
}
# Written for customers: what to check before calling, and when to stop and call.
GUIDES: list[tuple[str, str, str, str]] = [
    (
        "TECH",
        "Kávovary",
        "Kávovar Barista Pro hlási chybu E12",
        "E12 znamená nízky tlak vody. 1. Skontrolujte, či je otvorený ventil prívodu vody pod "
        "pultom. 2. Ak máte filter na vodu, pozrite dátum výmeny na nálepke; filter starší ako "
        "6 mesiacov vymeňte. 3. Kávovar vypnite, počkajte minútu a zapnite. Ak chyba ostane, "
        "nahláste poruchu a do popisu napíšte, čo ste už skúsili.",
    ),
    (
        "TECH",
        "Kávovary",
        "Odvápnenie kávovaru Barista Pro",
        "Kávovar vás na odvápnenie upozorní na displeji. 1. Vyberte filter z nádržky. "
        "2. Do nádržky dajte odvápňovač podľa návodu na balení. 3. V menu zvoľte Údržba, "
        "Odvápnenie a postupujte podľa displeja, trvá to asi 30 minút. 4. Nádržku dôkladne "
        "vypláchnite a vráťte filter. Odvápňovač si môžete objednať v portáli.",
    ),
    (
        "TECH",
        "Chladenie",
        "Chladiaca vitrína alebo box nechladí",
        "1. Pozrite teplotu na displeji a overte ju teplomerom vo vnútri. 2. Skontrolujte, či "
        "dvere dobre tesnia a nie sú zamrznuté. 3. Vysajte prach z mriežky kondenzátora a "
        "nechajte okolo nej voľný priestor. 4. Nevkladajte teplé jedlo. Ak teplota stúpne nad "
        "8 °C, potraviny preložte inam a nahláste poruchu s naliehavosťou Prevádzka stojí.",
    ),
    (
        "TECH",
        "Umývačky",
        "Umývačka riadu Hydra 600 tečie pri dvierkach",
        "Najčastejšie je to opotrebované tesnenie dvierok. 1. Tesnenie utrite a pozrite, či nie "
        "je natrhnuté. 2. Skontrolujte, či košík nebráni dovretiu dvierok. Natrhnuté tesnenie "
        "si objednajte v portáli ako Tesnenie dvierok umývačky, výmena trvá pár minút, alebo "
        "nahláste poruchu a vymeníme ho pri výjazde.",
    ),
    (
        "TECH",
        "Konvektomaty",
        "Konvektomat Vapor 10 a ročná prehliadka",
        "Konvektomat potrebuje prehliadku raz za rok, termín vidíte v portáli v časti "
        "Zariadenia. Pred prehliadkou ho nechajte vychladnúť a vyprázdnite ho. Ak para "
        "uniká okolo dvierok alebo sa na displeji objaví chyba, nahláste poruchu a pripíšte "
        "kód chyby.",
    ),
    (
        "IT",
        "Pokladnice",
        "Pokladnica T15 po výpadku prúdu nenabehne",
        "Podržte tlačidlo napájania 15 sekúnd a pokladnicu znova zapnite. Ak svieti len modrá "
        "dióda, nechajte ju zapnutú a pripojenú na internet a volajte linku 3, technik ju "
        "opraví na diaľku.",
    ),
    (
        "IT",
        "eKasa",
        "eKasa bez internetu",
        "Pokladnica môže blokovať bez internetu až 48 hodín. Bloček vytlačený bez spojenia je "
        "platný, do systému sa odošle sám po obnovení spojenia. Ak internet nejde dlhšie ako "
        "deň, nahláste to ako Pokladnica a IT.",
    ),
    (
        "LOG",
        "Doprava",
        "Kde je moja zásielka",
        "Stav objednávky vidíte v portáli v časti Objednávky a faktúry. Na ceste znamená, že "
        "tovar prevzal dopravca. Ak zásielka mešká viac ako deň, nahláste to ako Doručenie a "
        "vrátenie a uveďte číslo objednávky.",
    ),
]


def seed_guides(s: Session, now: datetime) -> None:
    for a in s.scalars(select(Article)):
        a.visibility = "public" if a.title in PUBLIC_AS_IS else "internal"
    depts = {d.code: d for d in s.scalars(select(Department))}
    for i, (code, cat, title, body) in enumerate(GUIDES):
        author = s.scalars(
            select(Agent).where(Agent.department_id == depts[code].id).order_by(Agent.id)
        ).first()
        assert author is not None
        s.add(
            Article(
                title=title,
                category=cat,
                department_id=depts[code].id,
                body=body,
                status="published",
                visibility="public",
                author_id=author.id,
                views=40 + 17 * i,
                updated_at=now - timedelta(days=30 + 9 * i),
            )
        )


def seed_portal(s: Session, r: random.Random, now: datetime) -> None:
    """Equipment per company, portal access, paid invoices, guides, and portal tickets in history."""
    seed_guides(s, now)
    for co in s.scalars(select(Company).order_by(Company.id)):
        for kind, model, place in r.sample(DEVICES, r.randint(1, 4)):
            installed = now - timedelta(days=r.randint(60, 1400))
            serviced = now - timedelta(days=r.randint(20, 330))
            last = serviced if serviced > installed + timedelta(days=30) else None
            s.add(
                Equipment(
                    company_id=co.id,
                    kind=kind,
                    model=model,
                    serial=f"VS-{installed.year % 100:02d}{r.randint(10000, 99999)}",
                    location=place,
                    installed_at=installed,
                    warranty_until=installed + timedelta(days=730),
                    last_service_at=last,
                    next_service_at=(last or installed) + timedelta(days=365),
                )
            )
    s.flush()
    for ct in s.scalars(select(Contact)):
        ct.portal_access = ct.is_primary or r.random() < 0.3
    for o in s.scalars(select(Order).where(Order.status == "invoiced")):
        age = (now - o.created_at).days
        settled = age > PAYMENT_DAYS + 10 or (age > 5 and r.random() < 0.6)
        if settled and r.random() < 0.93:
            o.paid_at = o.created_at + timedelta(days=r.randint(3, min(age, 25)))
    devices: dict[int, list[Equipment]] = {}
    for e in s.scalars(select(Equipment)):
        devices.setdefault(e.company_id, []).append(e)
    for t in s.scalars(select(Ticket).where(Ticket.company_id.is_not(None))):
        text = t.subject.lower()
        for e in devices.get(t.company_id or 0, []):
            if MATCH.get(e.kind, "@") in text:
                t.equipment_id = e.id
                break
        if t.channel == "web" and r.random() < 0.5:
            t.channel = "portal"
    s.flush()
