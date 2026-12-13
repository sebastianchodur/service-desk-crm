"""Shared API pieces: database session, current user, visibility, serializers."""

from __future__ import annotations

from collections.abc import Iterator
from contextvars import ContextVar
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from crm import clock, hours, sla
from crm.models import (
    Agent,
    AuditLog,
    Company,
    Contact,
    Department,
    SlaRule,
    Team,
    Ticket,
)

ROLE_RANK = {"agent": 0, "supervisor": 1, "manager": 2, "admin": 3}
OPEN_STATUSES = {"new", "open", "pending", "on_hold"}

# Which client made the request (header X-Client); set by a middleware in app.py.
# The MCP server sends "mcp", so the audit log shows what an AI assistant did.
CLIENT: ContextVar[str] = ContextVar("crm_client", default="")


def get_session(request: Request) -> Iterator[Session]:
    yield from request.app.state.db.session()


DB = Annotated[Session, Depends(get_session)]


def current_agent(s: DB, x_agent_id: Annotated[int | None, Header()] = None) -> Agent:
    """The fictional user chosen in the user switcher (header X-Agent-Id). Default: admin."""
    agent = s.get(Agent, x_agent_id) if x_agent_id else None
    if agent is None:
        agent = s.scalars(select(Agent).where(Agent.role == "admin").order_by(Agent.id)).first()
    if agent is None:
        raise HTTPException(503, "Databáza je prázdna, spustite reset dát.")
    return agent


Me = Annotated[Agent, Depends(current_agent)]


def require(me: Agent, role: str) -> None:
    if ROLE_RANK[me.role] < ROLE_RANK[role]:
        raise HTTPException(403, "Na túto akciu nemáte oprávnenie.")


def visible_departments(me: Agent) -> set[int] | None:
    """None means all departments (manager and admin)."""
    return None if ROLE_RANK[me.role] >= ROLE_RANK["manager"] else {me.department_id}


def audit(
    s: Session, me: Agent | None, action: str, entity: str, eid: int | None, text: str
) -> None:
    s.add(
        AuditLog(
            at=clock.now(),
            actor_id=me.id if me else None,
            action=action,
            entity=entity,
            entity_id=eid,
            summary=(text + " (cez AI asistenta, MCP)" if CLIENT.get() == "mcp" else text)[:300],
        )
    )


def iso(d: datetime | None) -> str | None:
    return d.isoformat() if d else None


class Lookup:
    """Small per-request cache of names, so serializers do not query row by row."""

    def __init__(self, s: Session) -> None:
        self.s = s
        self.agents = {a.id: a for a in s.scalars(select(Agent))}
        self.depts = {d.id: d for d in s.scalars(select(Department))}
        self.teams = {t.id: t for t in s.scalars(select(Team))}
        self._companies: dict[int, Company] | None = None
        self._contacts: dict[int, Contact] | None = None

    @property
    def companies(self) -> dict[int, Company]:
        if self._companies is None:
            self._companies = {c.id: c for c in self.s.scalars(select(Company))}
        return self._companies

    @property
    def contacts(self) -> dict[int, Contact]:
        if self._contacts is None:
            self._contacts = {c.id: c for c in self.s.scalars(select(Contact))}
        return self._contacts

    def agent(self, aid: int | None) -> dict[str, Any] | None:
        a = self.agents.get(aid) if aid else None
        return {"id": a.id, "name": a.name} if a else None

    def company(self, cid: int | None) -> dict[str, Any] | None:
        c = self.companies.get(cid) if cid else None
        return {"id": c.id, "name": c.name, "tier": c.tier} if c else None

    def contact(self, cid: int | None) -> dict[str, Any] | None:
        c = self.contacts.get(cid) if cid else None
        return {"id": c.id, "name": c.name, "email": c.email, "phone": c.phone} if c else None


def ticket_sla(t: Ticket, now: datetime | None = None) -> dict[str, Any]:
    return sla.status(
        created=t.created_at,
        first_due=t.first_response_due,
        resolution_due=t.resolution_due,
        first_responded_at=t.first_responded_at,
        resolved_at=t.resolved_at,
        paused_at=t.sla_paused_at,
        now=now or clock.now(),
        cal=hours.calendar(t.sla_calendar),
    )


def ticket_row(t: Ticket, lk: Lookup, now: datetime) -> dict[str, Any]:
    return {
        "id": t.id,
        "number": t.number,
        "subject": t.subject,
        "status": t.status,
        "priority": t.priority,
        "category": t.category,
        "channel": t.channel,
        "tags": t.tags,
        "company": lk.company(t.company_id),
        "contact": lk.contact(t.contact_id),
        "department_id": t.department_id,
        "team_id": t.team_id,
        "assignee": lk.agent(t.assignee_id),
        "created_at": iso(t.created_at),
        "updated_at": iso(t.updated_at),
        "resolved_at": iso(t.resolved_at),
        "escalated": t.escalated,
        "merged_into_id": t.merged_into_id,
        "satisfaction": t.satisfaction,
        "sla": ticket_sla(t, now),
    }


def sla_target(s: Session, tier: str, priority: str) -> sla.Target:
    return sla_rule(s, tier, priority)[0]


def sla_rule(s: Session, tier: str, priority: str) -> tuple[sla.Target, str]:
    """Target and calendar name ("24x7" or "business") for a tier and priority."""
    rule = s.scalars(
        select(SlaRule).where(SlaRule.tier == tier, SlaRule.priority == priority)
    ).first()
    if rule is None:
        return sla.Target(8 * 60, 72 * 60), "business"
    return sla.Target(rule.first_response_min, rule.resolution_min), rule.calendar


def template_values(
    lk: Lookup,
    *,
    me: Agent,
    contact_id: int | None = None,
    ticket: Ticket | None = None,
    company_id: int | None = None,
) -> dict[str, str]:
    from crm.seeddata import ORG_NAME

    vals = {"agent.name": me.name, "org.name": ORG_NAME, "date": (clock.now()).strftime("%d.%m.%Y")}
    if ticket:
        vals["ticket.number"] = ticket.number
        vals["ticket.subject"] = ticket.subject
        contact_id = contact_id or ticket.contact_id
        company_id = company_id or ticket.company_id
    if contact_id and contact_id in lk.contacts:
        c = lk.contacts[contact_id]
        vals["contact.name"] = c.name
        vals["contact.first_name"] = c.name.split(" ")[0]
        company_id = company_id or c.company_id
    if company_id and company_id in lk.companies:
        vals["company.name"] = lk.companies[company_id].name
    return vals
