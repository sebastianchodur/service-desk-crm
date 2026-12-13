"""Meta data, dashboard, reports, audit log, settings and data reset."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from crm import assist, clock, hours, sla
from crm.api.core import (
    DB,
    OPEN_STATUSES,
    Lookup,
    Me,
    audit,
    iso,
    require,
    ticket_row,
    ticket_sla,
    visible_departments,
)
from crm.demo import public_demo
from crm.models import (
    Agent,
    AuditLog,
    Call,
    Department,
    Email,
    RoutingRule,
    SlaRule,
    Sms,
    Task,
    Team,
    Ticket,
)
from crm.seed import seed
from crm.seeddata import ORG_NAME, TICKET_SCENARIOS

router = APIRouter(prefix="/api", tags=["admin"])


def agent_row(a: Agent) -> dict[str, Any]:
    return {
        "id": a.id,
        "name": a.name,
        "email": a.email,
        "phone": a.phone,
        "role": a.role,
        "department_id": a.department_id,
        "team_id": a.team_id,
        "active": a.active,
        "status": a.status,
        "languages": a.languages,
    }


@router.get("/meta")
def meta(s: DB, me: Me) -> dict[str, Any]:
    depts = list(s.scalars(select(Department).order_by(Department.id)))
    teams = list(s.scalars(select(Team).order_by(Team.id)))
    code_by_id = {d.id: d.code for d in depts}
    used = s.execute(select(Ticket.department_id, Ticket.category).distinct()).all()
    cats: dict[int, set[str]] = defaultdict(set)
    for d in depts:
        cats[d.id] |= {c for c, *_ in TICKET_SCENARIOS.get(d.code, [])}
    for did, cat in used:
        cats[did].add(cat)
    tags = sorted({t for tags in s.scalars(select(Ticket.tags)) for t in tags})
    return {
        "org": ORG_NAME,
        "now": iso(clock.now()),
        "public_demo": public_demo(),
        "me": agent_row(me),
        "visible_departments": sorted(visible_departments(me) or code_by_id),
        "departments": [
            {
                "id": d.id,
                "code": d.code,
                "name": d.name,
                "mailbox": d.mailbox,
                "phone": d.phone,
                "description": d.description,
                "categories": sorted(cats[d.id]),
                "teams": [{"id": t.id, "name": t.name} for t in teams if t.department_id == d.id],
            }
            for d in depts
        ],
        "agents": [
            agent_row(a) for a in s.scalars(select(Agent).order_by(Agent.department_id, Agent.name))
        ],
        "tags": tags,
        "ai_available": assist.ai_enabled(),
    }


@router.get("/dashboard")
def dashboard(s: DB, me: Me) -> dict[str, Any]:
    now = clock.now()
    lk = Lookup(s)
    vis = visible_departments(me)
    open_q = select(Ticket).where(Ticket.status.in_(OPEN_STATUSES), Ticket.merged_into_id.is_(None))
    if vis is not None:
        open_q = open_q.where(Ticket.department_id.in_(vis))
    open_t = list(s.scalars(open_q))
    slas = {t.id: ticket_sla(t, now) for t in open_t}
    mine = [t for t in open_t if t.assignee_id == me.id]
    risky = sorted(
        [t for t in open_t if slas[t.id]["overall"] in {"breached", "at_risk"}],
        key=lambda t: t.resolution_due,
    )
    today0 = now.replace(hour=0, minute=0, second=0)
    tasks = list(
        s.scalars(
            select(Task)
            .where(
                Task.assignee_id == me.id,
                Task.done.is_(False),
                Task.due_at < today0 + timedelta(days=1),
            )
            .order_by(Task.due_at)
        )
    )
    created_today = (
        s.scalar(select(func.count()).select_from(Ticket).where(Ticket.created_at >= today0)) or 0
    )
    resolved_today = (
        s.scalar(select(func.count()).select_from(Ticket).where(Ticket.resolved_at >= today0)) or 0
    )
    mail_q = (
        select(func.count())
        .select_from(Email)
        .where(Email.folder == "inbox", Email.read.is_(False))
    )
    if vis is not None:
        mail_q = mail_q.where(Email.mailbox_department_id.in_(vis))
    calls_today = list(s.scalars(select(Call).where(Call.started_at >= today0)))
    act_q = (
        select(AuditLog)
        .where(AuditLog.action != "auth.login")
        .order_by(AuditLog.at.desc())
        .limit(12)
    )
    per_dept = Counter(t.department_id for t in open_t)
    return {
        "counts": {
            "open": len(open_t),
            "mine": len(mine),
            "unassigned": sum(1 for t in open_t if t.assignee_id is None),
            "breached": sum(1 for t in open_t if slas[t.id]["overall"] == "breached"),
            "at_risk": sum(1 for t in open_t if slas[t.id]["overall"] == "at_risk"),
            "created_today": created_today,
            "resolved_today": resolved_today,
            "unread_email": s.scalar(mail_q) or 0,
            "calls_today": len(calls_today),
            "missed_calls_today": sum(1 for c in calls_today if c.outcome == "missed"),
            "tasks_overdue": sum(1 for t in tasks if t.due_at < now),
        },
        "my_tickets": [
            ticket_row(t, lk, now) for t in sorted(mine, key=lambda t: t.resolution_due)[:8]
        ],
        "risky": [ticket_row(t, lk, now) for t in risky[:8]],
        "tasks": [
            {
                "id": t.id,
                "title": t.title,
                "kind": t.kind,
                "due_at": iso(t.due_at),
                "overdue": t.due_at < now,
                "company": lk.company(t.company_id),
                "ticket_id": t.ticket_id,
            }
            for t in tasks[:10]
        ],
        "activity": [
            {
                "at": iso(a.at),
                "actor": lk.agents[a.actor_id].name if a.actor_id else "systém",
                "action": a.action,
                "summary": a.summary,
                "entity": a.entity,
                "entity_id": a.entity_id,
            }
            for a in s.scalars(act_q)
        ],
        "open_by_department": [
            {"department_id": d, "count": n} for d, n in sorted(per_dept.items())
        ],
    }


@router.get("/reports")
def reports(s: DB, me: Me, days: int = 30, department_id: int | None = None) -> dict[str, Any]:
    now = clock.now()
    since = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0)
    lk = Lookup(s)
    tq = select(Ticket).where(Ticket.merged_into_id.is_(None))
    if department_id:
        tq = tq.where(Ticket.department_id == department_id)
    all_t = list(s.scalars(tq))
    period = [t for t in all_t if t.created_at >= since]
    resolved = [t for t in all_t if t.resolved_at and t.resolved_at >= since]
    day_keys = [(since + timedelta(days=i)).date().isoformat() for i in range(days)]
    created_by_day = Counter(t.created_at.date().isoformat() for t in period)
    resolved_by_day = Counter(t.resolved_at.date().isoformat() for t in resolved if t.resolved_at)

    fr = [t for t in period if t.first_responded_at]
    fr_met = sum(
        1 for t in fr if t.first_responded_at and t.first_responded_at <= t.first_response_due
    )
    res_met = sum(1 for t in resolved if t.resolved_at and t.resolved_at <= t.resolution_due)
    fr_minutes = sorted(
        (t.first_responded_at - t.created_at).total_seconds() / 60
        for t in fr
        if t.first_responded_at
    )
    res_hours = sorted(
        (t.resolved_at - t.created_at).total_seconds() / 3600 for t in resolved if t.resolved_at
    )
    csat = [t.satisfaction for t in resolved if t.satisfaction]

    def median(xs: list[float]) -> float | None:
        return round(xs[len(xs) // 2], 1) if xs else None

    open_now = [t for t in all_t if t.status in OPEN_STATUSES]
    age_buckets: Counter[str] = Counter()
    for t in open_now:
        h = (now - t.created_at).total_seconds() / 3600
        age_buckets[
            "< 4 h"
            if h < 4
            else "4 až 24 h"
            if h < 24
            else "1 až 3 dni"
            if h < 72
            else "3 až 7 dní"
            if h < 168
            else "> 7 dní"
        ] += 1

    by_dept = []
    for d in lk.depts.values():
        if department_id and d.id != department_id:
            continue
        dt = [t for t in period if t.department_id == d.id]
        dr = [t for t in resolved if t.department_id == d.id]
        met = sum(1 for t in dr if t.resolved_at and t.resolved_at <= t.resolution_due)
        by_dept.append(
            {
                "department_id": d.id,
                "name": d.name,
                "created": len(dt),
                "resolved": len(dr),
                "open": sum(1 for t in open_now if t.department_id == d.id),
                "sla_pct": round(100 * met / len(dr), 1) if dr else None,
            }
        )

    agents: dict[int, dict[str, Any]] = {}
    for t in resolved:
        if t.assignee_id:
            a = agents.setdefault(t.assignee_id, {"resolved": 0, "csat": [], "calls": 0})
            a["resolved"] += 1
            if t.satisfaction:
                a["csat"].append(t.satisfaction)
    cq = select(Call).where(Call.started_at >= since)
    if department_id:
        cq = cq.where(Call.department_id == department_id)
    calls = list(s.scalars(cq))
    for c in calls:
        if c.agent_id:
            agents.setdefault(c.agent_id, {"resolved": 0, "csat": [], "calls": 0})["calls"] += 1
    leaderboard = sorted(
        (
            {
                "agent": lk.agent(aid),
                "department_id": lk.agents[aid].department_id,
                "resolved": v["resolved"],
                "calls": v["calls"],
                "csat": round(sum(v["csat"]) / len(v["csat"]), 2) if v["csat"] else None,
            }
            for aid, v in agents.items()
        ),
        key=lambda r: (-r["resolved"], -r["calls"]),
    )[:12]

    calls_by_day = Counter(c.started_at.date().isoformat() for c in calls)
    answered = [c for c in calls if c.outcome == "answered"]
    smsq = list(s.scalars(select(Sms).where(Sms.created_at >= since, Sms.direction == "out")))
    sms_status = Counter(m.status for m in smsq)
    emails = list(s.scalars(select(Email).where(Email.created_at >= since)))
    from crm.models import Deal

    deals = list(s.scalars(select(Deal)))
    pipeline = []
    for st in ["lead", "qualified", "proposal", "negotiation", "won", "lost"]:
        ds = [d for d in deals if d.stage == st]
        pipeline.append(
            {
                "stage": st,
                "count": len(ds),
                "value": sum(d.value for d in ds),
                "weighted": round(sum(d.value * d.probability / 100 for d in ds)),
            }
        )
    won_period = [d for d in deals if d.stage == "won" and d.expected_close >= since]
    lost_period = [d for d in deals if d.stage == "lost" and d.expected_close >= since]

    return {
        "days": days,
        "since": iso(since),
        "summary": {
            "created": len(period),
            "resolved": len(resolved),
            "open": len(open_now),
            "first_response_sla_pct": round(100 * fr_met / len(fr), 1) if fr else None,
            "resolution_sla_pct": round(100 * res_met / len(resolved), 1) if resolved else None,
            "median_first_response_min": median(fr_minutes),
            "median_resolution_h": median(res_hours),
            "csat": round(sum(csat) / len(csat), 2) if csat else None,
            "csat_responses": len(csat),
            "won_value": sum(d.value for d in won_period),
            "win_rate_pct": round(100 * len(won_period) / (len(won_period) + len(lost_period)), 1)
            if won_period or lost_period
            else None,
        },
        "volume": [
            {
                "day": k,
                "created": created_by_day[k],
                "resolved": resolved_by_day[k],
                "calls": calls_by_day[k],
            }
            for k in day_keys
        ],
        "by_department": by_dept,
        "by_channel": dict(Counter(t.channel for t in period)),
        "by_priority": dict(Counter(t.priority for t in period)),
        "by_category": Counter(t.category for t in period).most_common(10),
        "csat_distribution": {str(k): csat.count(k) for k in range(1, 6)},
        "backlog_age": [
            {"bucket": b, "count": age_buckets[b]}
            for b in ["< 4 h", "4 až 24 h", "1 až 3 dni", "3 až 7 dní", "> 7 dní"]
        ],
        "leaderboard": leaderboard,
        "calls": {
            "total": len(calls),
            "answered": len(answered),
            "missed": sum(1 for c in calls if c.outcome == "missed"),
            "avg_duration_s": round(sum(c.duration_s for c in answered) / len(answered))
            if answered
            else 0,
        },
        "sms": {
            "sent": len(smsq),
            "delivered": sms_status["delivered"],
            "failed": sms_status["failed"],
            "cost_eur": round(sum(m.cost_eur for m in smsq), 2),
        },
        "email": {
            "in": sum(1 for e in emails if e.direction == "in"),
            "out": sum(1 for e in emails if e.direction == "out"),
        },
        "pipeline": pipeline,
    }


@router.get("/audit")
def audit_log(
    s: DB,
    me: Me,
    actor_id: int | None = None,
    entity: str | None = None,
    action: str | None = None,
    q: str | None = None,
    date_from: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    query = select(AuditLog).order_by(AuditLog.at.desc(), AuditLog.id.desc())
    if actor_id:
        query = query.where(AuditLog.actor_id == actor_id)
    if entity:
        query = query.where(AuditLog.entity == entity)
    if action:
        query = query.where(AuditLog.action.startswith(action))
    if q:
        query = query.where(or_(AuditLog.summary.ilike(f"%{q}%"), AuditLog.action.ilike(f"%{q}%")))
    if date_from:
        query = query.where(AuditLog.at >= datetime.fromisoformat(date_from))
    total = s.scalar(select(func.count()).select_from(query.subquery())) or 0
    lk = Lookup(s)
    rows = s.scalars(query.offset((page - 1) * page_size).limit(page_size))
    actions = sorted({a for a in s.scalars(select(AuditLog.action).distinct())})
    return {
        "items": [
            {
                "id": a.id,
                "at": iso(a.at),
                "actor": lk.agent(a.actor_id),
                "action": a.action,
                "entity": a.entity,
                "entity_id": a.entity_id,
                "summary": a.summary,
            }
            for a in rows
        ],
        "total": total,
        "actions": actions,
    }


# ---- settings ----------------------------------------------------------------------------
@router.get("/settings/sla")
def get_sla(s: DB, me: Me) -> list[dict[str, Any]]:
    return [
        {
            "id": r.id,
            "tier": r.tier,
            "priority": r.priority,
            "first_response_min": r.first_response_min,
            "resolution_min": r.resolution_min,
            "calendar": r.calendar,
        }
        for r in s.scalars(select(SlaRule).order_by(SlaRule.id))
    ]


class SlaIn(BaseModel):
    id: int
    first_response_min: int = Field(ge=5)
    resolution_min: int = Field(ge=15)
    calendar: str | None = Field(default=None, pattern="^(24x7|business)$")


@router.put("/settings/sla")
def put_sla(rules: list[SlaIn], s: DB, me: Me) -> list[dict[str, Any]]:
    require(me, "manager")
    for r in rules:
        row = s.get(SlaRule, r.id)
        cal = r.calendar or (row.calendar if row else "24x7")
        if row and (row.first_response_min, row.resolution_min, row.calendar) != (
            r.first_response_min,
            r.resolution_min,
            cal,
        ):
            if r.resolution_min < r.first_response_min:
                raise HTTPException(422, "Vyriešenie nemôže byť skôr ako prvá odpoveď")
            audit(
                s,
                me,
                "settings.sla",
                "sla",
                row.id,
                f"SLA {row.tier}/{row.priority} na {r.first_response_min} a {r.resolution_min} min ({cal})",
            )
            row.first_response_min, row.resolution_min = r.first_response_min, r.resolution_min
            row.calendar = cal
    s.commit()
    return get_sla(s, me)


@router.get("/settings/hours")
def get_hours(s: DB, me: Me) -> dict[str, Any]:
    """Business hours and the Slovak days of rest for this year and the next one."""
    year = clock.now().year
    days = [
        {"date": d.isoformat(), "name": name}
        for y in (year, year + 1)
        for d, name in sla.days_of_rest(y).items()
    ]
    return {**hours.as_dict(), "workdays": "Po až Pi", "days_of_rest": days}


class HoursIn(BaseModel):
    opens: str = Field(pattern=r"^\d{2}:\d{2}$")
    closes: str = Field(pattern=r"^\d{2}:\d{2}$")


@router.put("/settings/hours")
def put_hours(body: HoursIn, s: DB, me: Me) -> dict[str, Any]:
    """New hours apply to deadlines computed from now on; existing deadlines stay."""
    require(me, "manager")
    try:
        hours.save(s, body.opens, body.closes)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    audit(s, me, "settings.hours", "sla", None, f"Pracovné hodiny {body.opens} až {body.closes}")
    s.commit()
    return get_hours(s, me)


@router.get("/settings/routing")
def get_routing(s: DB, me: Me) -> list[dict[str, Any]]:
    return [
        {
            "id": r.id,
            "position": r.position,
            "keyword": r.keyword,
            "department_id": r.department_id,
            "category": r.category,
            "priority": r.priority,
            "active": r.active,
        }
        for r in s.scalars(select(RoutingRule).order_by(RoutingRule.position))
    ]


class RuleIn(BaseModel):
    keyword: str = Field(min_length=2)
    department_id: int
    category: str
    priority: str = "normal"
    active: bool = True


@router.post("/settings/routing")
def add_rule(data: RuleIn, s: DB, me: Me) -> list[dict[str, Any]]:
    require(me, "supervisor")
    pos = (s.scalar(select(func.max(RoutingRule.position))) or 0) + 1
    r = RoutingRule(position=pos, **data.model_dump())
    s.add(r)
    s.flush()
    audit(s, me, "settings.routing", "routing", r.id, f"Nové pravidlo „{r.keyword}“")
    s.commit()
    return get_routing(s, me)


@router.put("/settings/routing/{rid}")
def update_rule(rid: int, data: RuleIn, s: DB, me: Me) -> list[dict[str, Any]]:
    require(me, "supervisor")
    r = s.get(RoutingRule, rid)
    if r is None:
        raise HTTPException(404, "Pravidlo neexistuje")
    for k, v in data.model_dump().items():
        setattr(r, k, v)
    audit(s, me, "settings.routing", "routing", r.id, f"Pravidlo „{r.keyword}“ upravené")
    s.commit()
    return get_routing(s, me)


class AgentPatch(BaseModel):
    role: str | None = None
    active: bool | None = None
    team_id: int | None = None
    status: str | None = None


@router.patch("/agents/{aid}")
def patch_agent(aid: int, ch: AgentPatch, s: DB, me: Me) -> dict[str, Any]:
    a = s.get(Agent, aid)
    if a is None:
        raise HTTPException(404, "Používateľ neexistuje")
    if ch.status and a.id == me.id and ch.role is None and ch.active is None and ch.team_id is None:
        a.status = ch.status  # anyone may change their own presence
    else:
        require(me, "admin")
        if ch.role and ch.role not in {"agent", "supervisor", "manager", "admin"}:
            raise HTTPException(422, "Neznáma rola")
        for k, v in ch.model_dump(exclude_none=True).items():
            setattr(a, k, v)
        if ch.team_id:
            team = s.get(Team, ch.team_id)
            if team:
                a.department_id = team.department_id
        audit(s, me, "settings.user", "agent", a.id, f"Používateľ {a.name} upravený")
    s.commit()
    return agent_row(a)


@router.post("/admin/reset")
def reset(request: Request, s: DB, me: Me) -> dict[str, Any]:
    """Drop everything and seed again from the same seed, relative to the current time."""
    require(me, "manager")
    s.close()
    db = request.app.state.db
    db.drop_all()
    db.create_all()
    with db.sessions() as fresh:
        seed(fresh)
        hours.load(fresh)
        n = fresh.scalar(select(func.count()).select_from(Ticket))
    return {"ok": True, "tickets": n}
