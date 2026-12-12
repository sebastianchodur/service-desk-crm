"""Email inbox and composer, SMS gateway, call log, and simulated inbound traffic."""

from __future__ import annotations

import random
import re
import smtplib
from collections import Counter
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from crm import clock, hours, mail, sla, sms, triage
from crm.api.core import DB, Lookup, Me, audit, iso, template_values, visible_departments
from crm.api.tickets import TicketCreate, create_ticket, send_sms
from crm.models import (
    Call,
    Contact,
    Department,
    Email,
    RoutingRule,
    Sms,
    Task,
    Template,
    Ticket,
    TicketMessage,
)
from crm.seeddata import TICKET_SCENARIOS
from crm.templating import render

router = APIRouter(prefix="/api", tags=["communication"])


# ---- email -------------------------------------------------------------------------------
def email_row(e: Email, lk: Lookup) -> dict[str, Any]:
    return {
        "id": e.id,
        "thread_key": e.thread_key,
        "direction": e.direction,
        "folder": e.folder,
        "mailbox_department_id": e.mailbox_department_id,
        "from": e.from_addr,
        "to": e.to_addr,
        "cc": e.cc,
        "subject": e.subject,
        "preview": e.body[:140],
        "read": e.read,
        "starred": e.starred,
        "company": lk.company(e.company_id),
        "contact": lk.contact(e.contact_id),
        "agent": lk.agent(e.agent_id),
        "ticket_id": e.ticket_id,
        "attachments": e.attachments,
        "created_at": iso(e.created_at),
        "transport": e.transport,
        "transport_error": e.transport_error,
    }


@router.get("/emails")
def list_emails(
    s: DB,
    me: Me,
    folder: str = "inbox",
    mailbox: int | None = None,
    unread: bool = False,
    linked: str | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 30,
) -> dict[str, Any]:
    vis = visible_departments(me)
    query = select(Email)
    if folder == "starred":
        query = query.where(Email.starred.is_(True))
    elif folder != "all":
        query = query.where(Email.folder == folder)
    if mailbox:
        query = query.where(Email.mailbox_department_id == mailbox)
    elif vis is not None:
        query = query.where(Email.mailbox_department_id.in_(vis))
    if unread:
        query = query.where(Email.read.is_(False))
    if linked == "ticket":
        query = query.where(Email.ticket_id.is_not(None))
    elif linked == "none":
        query = query.where(Email.ticket_id.is_(None))
    if q:
        term = f"%{q}%"
        query = query.where(
            or_(
                Email.subject.ilike(term),
                Email.from_addr.ilike(term),
                Email.to_addr.ilike(term),
                Email.body.ilike(term),
            )
        )
    rows = list(s.scalars(query.order_by(Email.created_at.desc())))
    lk = Lookup(s)
    counts_q = select(Email.folder, Email.read, Email.mailbox_department_id)
    counts: Counter[str] = Counter()
    for f, r, mb in s.execute(counts_q):
        if (mailbox and mb != mailbox) or (not mailbox and vis is not None and mb not in vis):
            continue
        counts[f] += 1
        if f == "inbox" and not r:
            counts["unread"] += 1
    start = (page - 1) * page_size
    return {
        "items": [email_row(e, lk) for e in rows[start : start + page_size]],
        "total": len(rows),
        "counts": dict(counts),
    }


@router.get("/emails/{eid}")
def get_email(eid: int, s: DB, me: Me) -> dict[str, Any]:
    e = s.get(Email, eid)
    if e is None:
        raise HTTPException(404, "E-mail neexistuje")
    if not e.read:
        e.read = True
        s.commit()
    lk = Lookup(s)
    thread = s.scalars(
        select(Email).where(Email.thread_key == e.thread_key).order_by(Email.created_at)
    )
    return {
        **email_row(e, lk),
        "body": e.body,
        "thread": [{**email_row(x, lk), "body": x.body} for x in thread],
    }


class EmailPatch(BaseModel):
    read: bool | None = None
    starred: bool | None = None
    folder: str | None = None


@router.patch("/emails/{eid}")
def patch_email(eid: int, ch: EmailPatch, s: DB, me: Me) -> dict[str, Any]:
    e = s.get(Email, eid)
    if e is None:
        raise HTTPException(404, "E-mail neexistuje")
    for k, v in ch.model_dump(exclude_none=True).items():
        setattr(e, k, v)
    s.commit()
    return email_row(e, Lookup(s))


