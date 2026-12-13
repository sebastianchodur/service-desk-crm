"""Companies, contacts, notes, the 360° timeline and global search."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from crm import clock
from crm.api.core import DB, OPEN_STATUSES, Lookup, Me, audit, iso, ticket_row
from crm.models import (
    Article,
    Call,
    Company,
    Contact,
    Contract,
    Deal,
    Email,
    Equipment,
    Note,
    Order,
    Sms,
    Task,
    Ticket,
)

router = APIRouter(prefix="/api", tags=["customers"])


def company_row(c: Company, lk: Lookup, stats: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": c.id,
        "name": c.name,
        "ico": c.ico,
        "city": c.city,
        "country": c.country,
        "segment": c.segment,
        "tier": c.tier,
        "owner": lk.agent(c.owner_id),
        "tags": c.tags,
        "health": c.health,
        "employees": c.employees,
        "website": c.website,
        "address": c.address,
        "created_at": iso(c.created_at),
        **stats,
    }


@router.get("/companies")
def list_companies(
    s: DB,
    me: Me,
    q: str | None = None,
    segment: list[str] = Query(default=[]),
    tier: list[str] = Query(default=[]),
    city: str | None = None,
    country: str | None = None,
    owner_id: int | None = None,
    tag: str | None = None,
    health: str | None = None,
    has_open: bool = False,
    sort: str = "name",
    page: int = 1,
    page_size: int = 25,
) -> dict[str, Any]:
    query = select(Company)
    if q:
        term = f"%{q}%"
        query = query.where(
            or_(Company.name.ilike(term), Company.ico.ilike(term), Company.city.ilike(term))
        )
    if segment:
        query = query.where(Company.segment.in_(segment))
    if tier:
        query = query.where(Company.tier.in_(tier))
    if city:
        query = query.where(Company.city == city)
    if country:
        query = query.where(Company.country == country)
    if owner_id:
        query = query.where(Company.owner_id == owner_id)
    rows = list(s.scalars(query))
    if tag:
        rows = [c for c in rows if tag in c.tags]
    if health == "risk":
        rows = [c for c in rows if c.health < 50]
    elif health == "good":
        rows = [c for c in rows if c.health >= 75]
    open_t = Counter(s.scalars(select(Ticket.company_id).where(Ticket.status.in_(OPEN_STATUSES))))
    contacts = Counter(s.scalars(select(Contact.company_id)))
    pipeline: dict[int, float] = defaultdict(float)
    for d in s.scalars(select(Deal).where(Deal.stage.not_in(["won", "lost"]))):
        pipeline[d.company_id] += d.value
    mrr: dict[int, float] = defaultdict(float)
    for k in s.scalars(select(Contract).where(Contract.status != "ended")):
        mrr[k.company_id] += k.monthly_value
    if has_open:
        rows = [c for c in rows if open_t[c.id]]
    keys = {
        "name": lambda c: c.name,
        "health": lambda c: c.health,
        "open": lambda c: -open_t[c.id],
        "mrr": lambda c: -mrr[c.id],
        "city": lambda c: c.city,
    }
    rows.sort(key=keys.get(sort, keys["name"]))
    lk = Lookup(s)
    start = (page - 1) * page_size
    items = [
        company_row(
            c,
            lk,
            {
                "open_tickets": open_t[c.id],
                "contacts": contacts[c.id],
                "pipeline": pipeline[c.id],
                "mrr": mrr[c.id],
            },
        )
        for c in rows[start : start + page_size]
    ]
    all_c = list(s.scalars(select(Company)))
    return {
        "items": items,
        "total": len(rows),
        "cities": sorted({c.city for c in all_c}),
        "tags": sorted({t for c in all_c for t in c.tags}),
    }


def timeline(
    s: Session,
    lk: Lookup,
    *,
    company_id: int | None = None,
    contact_id: int | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    """Every touchpoint with a customer, newest first."""

    def where(model: Any) -> Any:
        if contact_id:
            return model.contact_id == contact_id
        return model.company_id == company_id

    ev: list[dict[str, Any]] = []
    for t in s.scalars(select(Ticket).where(where(Ticket))):
        ev.append(
            {
                "type": "ticket",
                "at": iso(t.created_at),
                "id": t.id,
                "title": f"{t.number} {t.subject}",
                "detail": f"{t.status}, {t.priority}",
                "agent": (lk.agent(t.assignee_id) or {}).get("name"),
            }
        )
    for e in s.scalars(select(Email).where(where(Email))):
        ev.append(
            {
                "type": "email",
                "at": iso(e.created_at),
                "id": e.id,
                "direction": e.direction,
                "title": e.subject,
                "detail": e.body[:140],
                "ticket_id": e.ticket_id,
                "agent": (lk.agent(e.agent_id) or {}).get("name"),
            }
        )
    for m in s.scalars(select(Sms).where(where(Sms))):
        ev.append(
            {
                "type": "sms",
                "at": iso(m.created_at),
                "id": m.id,
                "direction": m.direction,
                "title": m.body[:80],
                "detail": m.status,
                "ticket_id": m.ticket_id,
                "agent": (lk.agent(m.agent_id) or {}).get("name"),
            }
        )
    for c in s.scalars(select(Call).where(where(Call))):
        ev.append(
            {
                "type": "call",
                "at": iso(c.started_at),
                "id": c.id,
                "direction": c.direction,
                "title": f"Hovor {c.duration_s // 60}:{c.duration_s % 60:02d}",
                "detail": c.notes or c.outcome,
                "outcome": c.outcome,
                "ticket_id": c.ticket_id,
                "agent": (lk.agent(c.agent_id) or {}).get("name"),
            }
        )
    for n in s.scalars(select(Note).where(where(Note))):
        ev.append(
            {
                "type": "note",
                "at": iso(n.created_at),
                "id": n.id,
                "title": "Poznámka",
                "detail": n.body,
                "agent": (lk.agent(n.agent_id) or {}).get("name"),
            }
        )
    if not contact_id:
        for o in s.scalars(select(Order).where(Order.company_id == company_id)):
            ev.append(
                {
                    "type": "order",
                    "at": iso(o.created_at),
                    "id": o.id,
                    "title": f"{o.number}, {o.total:.2f} €",
                    "detail": o.summary,
                }
            )
        for d in s.scalars(select(Deal).where(Deal.company_id == company_id)):
            ev.append(
                {
                    "type": "deal",
                    "at": iso(d.created_at),
                    "id": d.id,
                    "title": d.title,
                    "detail": f"{d.stage}, {d.value:.0f} €",
                    "agent": (lk.agent(d.owner_id) or {}).get("name"),
                }
            )
    ev.sort(key=lambda x: x["at"], reverse=True)
    return ev[:limit]


@router.get("/companies/{cid}")
def get_company(cid: int, s: DB, me: Me) -> dict[str, Any]:
    c = s.get(Company, cid)
    if c is None:
        raise HTTPException(404, "Firma neexistuje")
    lk = Lookup(s)
    now = clock.now()
    tickets = list(
        s.scalars(select(Ticket).where(Ticket.company_id == cid).order_by(Ticket.created_at.desc()))
    )
    contracts = list(s.scalars(select(Contract).where(Contract.company_id == cid)))
    deals = list(s.scalars(select(Deal).where(Deal.company_id == cid)))
    csat = [t.satisfaction for t in tickets if t.satisfaction]
    last_touch = max((e["at"] for e in timeline(s, lk, company_id=cid, limit=1)), default=None)
    stats = {
        "open_tickets": sum(1 for t in tickets if t.status in OPEN_STATUSES),
        "tickets_90d": sum(1 for t in tickets if (now - t.created_at).days < 90),
        "csat": round(sum(csat) / len(csat), 2) if csat else None,
        "mrr": sum(k.monthly_value for k in contracts if k.status != "ended"),
        "pipeline": sum(d.value for d in deals if d.stage not in {"won", "lost"}),
        "won_value": sum(d.value for d in deals if d.stage == "won"),
        "last_touch": last_touch,
    }
    return {
        **company_row(c, lk, stats),
        "contacts": [
            contact_row(x) for x in s.scalars(select(Contact).where(Contact.company_id == cid))
        ],
        "contracts": [
            {
                "id": k.id,
                "number": k.number,
                "product": k.product,
                "monthly_value": k.monthly_value,
                "start": iso(k.start),
                "end": iso(k.end),
                "status": k.status,
            }
            for k in contracts
        ],
        "orders": [
            {
                "id": o.id,
                "number": o.number,
                "summary": o.summary,
                "total": o.total,
                "status": o.status,
                "created_at": iso(o.created_at),
            }
            for o in s.scalars(
                select(Order).where(Order.company_id == cid).order_by(Order.created_at.desc())
            )
        ],
        "equipment": [
            {
                "id": e.id,
                "model": e.model,
                "serial": e.serial,
                "location": e.location,
                "warranty_until": iso(e.warranty_until),
                "next_service_at": iso(e.next_service_at),
                "open_tickets": sum(
                    1 for t in tickets if t.equipment_id == e.id and t.status in OPEN_STATUSES
                ),
            }
            for e in s.scalars(
                select(Equipment).where(Equipment.company_id == cid).order_by(Equipment.kind)
            )
        ],
        "deals": [
            {
                "id": d.id,
                "title": d.title,
                "stage": d.stage,
                "value": d.value,
                "expected_close": iso(d.expected_close),
                "owner": lk.agent(d.owner_id),
            }
            for d in deals
        ],
        "tickets": [ticket_row(t, lk, now) for t in tickets],
        "notes": [
            {
                "id": n.id,
                "body": n.body,
                "pinned": n.pinned,
                "created_at": iso(n.created_at),
                "agent": lk.agent(n.agent_id),
            }
            for n in s.scalars(
                select(Note)
                .where(Note.company_id == cid)
                .order_by(Note.pinned.desc(), Note.created_at.desc())
            )
        ],
        "tasks": [
            {
                "id": t.id,
                "title": t.title,
                "due_at": iso(t.due_at),
                "done": t.done,
                "kind": t.kind,
                "assignee": lk.agent(t.assignee_id),
            }
            for t in s.scalars(
                select(Task)
                .where(Task.company_id == cid, Task.done.is_(False))
                .order_by(Task.due_at)
            )
        ],
        "timeline": timeline(s, lk, company_id=cid),
    }


class CompanyIn(BaseModel):
    name: str = Field(min_length=2)
    ico: str = ""
    city: str = ""
    country: str = "SK"
    segment: str = "Reštaurácia"
    tier: str = "standard"
    owner_id: int | None = None
    website: str = ""
    address: str = ""
    employees: int = 5
    tags: list[str] = []


@router.post("/companies")
def create_company(data: CompanyIn, s: DB, me: Me) -> dict[str, Any]:
    c = Company(**data.model_dump(), health=70, created_at=clock.now())
    s.add(c)
    s.flush()
    audit(s, me, "company.created", "company", c.id, f"Firma {c.name} založená")
    s.commit()
    return {"id": c.id}


class CompanyPatch(BaseModel):
    tier: str | None = None
    owner_id: int | None = None
    tags: list[str] | None = None
    segment: str | None = None


@router.patch("/companies/{cid}")
def patch_company(cid: int, ch: CompanyPatch, s: DB, me: Me) -> dict[str, Any]:
    c = s.get(Company, cid)
    if c is None:
        raise HTTPException(404, "Firma neexistuje")
    changes = ch.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(c, k, v)
    audit(
        s, me, "company.updated", "company", c.id, f"Firma {c.name} upravená ({', '.join(changes)})"
    )
    s.commit()
    return {"id": c.id}


def contact_row(c: Contact) -> dict[str, Any]:
    return {
        "id": c.id,
        "company_id": c.company_id,
        "name": c.name,
        "position": c.position,
        "email": c.email,
        "phone": c.phone,
        "preferred_channel": c.preferred_channel,
        "is_primary": c.is_primary,
        "sms_opt_in": c.sms_opt_in,
        "portal_access": c.portal_access,
        "tags": c.tags,
    }


@router.get("/contacts")
def list_contacts(
    s: DB,
    me: Me,
    q: str | None = None,
    company_id: int | None = None,
    channel: str | None = None,
    sms_opt_in: bool | None = None,
    page: int = 1,
    page_size: int = 30,
) -> dict[str, Any]:
    query = select(Contact).order_by(Contact.name)
    if q:
        term = f"%{q}%"
        query = query.where(
            or_(
                Contact.name.ilike(term),
                Contact.email.ilike(term),
                Contact.phone.ilike(term),
                Contact.position.ilike(term),
            )
        )
    if company_id:
        query = query.where(Contact.company_id == company_id)
    if channel:
        query = query.where(Contact.preferred_channel == channel)
    if sms_opt_in is not None:
        query = query.where(Contact.sms_opt_in.is_(sms_opt_in))
    rows = list(s.scalars(query))
    lk = Lookup(s)
    open_t = Counter(s.scalars(select(Ticket.contact_id).where(Ticket.status.in_(OPEN_STATUSES))))
    start = (page - 1) * page_size
    return {
        "items": [
            {**contact_row(c), "company": lk.company(c.company_id), "open_tickets": open_t[c.id]}
            for c in rows[start : start + page_size]
        ],
        "total": len(rows),
    }


@router.get("/contacts/{cid}")
def get_contact(cid: int, s: DB, me: Me) -> dict[str, Any]:
    c = s.get(Contact, cid)
    if c is None:
        raise HTTPException(404, "Kontakt neexistuje")
    lk = Lookup(s)
    return {
        **contact_row(c),
        "company": lk.company(c.company_id),
        "timeline": timeline(s, lk, contact_id=cid),
    }


class ContactIn(BaseModel):
    company_id: int
    name: str = Field(min_length=3)
    position: str = ""
    email: str = ""
    phone: str = ""
    preferred_channel: str = "email"
    sms_opt_in: bool = True


@router.post("/contacts")
def create_contact(data: ContactIn, s: DB, me: Me) -> dict[str, Any]:
    c = Contact(**data.model_dump(), is_primary=False, tags=[])
    s.add(c)
    s.flush()
    audit(s, me, "contact.created", "contact", c.id, f"Kontakt {c.name} pridaný")
    s.commit()
    return contact_row(c)


class ContactPatch(BaseModel):
    position: str | None = None
    email: str | None = None
    phone: str | None = None
    preferred_channel: str | None = None
    sms_opt_in: bool | None = None


@router.patch("/contacts/{cid}")
def patch_contact(cid: int, ch: ContactPatch, s: DB, me: Me) -> dict[str, Any]:
    c = s.get(Contact, cid)
    if c is None:
        raise HTTPException(404, "Kontakt neexistuje")
    for k, v in ch.model_dump(exclude_none=True).items():
        setattr(c, k, v)
    audit(s, me, "contact.updated", "contact", c.id, f"Kontakt {c.name} upravený")
    s.commit()
    return contact_row(c)


class NoteIn(BaseModel):
    company_id: int
    contact_id: int | None = None
    body: str = Field(min_length=1)
    pinned: bool = False


@router.post("/notes")
def create_note(data: NoteIn, s: DB, me: Me) -> dict[str, Any]:
    n = Note(**data.model_dump(), agent_id=me.id, created_at=clock.now())
    s.add(n)
    s.flush()
    audit(s, me, "note.created", "company", data.company_id, "Pridaná poznámka k firme")
    s.commit()
    return {"id": n.id}


@router.patch("/notes/{nid}")
def pin_note(nid: int, s: DB, me: Me, pinned: bool = True) -> dict[str, Any]:
    n = s.get(Note, nid)
    if n is None:
        raise HTTPException(404, "Poznámka neexistuje")
    n.pinned = pinned
    s.commit()
    return {"id": n.id, "pinned": n.pinned}


@router.get("/search")
def search(q: str, s: DB, me: Me) -> dict[str, Any]:
    term = f"%{q.strip()}%"
    if len(q.strip()) < 2:
        return {"tickets": [], "companies": [], "contacts": [], "articles": []}
    lk = Lookup(s)
    return {
        "tickets": [
            {"id": t.id, "number": t.number, "subject": t.subject, "status": t.status}
            for t in s.scalars(
                select(Ticket)
                .where(or_(Ticket.subject.ilike(term), Ticket.number.ilike(term)))
                .order_by(Ticket.created_at.desc())
                .limit(6)
            )
        ],
        "companies": [
            {"id": c.id, "name": c.name, "city": c.city}
            for c in s.scalars(
                select(Company)
                .where(or_(Company.name.ilike(term), Company.ico.ilike(term)))
                .limit(6)
            )
        ],
        "contacts": [
            {
                "id": c.id,
                "name": c.name,
                "company": (lk.company(c.company_id) or {}).get("name"),
                "company_id": c.company_id,
            }
            for c in s.scalars(
                select(Contact)
                .where(
                    or_(
                        Contact.name.ilike(term),
                        Contact.email.ilike(term),
                        Contact.phone.ilike(term),
                    )
                )
                .limit(6)
            )
        ],
        "articles": [
            {"id": a.id, "title": a.title}
            for a in s.scalars(
                select(Article)
                .where(or_(Article.title.ilike(term), Article.body.ilike(term)))
                .limit(4)
            )
        ],
    }
