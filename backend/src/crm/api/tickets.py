"""Tickets: list with filters and facets, detail, create, update, reply, merge, escalate, bulk."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from crm import assist, clock, hours, sla, sms, webhooks
from crm.api.core import (
    DB,
    OPEN_STATUSES,
    Lookup,
    Me,
    audit,
    iso,
    sla_rule,
    ticket_row,
    ticket_sla,
    visible_departments,
)
from crm.models import (
    Agent,
    Call,
    Company,
    Contact,
    Department,
    Email,
    Sms,
    Ticket,
    TicketMessage,
)

router = APIRouter(prefix="/api/tickets", tags=["tickets"])

STATUSES = ["new", "open", "pending", "on_hold", "resolved", "closed"]
PRIORITIES = ["low", "normal", "high", "urgent"]
STATUS_SK = {
    "new": "nový",
    "open": "otvorený",
    "pending": "čaká na zákazníka",
    "on_hold": "pozastavený",
    "resolved": "vyriešený",
    "closed": "uzavretý",
}
PRIO_SK = {"low": "nízka", "normal": "normálna", "high": "vysoká", "urgent": "urgentná"}
PRIO_ORDER = {p: i for i, p in enumerate(PRIORITIES)}


def _filtered(s: Session, me: Agent, f: dict[str, Any], *, skip: str | None = None) -> list[Ticket]:
    q = select(Ticket)
    vis = visible_departments(me)
    scope = f.get("scope") or "department"
    if scope == "all" and vis is not None:
        scope = "department"
    if scope == "mine":
        q = q.where(Ticket.assignee_id == me.id)
    elif scope == "team" and me.team_id:
        q = q.where(Ticket.team_id == me.team_id)
    elif scope == "department" and vis is not None:
        q = q.where(Ticket.department_id.in_(vis))
    if skip != "status" and f.get("status"):
        q = q.where(Ticket.status.in_(f["status"]))
    if f.get("priority"):
        q = q.where(Ticket.priority.in_(f["priority"]))
    if f.get("department_id"):
        q = q.where(Ticket.department_id.in_(f["department_id"]))
    if f.get("team_id"):
        q = q.where(Ticket.team_id == f["team_id"])
    a = f.get("assignee")
    if a == "me":
        q = q.where(Ticket.assignee_id == me.id)
    elif a == "none":
        q = q.where(Ticket.assignee_id.is_(None))
    elif a:
        q = q.where(Ticket.assignee_id == int(a))
    if f.get("category"):
        q = q.where(Ticket.category == f["category"])
    if f.get("channel"):
        q = q.where(Ticket.channel.in_(f["channel"]))
    if f.get("company_id"):
        q = q.where(Ticket.company_id == f["company_id"])
    if f.get("tier"):
        q = q.join(Company, Company.id == Ticket.company_id).where(Company.tier == f["tier"])
    if f.get("created_from"):
        q = q.where(Ticket.created_at >= datetime.fromisoformat(f["created_from"]))
    if f.get("created_to"):
        q = q.where(Ticket.created_at < datetime.fromisoformat(f["created_to"]) + timedelta(days=1))
    if f.get("q"):
        term = f"%{f['q'].strip()}%"
        q = q.where(
            or_(
                Ticket.subject.ilike(term),
                Ticket.number.ilike(term),
                Ticket.company_id.in_(select(Company.id).where(Company.name.ilike(term))),
            )
        )
    rows = list(s.scalars(q))
    if f.get("tag"):
        rows = [t for t in rows if f["tag"] in t.tags]
    if f.get("hide_merged", True):
        rows = [t for t in rows if t.merged_into_id is None]
    return rows


@router.get("")
def list_tickets(
    s: DB,
    me: Me,
    status: list[str] = Query(default=[]),
    priority: list[str] = Query(default=[]),
    department_id: list[int] = Query(default=[]),
    channel: list[str] = Query(default=[]),
    team_id: int | None = None,
    assignee: str | None = None,
    category: str | None = None,
    company_id: int | None = None,
    tier: str | None = None,
    tag: str | None = None,
    sla_state: str | None = Query(default=None, alias="sla"),
    created_from: str | None = None,
    created_to: str | None = None,
    q: str | None = None,
    scope: str = "department",
    sort: str = "-updated",
    page: int = 1,
    page_size: int = 25,
) -> dict[str, Any]:
    f = {
        k: v
        for k, v in locals().items()
        if k not in {"s", "me", "sort", "page", "page_size", "sla_state"}
    }
    now = clock.now()
    lk = Lookup(s)
    base = _filtered(s, me, f, skip="status")
    rows = [t for t in base if not status or t.status in status]
    slas = {t.id: ticket_sla(t, now)["overall"] for t in rows}
    if sla_state:
        rows = [t for t in rows if slas[t.id] == sla_state]

    keys = {
        "updated": lambda t: t.updated_at,
        "created": lambda t: t.created_at,
        "priority": lambda t: PRIO_ORDER[t.priority],
        "due": lambda t: t.resolution_due,
        "number": lambda t: t.number,
    }
    key = sort.lstrip("-")
    rows.sort(key=keys.get(key, keys["updated"]), reverse=sort.startswith("-"))
    total = len(rows)
    start = (max(page, 1) - 1) * page_size
    page_rows = rows[start : start + page_size]
    status_counts = Counter(t.status for t in base)
    sla_counts = Counter(ticket_sla(t, now)["overall"] for t in base if t.status in OPEN_STATUSES)
    return {
        "items": [ticket_row(t, lk, now) for t in page_rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "facets": {"status": dict(status_counts), "sla": dict(sla_counts)},
    }


class TicketCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=3)
    company_id: int | None = None
    contact_id: int | None = None
    department_id: int
    team_id: int | None = None
    assignee_id: int | None = None
    priority: str = "normal"
    category: str = "Všeobecné"
    channel: str = "web"
    tags: list[str] = []
    attachments: list[str] = []
    auto_assign: bool = True
    notify_email: bool = False
    notify_sms: bool = False


def auto_assignee(s: Session, department_id: int, team_id: int | None) -> Agent | None:
    """Least loaded active agent in the team (or department). Ties go to the lowest id."""
    q = select(Agent).where(
        Agent.department_id == department_id,
        Agent.active.is_(True),
        Agent.role.in_(["agent", "supervisor"]),
    )
    if team_id:
        q = q.where(Agent.team_id == team_id)
    agents = list(s.scalars(q))
    if not agents:
        return None
    load = dict(
        s.execute(
            select(Ticket.assignee_id, func.count())
            .where(Ticket.status.in_(OPEN_STATUSES))
            .group_by(Ticket.assignee_id)
        ).all()
    )
    online = [a for a in agents if a.status == "online"] or agents
    return min(online, key=lambda a: (load.get(a.id, 0), a.id))


def next_number(s: Session) -> str:
    last = s.scalar(select(func.max(Ticket.id))) or 0
    return f"TK-{24100 + last}"


def create_ticket(
    s: Session, me: Agent | None, data: TicketCreate, created_at: datetime | None = None
) -> Ticket:
    now = created_at or clock.now()
    contact = s.get(Contact, data.contact_id) if data.contact_id else None
    company_id = data.company_id or (contact.company_id if contact else None)
    company = s.get(Company, company_id) if company_id else None
    if data.priority not in PRIORITIES:
        raise HTTPException(422, "Neznáma priorita")
    if s.get(Department, data.department_id) is None:
        raise HTTPException(422, "Neznáme oddelenie")
    target, cal_name = sla_rule(s, company.tier if company else "standard", data.priority)
    first_due, res_due = sla.deadlines(now, target, hours.calendar(cal_name))
    assignee = s.get(Agent, data.assignee_id) if data.assignee_id else None
    if assignee is None and data.auto_assign:
        assignee = auto_assignee(s, data.department_id, data.team_id)
    tags = list(data.tags)
    if company and company.tier == "premium" and "premium" not in tags:
        tags.append("premium")
    t = Ticket(
        number=next_number(s),
        subject=data.subject,
        company_id=company_id,
        contact_id=contact.id if contact else None,
        department_id=data.department_id,
        team_id=data.team_id or (assignee.team_id if assignee else None),
        assignee_id=assignee.id if assignee else None,
        status="new",
        priority=data.priority,
        category=data.category,
        channel=data.channel,
        tags=tags,
        created_at=now,
        updated_at=now,
        first_response_due=first_due,
        resolution_due=res_due,
        sla_calendar=cal_name,
    )
    s.add(t)
    s.flush()
    s.add(
        TicketMessage(
            ticket_id=t.id,
            kind="customer" if contact else "note",
            contact_id=contact.id if contact else None,
            agent_id=None if contact else (me.id if me else None),
            body=data.body,
            attachments=data.attachments,
            created_at=now,
        )
    )
    who = me.name if me else "systém"
    audit(s, me, "ticket.created", "ticket", t.id, f"{t.number} vytvoril(a) {who}")
    webhooks.emit_ticket(s, "ticket.created", t)
    if assignee:
        audit(
            s,
            me,
            "ticket.assigned",
            "ticket",
            t.id,
            f"{t.number} pridelený agentovi {assignee.name}",
        )
    dept = s.get(Department, data.department_id)
    assert dept is not None
    if contact and data.notify_email:
        s.add(
            Email(
                thread_key=f"th-{t.id}",
                direction="out",
                folder="sent",
                mailbox_department_id=dept.id,
                from_addr=f"{who} <{dept.mailbox}>",
                to_addr=contact.email,
                subject=f"Prijali sme vaše hlásenie [{t.number}]",
                body=f"Dobrý deň,\n\nvaše hlásenie „{t.subject}“ sme prijali pod číslom {t.number}.\n\n{dept.name}",
                read=True,
                company_id=company_id,
                contact_id=contact.id,
                agent_id=me.id if me else None,
                ticket_id=t.id,
                created_at=now,
            )
        )
    if contact and data.notify_sms:
        send_sms(
            s,
            me,
            contact.phone,
            f"Vektra Servis: Vase hlasenie sme prijali pod cislom {t.number}.",
            contact=contact,
            ticket_id=t.id,
        )
    return t


def send_sms(
    s: Session,
    me: Agent | None,
    raw_phone: str,
    body: str,
    *,
    contact: Contact | None = None,
    ticket_id: int | None = None,
    campaign: str | None = None,
) -> Sms:
    phone = sms.normalize_phone(raw_phone)
    err = sms.validate_phone(phone)
    if err is None and contact is not None and not contact.sms_opt_in:
        err = "Kontakt nemá súhlas so zasielaním SMS"
    now = clock.now()
    m = Sms(
        direction="out",
        phone=phone,
        sender_id="VEKTRA",
        body=body,
        encoding=sms.encoding(body),
        segments=sms.segments(body),
        cost_eur=0.0 if err else sms.price(body),
        status="failed" if err else "queued",
        error=err,
        provider_ref=f"GW{int(now.timestamp()) % 10**7}{(s.scalar(select(func.count()).select_from(Sms)) or 0)}",
        company_id=contact.company_id if contact else None,
        contact_id=contact.id if contact else None,
        agent_id=me.id if me else None,
        ticket_id=ticket_id,
        campaign=campaign,
        created_at=now,
    )
    s.add(m)
    s.flush()
    audit(
        s,
        me,
        "sms.sent" if not err else "sms.failed",
        "sms",
        m.id,
        f"SMS na {phone}" + (f" zlyhala, {err.lower()}" if err else " zaradená do fronty"),
    )
    return m


@router.post("")
def post_ticket(data: TicketCreate, s: DB, me: Me) -> dict[str, Any]:
    t = create_ticket(s, me, data)
    s.commit()
    return ticket_row(t, Lookup(s), clock.now())


def ticket_detail(s: Session, t: Ticket, me: Agent) -> dict[str, Any]:
    now = clock.now()
    lk = Lookup(s)
    row = ticket_row(t, lk, now)
    msgs = s.scalars(
        select(TicketMessage)
        .where(TicketMessage.ticket_id == t.id)
        .order_by(TicketMessage.created_at, TicketMessage.id)
    )
    row["messages"] = [
        {
            "id": m.id,
            "kind": m.kind,
            "body": m.body,
            "attachments": m.attachments,
            "created_at": iso(m.created_at),
            "author": (
                lk.agents[m.agent_id].name
                if m.agent_id
                else lk.contacts[m.contact_id].name
                if m.contact_id
                else None
            ),
        }
        for m in msgs
    ]
    row["first_response_due"] = iso(t.first_response_due)
    row["resolution_due"] = iso(t.resolution_due)
    row["first_responded_at"] = iso(t.first_responded_at)
    row["merged_children"] = [
        {"id": c.id, "number": c.number, "subject": c.subject}
        for c in s.scalars(select(Ticket).where(Ticket.merged_into_id == t.id))
    ]
    if t.merged_into_id:
        parent = s.get(Ticket, t.merged_into_id)
        row["merged_into"] = {"id": parent.id, "number": parent.number} if parent else None
    row["emails"] = [
        {
            "id": e.id,
            "direction": e.direction,
            "subject": e.subject,
            "created_at": iso(e.created_at),
        }
        for e in s.scalars(select(Email).where(Email.ticket_id == t.id).order_by(Email.created_at))
    ]
    row["sms"] = [
        {
            "id": m.id,
            "direction": m.direction,
            "body": m.body,
            "status": m.status,
            "created_at": iso(m.created_at),
        }
        for m in s.scalars(select(Sms).where(Sms.ticket_id == t.id).order_by(Sms.created_at))
    ]
    row["calls"] = [
        {
            "id": c.id,
            "direction": c.direction,
            "outcome": c.outcome,
            "duration_s": c.duration_s,
            "started_at": iso(c.started_at),
            "notes": c.notes,
        }
        for c in s.scalars(select(Call).where(Call.ticket_id == t.id).order_by(Call.started_at))
    ]
    from crm.models import AuditLog

    row["history"] = [
        {
            "at": iso(a.at),
            "actor": lk.agents[a.actor_id].name if a.actor_id else "systém",
            "action": a.action,
            "summary": a.summary,
        }
        for a in s.scalars(
            select(AuditLog)
            .where(AuditLog.entity == "ticket", AuditLog.entity_id == t.id)
            .order_by(AuditLog.at.desc())
        )
    ]
    if t.company_id:
        row["other_open"] = [
            {"id": o.id, "number": o.number, "subject": o.subject, "status": o.status}
            for o in s.scalars(
                select(Ticket)
                .where(
                    Ticket.company_id == t.company_id,
                    Ticket.id != t.id,
                    Ticket.status.in_(OPEN_STATUSES),
                )
                .limit(8)
            )
        ]
    else:
        row["other_open"] = []
    return row


def _get(s: Session, tid: int) -> Ticket:
    t = s.get(Ticket, tid)
    if t is None:
        raise HTTPException(404, "Tiket neexistuje")
    return t


@router.get("/{tid}")
def get_ticket(tid: int, s: DB, me: Me) -> dict[str, Any]:
    return ticket_detail(s, _get(s, tid), me)


class TicketPatch(BaseModel):
    status: str | None = None
    priority: str | None = None
    assignee_id: int | None = None
    unassign: bool = False
    team_id: int | None = None
    department_id: int | None = None
    category: str | None = None
    subject: str | None = None
    tags: list[str] | None = None
    add_tag: str | None = None


def apply_changes(s: Session, t: Ticket, ch: TicketPatch, me: Agent) -> list[str]:
    """Apply one set of changes, keep SLA timers right, write audit and system messages."""
    now = clock.now()
    lk = Lookup(s)
    done: list[str] = []
    resolved_now = False
    if ch.status and ch.status != t.status:
        if ch.status not in STATUSES:
            raise HTTPException(422, "Neznámy stav")
        old = t.status
        t.sla_paused_at, t.resolution_due = sla.on_status_change(
            old,
            ch.status,
            paused_at=t.sla_paused_at,
            resolution_due=t.resolution_due,
            now=now,
            cal=hours.calendar(t.sla_calendar),
        )
        if ch.status in sla.DONE_STATUSES and t.resolved_at is None:
            t.resolved_at = now
            resolved_now = True
        if ch.status not in sla.DONE_STATUSES:
            t.resolved_at = None
        t.status = ch.status
        done.append(f"stav {STATUS_SK[old]} → {STATUS_SK[ch.status]}")
    if ch.priority and ch.priority != t.priority:
        if ch.priority not in PRIORITIES:
            raise HTTPException(422, "Neznáma priorita")
        company = s.get(Company, t.company_id) if t.company_id else None
        target, cal_name = sla_rule(s, company.tier if company else "standard", ch.priority)
        t.sla_calendar = cal_name
        t.first_response_due, t.resolution_due = sla.deadlines(
            t.created_at, target, hours.calendar(cal_name)
        )
        done.append(f"priorita {PRIO_SK[t.priority]} → {PRIO_SK[ch.priority]}")
        t.priority = ch.priority
    if ch.department_id and ch.department_id != t.department_id:
        old_d, new_d = lk.depts[t.department_id].name, lk.depts[ch.department_id].name
        t.department_id = ch.department_id
        t.team_id = None
        if ch.assignee_id is None:
            t.assignee_id = None
        done.append(f"oddelenie {old_d} → {new_d}")
    if ch.team_id is not None and ch.team_id != t.team_id:
        t.team_id = ch.team_id
        done.append(f"tím {lk.teams[ch.team_id].name}")
    if ch.unassign and t.assignee_id:
        t.assignee_id = None
        done.append("bez riešiteľa")
    elif ch.assignee_id is not None and ch.assignee_id != t.assignee_id:
        a = lk.agents.get(ch.assignee_id)
        if a is None:
            raise HTTPException(422, "Neznámy agent")
        t.assignee_id = a.id
        if a.department_id != t.department_id:
            t.department_id = a.department_id
        t.team_id = a.team_id
        done.append(f"riešiteľ {a.name}")
    if ch.category and ch.category != t.category:
        t.category = ch.category
        done.append(f"kategória {ch.category}")
    if ch.subject and ch.subject != t.subject:
        t.subject = ch.subject
        done.append("predmet upravený")
    if ch.tags is not None and ch.tags != t.tags:
        t.tags = list(dict.fromkeys(ch.tags))
        done.append("štítky upravené")
    if ch.add_tag and ch.add_tag not in t.tags:
        t.tags = [*t.tags, ch.add_tag]
        done.append(f"štítok {ch.add_tag}")
    if done:
        t.updated_at = now
        text = ", ".join(done)
        s.add(
            TicketMessage(
                ticket_id=t.id,
                kind="system",
                agent_id=me.id,
                body=f"{text[0].upper()}{text[1:]} ({me.name})",
                created_at=now,
            )
        )
        action = (
            "ticket.status"
            if ch.status
            else "ticket.assigned"
            if ch.assignee_id
            else "ticket.updated"
        )
        audit(s, me, action, "ticket", t.id, f"{t.number}, {text}")
    if resolved_now:
        webhooks.emit_ticket(s, "ticket.resolved", t)
    return done


@router.patch("/{tid}")
def patch_ticket(tid: int, ch: TicketPatch, s: DB, me: Me) -> dict[str, Any]:
    t = _get(s, tid)
    apply_changes(s, t, ch, me)
    s.commit()
    return ticket_detail(s, t, me)


class MessageIn(BaseModel):
    kind: str = "reply"  # reply | note
    body: str = Field(min_length=1)
    attachments: list[str] = []
    send_email: bool = True
    send_sms: bool = False
    set_status: str | None = None


@router.post("/{tid}/messages")
def post_message(tid: int, m: MessageIn, s: DB, me: Me) -> dict[str, Any]:
    t = _get(s, tid)
    now = clock.now()
    if m.kind not in {"reply", "note"}:
        raise HTTPException(422, "kind musí byť reply alebo note")
    s.add(
        TicketMessage(
            ticket_id=t.id,
            kind=m.kind,
            agent_id=me.id,
            body=m.body,
            attachments=m.attachments,
            created_at=now,
        )
    )
    t.updated_at = now
    if m.kind == "reply":
        if t.first_responded_at is None:
            t.first_responded_at = now
        if t.assignee_id is None:
            t.assignee_id = me.id
        contact = s.get(Contact, t.contact_id) if t.contact_id else None
        dept = s.get(Department, t.department_id)
        assert dept is not None
        if contact and m.send_email:
            s.add(
                Email(
                    thread_key=f"th-{t.id}",
                    direction="out",
                    folder="sent",
                    mailbox_department_id=dept.id,
                    from_addr=f"{me.name} <{dept.mailbox}>",
                    to_addr=contact.email,
                    subject=f"Re: {t.subject} [{t.number}]",
                    body=m.body,
                    read=True,
                    company_id=t.company_id,
                    contact_id=contact.id,
                    agent_id=me.id,
                    ticket_id=t.id,
                    attachments=m.attachments,
                    created_at=now,
                )
            )
        if contact and m.send_sms:
            send_sms(s, me, contact.phone, m.body[:300], contact=contact, ticket_id=t.id)
        audit(s, me, "ticket.reply", "ticket", t.id, f"{t.number}, odpoveď zákazníkovi")
        if t.status == "new" and not m.set_status:
            m.set_status = "open"
    else:
        audit(s, me, "ticket.note", "ticket", t.id, f"{t.number}, interná poznámka")
    if m.set_status:
        apply_changes(s, t, TicketPatch(status=m.set_status), me)
    s.commit()
    return ticket_detail(s, t, me)


class MergeIn(BaseModel):
    target_id: int


@router.post("/{tid}/merge")
def merge(tid: int, body: MergeIn, s: DB, me: Me) -> dict[str, Any]:
    src, dst = _get(s, tid), _get(s, body.target_id)
    if src.id == dst.id:
        raise HTTPException(422, "Tiket nemožno zlúčiť sám so sebou")
    if dst.merged_into_id:
        raise HTTPException(422, "Cieľový tiket je už zlúčený do iného")
    now = clock.now()
    src.merged_into_id = dst.id
    apply_changes(s, src, TicketPatch(status="closed"), me)
    dst.tags = list(dict.fromkeys([*dst.tags, *src.tags]))
    dst.updated_at = now
    s.add(
        TicketMessage(
            ticket_id=src.id,
            kind="system",
            agent_id=me.id,
            created_at=now,
            body=f"Zlúčené do tiketu {dst.number}.",
        )
    )
    s.add(
        TicketMessage(
            ticket_id=dst.id,
            kind="system",
            agent_id=me.id,
            created_at=now,
            body=f"Pripojený tiket {src.number} ({src.subject}).",
        )
    )
    audit(s, me, "ticket.merged", "ticket", src.id, f"{src.number} zlúčený do {dst.number}")
    s.commit()
    return ticket_detail(s, dst, me)


class EscalateIn(BaseModel):
    department_id: int
    reason: str = Field(min_length=3)
    priority: str | None = None


@router.post("/{tid}/escalate")
def escalate(tid: int, body: EscalateIn, s: DB, me: Me) -> dict[str, Any]:
    t = _get(s, tid)
    lk = Lookup(s)
    old = lk.depts[t.department_id].name
    if body.department_id not in lk.depts:
        raise HTTPException(422, "Neznáme oddelenie")
    new = lk.depts[body.department_id].name
    supervisor = s.scalars(
        select(Agent).where(Agent.department_id == body.department_id, Agent.role == "supervisor")
    ).first()
    t.escalated = True
    apply_changes(
        s,
        t,
        TicketPatch(department_id=body.department_id, priority=body.priority, add_tag="eskalované"),
        me,
    )
    if supervisor:
        t.assignee_id = supervisor.id
        t.team_id = supervisor.team_id
    s.add(
        TicketMessage(
            ticket_id=t.id,
            kind="note",
            agent_id=me.id,
            created_at=clock.now(),
            body=f"Eskalácia z oddelenia {old} do oddelenia {new}. {body.reason}",
        )
    )
    audit(s, me, "ticket.escalated", "ticket", t.id, f"{t.number} eskalovaný z {old} do {new}")
    webhooks.emit_ticket(s, "ticket.escalated", t)
    s.commit()
    return ticket_detail(s, t, me)


class BulkIn(BaseModel):
    ids: list[int] = Field(min_length=1)
    changes: TicketPatch


@router.post("/bulk")
def bulk(body: BulkIn, s: DB, me: Me) -> dict[str, Any]:
    changed = 0
    for tid in body.ids:
        t = s.get(Ticket, tid)
        if t and apply_changes(s, t, body.changes, me):
            changed += 1
    audit(s, me, "ticket.bulk", "ticket", None, f"Hromadná zmena {changed} tiketov")
    s.commit()
    return {"changed": changed}


class AssistIn(BaseModel):
    mode: str = "summary"


@router.post("/{tid}/assist")
def assist_ticket(tid: int, body: AssistIn, s: DB, me: Me) -> dict[str, Any]:
    t = _get(s, tid)
    result = assist.assist(body.mode, ticket_detail(s, t, me), me.name)
    return {**result, "ai_available": assist.ai_enabled()}