class EmailIn(BaseModel):
    mailbox_department_id: int
    to: str = Field(min_length=3)
    cc: str = ""
    subject: str = Field(min_length=1)
    body: str = Field(min_length=1)
    contact_id: int | None = None
    ticket_id: int | None = None
    reply_to_id: int | None = None
    template_id: int | None = None
    attachments: list[str] = []
    draft: bool = False


@router.post("/emails")
def send_email(data: EmailIn, s: DB, me: Me) -> dict[str, Any]:
    dept = s.get(Department, data.mailbox_department_id)
    if dept is None:
        raise HTTPException(422, "Neznáma schránka")
    contact = s.get(Contact, data.contact_id) if data.contact_id else None
    if contact is None:
        contact = s.scalars(select(Contact).where(Contact.email == data.to.strip())).first()
    ticket = s.get(Ticket, data.ticket_id) if data.ticket_id else None
    parent = s.get(Email, data.reply_to_id) if data.reply_to_id else None
    if parent and not ticket and parent.ticket_id:
        ticket = s.get(Ticket, parent.ticket_id)
    now = clock.now()
    e = Email(
        thread_key=parent.thread_key
        if parent
        else (f"th-{ticket.id}" if ticket else f"out-{int(now.timestamp())}"),
        direction="out",
        folder="draft" if data.draft else "sent",
        mailbox_department_id=dept.id,
        from_addr=f"{me.name} <{dept.mailbox}>",
        to_addr=data.to,
        cc=data.cc,
        subject=data.subject,
        body=data.body,
        read=True,
        company_id=contact.company_id if contact else None,
        contact_id=contact.id if contact else None,
        agent_id=me.id,
        ticket_id=ticket.id if ticket else None,
        attachments=data.attachments,
        created_at=now,
    )
    s.add(e)
    if data.template_id:
        tpl = s.get(Template, data.template_id)
        if tpl:
            tpl.uses += 1
    if ticket and not data.draft:
        s.add(
            TicketMessage(
                ticket_id=ticket.id,
                kind="reply",
                agent_id=me.id,
                body=data.body,
                attachments=data.attachments,
                created_at=now,
            )
        )
        ticket.updated_at = now
        if ticket.first_responded_at is None:
            ticket.first_responded_at = now
        if ticket.status == "new":
            ticket.status = "open"
    s.flush()
    if not data.draft:
        audit(s, me, "email.sent", "email", e.id, f"E-mail „{data.subject}“ odoslaný na {data.to}")
    s.commit()
    return email_row(e, Lookup(s))


class ToTicketIn(BaseModel):
    department_id: int | None = None
    priority: str | None = None
    category: str | None = None


def route(s: Session, text: str) -> RoutingRule | None:
    low = text.lower()
    for r in s.scalars(
        select(RoutingRule).where(RoutingRule.active.is_(True)).order_by(RoutingRule.position)
    ):
        if r.keyword.lower() in low:
            return r
    return None


def triage_rules(s: Session) -> list[triage.Rule]:
    codes = {d.id: d.code for d in s.scalars(select(Department))}
    return [
        (r.keyword, codes[r.department_id], r.category, r.priority)
        for r in s.scalars(
            select(RoutingRule).where(RoutingRule.active.is_(True)).order_by(RoutingRule.position)
        )
    ]


def dept_by_code(s: Session, code: str) -> Department:
    d = s.scalars(select(Department).where(Department.code == code)).first()
    assert d is not None
    return d


@router.post("/emails/{eid}/triage")
def triage_email(eid: int, s: DB, me: Me) -> dict[str, Any]:
    """Suggest department, category and priority. Claude when switched on, else rules."""
    e = s.get(Email, eid)
    if e is None:
        raise HTTPException(404, "E-mail neexistuje")
    r = triage.triage(e.subject, e.body, triage_rules(s))
    d = dept_by_code(s, r.department)
    return {**r.as_dict(), "department_id": d.id, "department_name": d.name}


@router.post("/emails/{eid}/to-ticket")
def email_to_ticket(eid: int, body: ToTicketIn, s: DB, me: Me) -> dict[str, Any]:
    e = s.get(Email, eid)
    if e is None:
        raise HTTPException(404, "E-mail neexistuje")
    if e.ticket_id:
        return {"ticket_id": e.ticket_id}
    rule = route(s, f"{e.subject} {e.body}")
    t = create_ticket(
        s,
        me,
        TicketCreate(
            subject=e.subject[:200],
            body=e.body,
            company_id=e.company_id,
            contact_id=e.contact_id,
            department_id=body.department_id
            or (rule.department_id if rule else e.mailbox_department_id),
            priority=body.priority or (rule.priority if rule else "normal"),
            category=body.category or (rule.category if rule else "Všeobecné"),
            channel="email",
            attachments=e.attachments,
        ),
    )
    e.ticket_id = t.id
    e.read = True
    s.commit()
    return {"ticket_id": t.id}


TICKET_TAG = re.compile(r"\[(TK-\d+)\]")


def receive_email(
    s: Session,
    *,
    from_name: str,
    from_addr: str,
    dept: Department | None,
    subject: str,
    body: str,
    transport: str = "demo",
    external_id: str | None = None,
) -> dict[str, Any]:
    """One inbound e-mail, from the simulator or from the mail server.

    A [TK-…] tag in the subject joins the e-mail to that ticket and reopens it when it
    was waiting or resolved. Otherwise routing rules may create a new ticket; without a
    matching rule the e-mail waits in the department inbox.
    """
    now = clock.now()
    contact = s.scalars(select(Contact).where(Contact.email == from_addr.lower())).first()
    tag = TICKET_TAG.search(subject)
    existing = (
        s.scalars(select(Ticket).where(Ticket.number == tag.group(1))).first() if tag else None
    )
    rule = None if existing else route(s, f"{subject} {body}")
    # (department id, priority, category, how) when a new ticket should be created
    plan: tuple[int, str, str, str] | None = None
    ai_reason = None
    if existing is None and triage.ai_enabled():
        r = triage.triage(subject, body, triage_rules(s))
        if r.engine == "claude":
            plan = (dept_by_code(s, r.department).id, r.priority, r.category, "AI triáž")
            ai_reason = r.reason
    if plan is None and rule:
        plan = (rule.department_id, rule.priority, rule.category, f"pravidlo „{rule.keyword}“")
    if existing:
        dept = s.get(Department, existing.department_id)
    elif plan:
        dept = s.get(Department, plan[0])
    if dept is None:
        dept = s.scalars(select(Department).where(Department.code == "CUST")).first()
    assert dept is not None
    display = contact.name if contact else (from_name or from_addr)
    e = Email(
        thread_key=f"in-{int(now.timestamp())}",
        direction="in",
        folder="inbox",
        mailbox_department_id=dept.id,
        from_addr=f"{display} <{from_addr}>",
        to_addr=dept.mailbox,
        subject=subject[:200],
        body=body,
        read=False,
        company_id=contact.company_id if contact else None,
        contact_id=contact.id if contact else None,
        created_at=now,
        transport=transport,
        external_id=external_id,
    )
    s.add(e)
    s.flush()
    e.thread_key = f"in-{e.id}"  # unique: several e-mails can arrive in the same second
    ticket_id = None
    how = "bez pravidla"
    if existing:
        t = existing
        s.add(
            TicketMessage(
                ticket_id=t.id,
                kind="customer",
                contact_id=contact.id if contact else None,
                body=body,
                created_at=now,
            )
        )
        if t.status in sla.PAUSED_STATUSES | sla.DONE_STATUSES | {"on_hold"}:
            t.sla_paused_at, t.resolution_due = sla.on_status_change(
                t.status,
                "open",
                paused_at=t.sla_paused_at,
                resolution_due=t.resolution_due,
                now=now,
                cal=hours.calendar(t.sla_calendar),
            )
            s.add(
                TicketMessage(
                    ticket_id=t.id,
                    kind="system",
                    body="Zákazník odpovedal e-mailom, tiket je znova otvorený.",
                    created_at=now,
                )
            )
            t.status, t.resolved_at = "open", None
        t.updated_at = now
        e.ticket_id = ticket_id = t.id
        e.thread_key = f"th-{t.id}"
        how = f"odpoveď k {t.number}"
    elif plan:
        dept_id, prio, cat, how = plan
        t = create_ticket(
            s,
            None,
            TicketCreate(
                subject=subject[:200],
                body=body,
                contact_id=contact.id if contact else None,
                department_id=dept_id,
                priority=prio,
                category=cat,
                channel="email",
            ),
        )
        if ai_reason:
            s.add(
                TicketMessage(
                    ticket_id=t.id,
                    kind="note",
                    body=f"Zatriedil Claude ({triage.MODEL}): {ai_reason}",
                    created_at=now,
                )
            )
        e.ticket_id = ticket_id = t.id
        e.thread_key = f"th-{t.id}"
    audit(s, None, "email.received", "email", e.id, f"Prijatý e-mail od {display}, {how}")
    return {
        "email_id": e.id,
        "ticket_id": ticket_id,
        "department": dept.name,
        "rule": rule.keyword if rule else None,
        "engine": "claude" if ai_reason else "rules",
        "joined": existing is not None,
    }


@router.post("/simulate/inbound-email")
def simulate_inbound_email(s: DB, me: Me) -> dict[str, Any]:
    """A customer writes in. With a mail server the e-mail really goes through SMTP and
    the background loop picks it up; without one it is stored directly."""
    r = random.Random()
    contact = r.choice(list(s.scalars(select(Contact))))
    code = r.choice(list(TICKET_SCENARIOS))
    _cat, subject, body, _w, _tags = r.choice(TICKET_SCENARIOS[code])
    if mail.enabled():
        rule = route(s, f"{subject} {body}")
        target = s.get(Department, rule.department_id) if rule else None
        target = target or s.scalars(select(Department).where(Department.code == "CUST")).first()
        assert target is not None
        try:
            mail.smtp_send(
                mail.customer_message(contact.name, contact.email, target.mailbox, subject, body)
            )
        except (OSError, smtplib.SMTPException) as err:
            raise HTTPException(502, f"SMTP server neodpovedá: {err}") from err
        return {
            "email_id": None,
            "ticket_id": None,
            "via": "smtp",
            "to": target.mailbox,
            "subject": subject,
        }
    result = receive_email(
        s,
        from_name=contact.name,
        from_addr=contact.email,
        dept=None,
        subject=subject,
        body=body,
    )
    s.commit()
    return {**result, "via": "demo"}


# ---- templates ---------------------------------------------------------------------------
@router.get("/templates")
def list_templates(s: DB, me: Me, channel: str | None = None) -> list[dict[str, Any]]:
    q = select(Template).order_by(Template.channel, Template.name)
    if channel:
        q = q.where(Template.channel == channel)
    return [
        {
            "id": t.id,
            "channel": t.channel,
            "name": t.name,
            "subject": t.subject,
            "body": t.body,
            "department_id": t.department_id,
            "uses": t.uses,
        }
        for t in s.scalars(q)
    ]


class RenderIn(BaseModel):
    ticket_id: int | None = None
    contact_id: int | None = None
    company_id: int | None = None


@router.post("/templates/{tid}/render")
def render_template(tid: int, body: RenderIn, s: DB, me: Me) -> dict[str, str]:
    tpl = s.get(Template, tid)
    if tpl is None:
        raise HTTPException(404, "Šablóna neexistuje")
    ticket = s.get(Ticket, body.ticket_id) if body.ticket_id else None
    vals = template_values(
        Lookup(s), me=me, contact_id=body.contact_id, ticket=ticket, company_id=body.company_id
    )
    return {"subject": render(tpl.subject, vals), "body": render(tpl.body, vals)}


class TemplateIn(BaseModel):
    channel: str
    name: str = Field(min_length=2)
    subject: str = ""
    body: str = Field(min_length=2)
    department_id: int | None = None


@router.post("/templates")
def create_template(data: TemplateIn, s: DB, me: Me) -> dict[str, Any]:
    t = Template(**data.model_dump())
    s.add(t)
    s.flush()
    audit(s, me, "template.created", "template", t.id, f"Šablóna „{t.name}“ vytvorená")
    s.commit()
    return {"id": t.id}


@router.put("/templates/{tid}")
def update_template(tid: int, data: TemplateIn, s: DB, me: Me) -> dict[str, Any]:
    t = s.get(Template, tid)
    if t is None:
        raise HTTPException(404, "Šablóna neexistuje")
    for k, v in data.model_dump().items():
        setattr(t, k, v)
    audit(s, me, "template.updated", "template", t.id, f"Šablóna „{t.name}“ upravená")
    s.commit()
    return {"id": t.id}


@router.delete("/templates/{tid}")
def delete_template(tid: int, s: DB, me: Me) -> dict[str, bool]:
    t = s.get(Template, tid)
    if t is None:
        raise HTTPException(404, "Šablóna neexistuje")
    audit(s, me, "template.deleted", "template", t.id, f"Šablóna „{t.name}“ zmazaná")
    s.delete(t)
    s.commit()
    return {"ok": True}


# ---- SMS gateway -------------------------------------------------------------------------
def advance_sms(s: Session, now: datetime) -> None:
    """Move queued/sent messages forward in time; this is the whole 'gateway'."""
    changed = False
    for m in s.scalars(select(Sms).where(Sms.status.in_(["queued", "sent"]))):
        status, sent_at, delivered_at, err = sms.progress(m.status, m.phone, m.created_at, now)
        if status != m.status:
            m.status, m.sent_at, m.delivered_at, m.error = status, sent_at, delivered_at, err
            changed = True
    if changed:
        s.commit()


def sms_row(m: Sms, lk: Lookup) -> dict[str, Any]:
    return {
        "id": m.id,
        "direction": m.direction,
        "phone": m.phone,
        "sender_id": m.sender_id,
        "body": m.body,
        "encoding": m.encoding,
        "segments": m.segments,
        "cost_eur": m.cost_eur,
        "status": m.status,
        "error": m.error,
        "provider_ref": m.provider_ref,
        "company": lk.company(m.company_id),
        "contact": lk.contact(m.contact_id),
        "agent": lk.agent(m.agent_id),
        "ticket_id": m.ticket_id,
        "campaign": m.campaign,
        "created_at": iso(m.created_at),
        "sent_at": iso(m.sent_at),
        "delivered_at": iso(m.delivered_at),
    }


@router.get("/sms")
def list_sms(
    s: DB,
    me: Me,
    status: list[str] = Query(default=[]),
    direction: str | None = None,
    campaign: str | None = None,
    q: str | None = None,
    contact_id: int | None = None,
    page: int = 1,
    page_size: int = 40,
) -> dict[str, Any]:
    now = clock.now()
    advance_sms(s, now)
    query = select(Sms).order_by(Sms.created_at.desc(), Sms.id.desc())
    if status:
        query = query.where(Sms.status.in_(status))
    if direction:
        query = query.where(Sms.direction == direction)
    if campaign:
        query = query.where(Sms.campaign == campaign)
    if contact_id:
        query = query.where(Sms.contact_id == contact_id)
    if q:
        query = query.where(
            or_(Sms.phone.ilike(f"%{q.replace(' ', '')}%"), Sms.body.ilike(f"%{q}%"))
        )
    rows = list(s.scalars(query))
    lk = Lookup(s)
    start = (page - 1) * page_size
    return {"items": [sms_row(m, lk) for m in rows[start : start + page_size]], "total": len(rows)}


@router.get("/sms/stats")
def sms_stats(s: DB, me: Me, days: int = 30) -> dict[str, Any]:
    now = clock.now()
    advance_sms(s, now)
    since = now - timedelta(days=days)
    rows = list(s.scalars(select(Sms).where(Sms.created_at >= since)))
    out = [m for m in rows if m.direction == "out"]
    by_status = Counter(m.status for m in out)
    finished = by_status["delivered"] + by_status["failed"]
    return {
        "sent": len(out),
        "received": len(rows) - len(out),
        "by_status": dict(by_status),
        "delivery_rate": round(100 * by_status["delivered"] / finished, 1) if finished else None,
        "segments": sum(m.segments for m in out),
        "cost_eur": round(sum(m.cost_eur for m in out), 2),
        "today": sum(1 for m in out if m.created_at.date() == now.date()),
        "campaigns": sorted({m.campaign for m in rows if m.campaign}),
    }


class SmsIn(BaseModel):
    body: str = Field(min_length=1, max_length=918)
    phones: list[str] = []
    contact_ids: list[int] = []
    ticket_id: int | None = None
    template_id: int | None = None
    campaign: str | None = None


@router.post("/sms")
def post_sms(data: SmsIn, s: DB, me: Me) -> dict[str, Any]:
    if not data.phones and not data.contact_ids:
        raise HTTPException(422, "Zadajte aspoň jedného príjemcu")
    lk = Lookup(s)
    ticket = s.get(Ticket, data.ticket_id) if data.ticket_id else None
    created = []
    for cid in data.contact_ids:
        c = s.get(Contact, cid)
        if c is None:
            continue
        body = render(data.body, template_values(lk, me=me, contact_id=c.id, ticket=ticket))
        created.append(
            send_sms(
                s, me, c.phone, body, contact=c, ticket_id=data.ticket_id, campaign=data.campaign
            )
        )
    for p in data.phones:
        norm = sms.normalize_phone(p)
        c = next((x for x in lk.contacts.values() if sms.normalize_phone(x.phone) == norm), None)
        body = render(
            data.body, template_values(lk, me=me, contact_id=c.id if c else None, ticket=ticket)
        )
        created.append(
            send_sms(s, me, p, body, contact=c, ticket_id=data.ticket_id, campaign=data.campaign)
        )
    if data.template_id:
        tpl = s.get(Template, data.template_id)
        if tpl:
            tpl.uses += 1
    if ticket:
        s.add(
            TicketMessage(
                ticket_id=ticket.id,
                kind="system",
                agent_id=me.id,
                created_at=clock.now(),
                body=f"Odoslaná SMS ({len(created)}x) s textom „{created[0].body[:120]}“"
                if created
                else "SMS",
            )
        )
    s.commit()
    return {
        "items": [sms_row(m, lk) for m in created],
        "cost_eur": round(sum(m.cost_eur for m in created), 3),
    }


@router.get("/sms/preview")
def sms_preview(text: str) -> dict[str, Any]:
    return {
        "encoding": sms.encoding(text),
        "segments": sms.segments(text),
        "price_eur": sms.price(text),
        "chars": len(text),
    }


@router.post("/simulate/inbound-sms")
def simulate_inbound_sms(s: DB, me: Me) -> dict[str, Any]:
    r = random.Random()
    recent = list(
        s.scalars(
            select(Sms)
            .where(Sms.direction == "out", Sms.status == "delivered")
            .order_by(Sms.created_at.desc())
            .limit(20)
        )
    )
    if not recent:
        raise HTTPException(409, "Žiadna doručená SMS, na ktorú by sa dalo odpovedať")
    src = r.choice(recent)
    text = r.choice(
        ["Ďakujem, funguje to.", "Môže technik prísť až o 11:00?", "5", "Prosím zavolajte mi."]
    )
    m = Sms(
        direction="in",
        phone=src.phone,
        sender_id=src.phone,
        body=text,
        encoding=sms.encoding(text),
        segments=sms.segments(text),
        cost_eur=0.0,
        status="received",
        provider_ref=f"GWIN{src.id}",
        company_id=src.company_id,
        contact_id=src.contact_id,
        ticket_id=src.ticket_id,
        created_at=clock.now(),
    )
    s.add(m)
    if src.ticket_id:
        s.add(
            TicketMessage(
                ticket_id=src.ticket_id,
                kind="customer",
                contact_id=src.contact_id,
                body=f"(SMS) {text}",
                created_at=clock.now(),
            )
        )
    s.flush()
    audit(s, None, "sms.received", "sms", m.id, f"Prijatá SMS z {src.phone}")
    s.commit()
    return sms_row(m, Lookup(s))


# ---- calls -------------------------------------------------------------------------------
def call_row(c: Call, lk: Lookup) -> dict[str, Any]:
    return {
        "id": c.id,
        "direction": c.direction,
        "phone": c.phone,
        "company": lk.company(c.company_id),
        "contact": lk.contact(c.contact_id),
        "agent": lk.agent(c.agent_id),
        "department_id": c.department_id,
        "ticket_id": c.ticket_id,
        "started_at": iso(c.started_at),
        "wait_s": c.wait_s,
        "duration_s": c.duration_s,
        "outcome": c.outcome,
        "notes": c.notes,
        "recording": c.recording,
    }


@router.get("/calls")
def list_calls(
    s: DB,
    me: Me,
    direction: str | None = None,
    outcome: list[str] = Query(default=[]),
    department_id: int | None = None,
    agent_id: str | None = None,
    q: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    page: int = 1,
    page_size: int = 30,
) -> dict[str, Any]:
    vis = visible_departments(me)
    query = select(Call).order_by(Call.started_at.desc())
    if department_id:
        query = query.where(Call.department_id == department_id)
    elif vis is not None:
        query = query.where(Call.department_id.in_(vis))
    if direction:
        query = query.where(Call.direction == direction)
    if outcome:
        query = query.where(Call.outcome.in_(outcome))
    if agent_id == "me":
        query = query.where(Call.agent_id == me.id)
    elif agent_id:
        query = query.where(Call.agent_id == int(agent_id))
    if date_from:
        query = query.where(Call.started_at >= datetime.fromisoformat(date_from))
    if date_to:
        query = query.where(Call.started_at < datetime.fromisoformat(date_to) + timedelta(days=1))
    if q:
        query = query.where(or_(Call.phone.ilike(f"%{q}%"), Call.notes.ilike(f"%{q}%")))
    rows = list(s.scalars(query))
    lk = Lookup(s)
    answered = [c for c in rows if c.outcome == "answered"]
    inbound = [c for c in rows if c.direction == "in"]
    stats = {
        "total": len(rows),
        "answered": len(answered),
        "missed": sum(1 for c in rows if c.outcome == "missed"),
        "avg_duration_s": round(sum(c.duration_s for c in answered) / len(answered))
        if answered
        else 0,
        "avg_wait_s": round(sum(c.wait_s for c in inbound) / len(inbound)) if inbound else 0,
        "by_outcome": dict(Counter(c.outcome for c in rows)),
    }
    start = (page - 1) * page_size
    return {
        "items": [call_row(c, lk) for c in rows[start : start + page_size]],
        "total": len(rows),
        "stats": stats,
    }


class CallIn(BaseModel):
    phone: str
    direction: str = "out"
    contact_id: int | None = None
    ticket_id: int | None = None
    duration_s: int = Field(ge=0)
    outcome: str
    notes: str = ""
    follow_up_title: str | None = None
    follow_up_due: str | None = None
    create_ticket: bool = False
    ticket_subject: str | None = None


@router.post("/calls")
def log_call(data: CallIn, s: DB, me: Me) -> dict[str, Any]:
    contact = s.get(Contact, data.contact_id) if data.contact_id else None
    if contact is None:
        norm = sms.normalize_phone(data.phone)
        contact = next(
            (c for c in s.scalars(select(Contact)) if sms.normalize_phone(c.phone) == norm), None
        )
    now = clock.now()
    ticket_id = data.ticket_id
    if data.create_ticket and not ticket_id:
        t = create_ticket(
            s,
            me,
            TicketCreate(
                subject=data.ticket_subject or "Telefonické hlásenie",
                body=data.notes or "Záznam z hovoru.",
                contact_id=contact.id if contact else None,
                department_id=me.department_id,
                channel="phone",
                assignee_id=me.id,
            ),
        )
        ticket_id = t.id
    c = Call(
        direction=data.direction,
        phone=data.phone,
        company_id=contact.company_id if contact else None,
        contact_id=contact.id if contact else None,
        agent_id=me.id,
        department_id=me.department_id,
        ticket_id=ticket_id,
        started_at=now - timedelta(seconds=data.duration_s),
        wait_s=0,
        duration_s=data.duration_s,
        outcome=data.outcome,
        notes=data.notes,
        recording=f"rec_live_{int(now.timestamp())}.mp3" if data.outcome == "answered" else None,
    )
    s.add(c)
    s.flush()
    if ticket_id:
        s.add(
            TicketMessage(
                ticket_id=ticket_id,
                kind="note",
                agent_id=me.id,
                created_at=now,
                body=f"Hovor ({data.duration_s // 60} min {data.duration_s % 60} s). {data.notes}".strip(),
            )
        )
    task_id = None
    if data.follow_up_title:
        due = (
            datetime.fromisoformat(data.follow_up_due)
            if data.follow_up_due
            else now + timedelta(days=1)
        )
        task = Task(
            title=data.follow_up_title,
            kind="call",
            due_at=due,
            assignee_id=me.id,
            company_id=c.company_id,
            contact_id=c.contact_id,
            ticket_id=ticket_id,
            created_at=now,
        )
        s.add(task)
        s.flush()
        task_id = task.id
    audit(
        s,
        me,
        "call.logged",
        "call",
        c.id,
        f"Hovor s {contact.name if contact else data.phone}, {data.outcome}",
    )
    s.commit()
    return {**call_row(c, Lookup(s)), "task_id": task_id}
