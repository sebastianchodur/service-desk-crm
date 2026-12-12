"""P8 Sales call coaching API: reps, their scores, call reviews and a simulated call.

Flow: a rep makes a sales call -> the transcript is reviewed (Claude or rules) -> the rep
gets the feedback as a ticket in the sales department -> the sales lead sees the score in
the rep's profile, and gets a coaching task when a call scores below 60.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from crm import clock, coaching, webhooks
from crm import coaching_data as CD
from crm.api.core import DB, ROLE_RANK, Me, audit, iso
from crm.api.tickets import TicketCreate, create_ticket
from crm.models import (
    Agent,
    AuditLog,
    Call,
    CallReview,
    Company,
    Contact,
    Deal,
    Department,
    Task,
    Ticket,
)

router = APIRouter(prefix="/api/coaching", tags=["coaching"])

CATEGORY = "Spätná väzba k hovoru"
COACH_BELOW = 60  # a call under this score creates a coaching task for the sales lead
PROFILE_ORDER = [0, 3, 2, 4, 1]  # demo skill profile per sales person, by id order


def sales_dept(s: Session) -> Department:
    d = s.scalars(select(Department).where(Department.code == "SALES")).one()
    return d


def sales_people(s: Session) -> list[Agent]:
    d = sales_dept(s)
    return list(
        s.scalars(
            select(Agent)
            .where(Agent.department_id == d.id, Agent.active.is_(True))
            .order_by(Agent.id)
        )
    )


def is_lead(me: Agent, s: Session) -> bool:
    """Sales supervisor, any manager or admin: sees every rep and the manager notes."""
    return ROLE_RANK[me.role] >= ROLE_RANK["manager"] or (
        me.role == "supervisor" and me.department_id == sales_dept(s).id
    )


def lead_for(s: Session, rep: Agent) -> Agent | None:
    """Who coaches this rep: the sales supervisor, or a manager for the supervisor."""
    if rep.role != "supervisor":
        sup = s.scalars(
            select(Agent).where(
                Agent.department_id == rep.department_id, Agent.role == "supervisor"
            )
        ).first()
        if sup:
            return sup
    return s.scalars(select(Agent).where(Agent.role == "manager").order_by(Agent.id)).first()


def profile_for(s: Session, rep: Agent) -> tuple[int, CD.Profile]:
    ids = [a.id for a in sales_people(s)]
    i = ids.index(rep.id) if rep.id in ids else 3
    idx = PROFILE_ORDER[i % len(PROFILE_ORDER)]
    return idx, CD.PROFILES[idx][1]


# ---- writing a review ------------------------------------------------------------------------
def record_review(
    s: Session,
    call: Call,
    scenario: CD.Scenario,
    *,
    at: datetime,
    use_ai: bool | None = None,
    resolved: bool = False,
) -> CallReview:
    rep = s.get(Agent, call.agent_id)
    company = s.get(Company, call.company_id) if call.company_id else None
    assert rep is not None and call.transcript
    r = coaching.review(call.transcript, scenario.label, use_ai=use_ai)
    cname = company.name if company else call.phone
    t = create_ticket(
        s,
        None,
        TicketCreate(
            subject=f"Spätná väzba k hovoru: {cname}, {r.score}/100",
            body=coaching.feedback_text(r, scenario.label, cname),
            company_id=company.id if company else None,
            department_id=call.department_id,
            assignee_id=rep.id,
            priority="high" if r.score < 50 else "normal",
            category=CATEGORY,
            channel="phone",
            tags=["spätná väzba", "obchodný hovor"],
            auto_assign=False,
        ),
        created_at=at,
    )
    for a in s.scalars(
        select(AuditLog).where(AuditLog.entity == "ticket", AuditLog.entity_id == t.id)
    ):
        a.at = at  # create_ticket logs "now"; the demo history needs the call's time
    if resolved:
        t.status, t.first_responded_at = "closed", at + timedelta(hours=2)
        t.resolved_at = t.updated_at = at + timedelta(hours=3)
    rv = CallReview(
        call_id=call.id,
        agent_id=rep.id,
        ticket_id=t.id,
        scenario=scenario.key,
        engine=r.engine,
        score=r.score,
        criteria=r.criteria,
        strengths=r.strengths,
        improvements=r.improvements,
        summary=r.summary,
        manager_note=r.manager_note,
        created_at=at,
    )
    s.add(rv)
    s.flush()
    lead = lead_for(s, rep)
    if lead and r.score < COACH_BELOW:
        due = (at + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        while due.weekday() >= 5:
            due += timedelta(days=1)
        s.add(
            Task(
                title=f"Koučing: prebrať hovor {rep.name} s {cname} ({r.score}/100)",
                kind="meeting",
                due_at=due,
                duration_min=20,
                done=resolved,
                priority="high" if r.score < 40 else "normal",
                assignee_id=lead.id,
                company_id=company.id if company else None,
                ticket_id=t.id,
                created_at=at,
            )
        )
    webhooks.emit(
        s,
        "call.reviewed",
        {
            "review_id": rv.id,
            "rep": rep.name,
            "score": r.score,
            "engine": r.engine,
            "ticket": t.number,
            "company": cname,
            "manager_note": r.manager_note,
        },
    )
    return rv


def make_call(
    s: Session,
    r: random.Random,
    rep: Agent,
    at: datetime,
    *,
    boost: float | None = None,
) -> tuple[Call, CD.Scenario]:
    idx, profile = profile_for(s, rep)
    companies = list(s.scalars(select(Company).where(Company.owner_id == rep.id))) or list(
        s.scalars(select(Company).order_by(Company.id))
    )
    company = r.choice(companies)
    contacts = list(s.scalars(select(Contact).where(Contact.company_id == company.id)))
    contact = r.choice(contacts) if contacts else None
    sc = r.choice(CD.SCENARIOS)
    text, _levels = CD.build_transcript(
        r,
        sc,
        profile,
        rep_name=rep.name,
        contact_name=contact.name if contact else "Novák",
        boost=(0.5 if idx == CD.IMPROVING else 0.0) if boost is None else boost,
    )
    words = len(text.split())
    call = Call(
        direction="out",
        phone=contact.phone if contact else "+421 900 000 000",
        company_id=company.id,
        contact_id=contact.id if contact else None,
        agent_id=rep.id,
        department_id=rep.department_id,
        started_at=at,
        duration_s=int(words / 2.3) + r.randint(30, 120),
        outcome="answered",
        notes=f"{sc.label}. Prepis hodnotený automaticky.",
        recording=None,
        transcript=text,
    )
    s.add(call)
    s.flush()
    return call, sc


# ---- reading ---------------------------------------------------------------------------------
def team_win_rate(s: Session) -> float:
    ids = [a.id for a in sales_people(s)]
    deals = list(
        s.scalars(select(Deal).where(Deal.owner_id.in_(ids), Deal.stage.in_(["won", "lost"])))
    )
    won = sum(1 for d in deals if d.stage == "won")
    return won / len(deals) if deals else 0.5


def rep_summary(s: Session, rep: Agent, rate: float, now: datetime) -> dict[str, Any]:
    reviews = list(
        s.scalars(
            select(CallReview).where(CallReview.agent_id == rep.id).order_by(CallReview.created_at)
        )
    )
    deals = list(s.scalars(select(Deal).where(Deal.owner_id == rep.id)))
    won = sum(1 for d in deals if d.stage == "won")
    lost = sum(1 for d in deals if d.stage == "lost")
    score = coaching.rep_score([(v.created_at, v.score) for v in reviews], won, lost, rate, now)
    crit: dict[str, list[int]] = {}
    for v in reviews[-10:]:
        for c in v.criteria:
            if c.get("score") is not None:
                crit.setdefault(c["key"], []).append(c["score"])
    avg = {k: round(sum(x) / len(x), 1) for k, x in crit.items()}
    judged = [(k, v) for k, v in avg.items() if k != "talk_ratio"]  # the 4 skills that matter most
    top = max(judged, key=lambda kv: kv[1], default=None)
    low = min(judged, key=lambda kv: kv[1], default=None)
    return {
        "id": rep.id,
        "name": rep.name,
        "role": rep.role,
        "email": rep.email,
        **score,
        "trend": [v.score for v in reviews[-10:]],
        "last_review_at": iso(reviews[-1].created_at) if reviews else None,
        "reviews_total": len(reviews),
        "open_deals": sum(1 for d in deals if d.stage not in {"won", "lost"}),
        "won_value": sum(d.value for d in deals if d.stage == "won"),
        "criteria_avg": avg,
        "best": coaching.LABELS[top[0]] if top else None,
        "weakest": coaching.LABELS[low[0]] if low else None,
    }


def review_row(s: Session, v: CallReview, lead: bool) -> dict[str, Any]:
    call = s.get(Call, v.call_id)
    company = s.get(Company, call.company_id) if call and call.company_id else None
    t = s.get(Ticket, v.ticket_id) if v.ticket_id else None
    return {
        "id": v.id,
        "created_at": iso(v.created_at),
        "score": v.score,
        "engine": v.engine,
        "scenario": CD.SCENARIO_LABEL.get(v.scenario, v.scenario),
        "company": {"id": company.id, "name": company.name} if company else None,
        "ticket": {"id": t.id, "number": t.number, "status": t.status} if t else None,
        "summary": v.summary,
        "manager_note": v.manager_note if lead else None,
    }


def _rep(s: Session, me: Agent, rid: int) -> Agent:
    rep = s.get(Agent, rid)
    if rep is None or rep.department_id != sales_dept(s).id:
        raise HTTPException(404, "Obchodník neexistuje")
    if rep.id != me.id and not is_lead(me, s):
        raise HTTPException(403, "Profil iného obchodníka vidí len vedúci obchodu a manažér.")
    return rep


@router.get("/rubric")
def rubric() -> dict[str, Any]:
    return {
        "criteria": [c.__dict__ for c in coaching.RUBRIC],
        "quality_share": coaching.QUALITY_SHARE,
        "prior_deals": coaching.PRIOR_DEALS,
        "coach_below": COACH_BELOW,
        "window_days": coaching.WINDOW.days,
        "ai": coaching.ai_enabled(),
    }


@router.get("/reps")
def reps(s: DB, me: Me) -> dict[str, Any]:
    now = clock.now()
    rate = team_win_rate(s)
    people = sales_people(s)
    lead = is_lead(me, s)
    if not lead:
        people = [a for a in people if a.id == me.id]
    rows = [rep_summary(s, a, rate, now) for a in people]
    rows.sort(key=lambda r: (r["score"] is None, -(r["score"] or 0)))
    return {
        "items": rows,
        "lead": lead,
        "team_win_rate": round(rate * 100),
        "me_is_sales": me.department_id == sales_dept(s).id,
    }


@router.get("/reps/{rid}")
def rep_profile(rid: int, s: DB, me: Me) -> dict[str, Any]:
    rep = _rep(s, me, rid)
    lead = is_lead(me, s)
    now = clock.now()
    summary = rep_summary(s, rep, team_win_rate(s), now)
    reviews = list(
        s.scalars(
            select(CallReview)
            .where(CallReview.agent_id == rep.id)
            .order_by(CallReview.created_at.desc())
        )
    )
    strengths: dict[str, int] = {}
    improvements: dict[str, int] = {}
    for v in reviews[:10]:
        for c in v.criteria:
            if c.get("score") is None:
                continue
            if c["score"] >= 4:
                strengths[c["label"]] = strengths.get(c["label"], 0) + 1
            elif c["score"] <= 2:
                improvements[c["label"]] = improvements.get(c["label"], 0) + 1
    return {
        **summary,
        "lead": lead,
        "strengths": sorted(strengths.items(), key=lambda kv: -kv[1])[:3],
        "improvements": sorted(improvements.items(), key=lambda kv: -kv[1])[:3],
        "reviews": [review_row(s, v, lead) for v in reviews],
    }


@router.get("/reviews/{vid}")
def review_detail(vid: int, s: DB, me: Me) -> dict[str, Any]:
    v = s.get(CallReview, vid)
    if v is None:
        raise HTTPException(404, "Hodnotenie neexistuje")
    rep = _rep(s, me, v.agent_id)
    lead = is_lead(me, s)
    call = s.get(Call, v.call_id)
    assert call is not None
    contact = s.get(Contact, call.contact_id) if call.contact_id else None
    return {
        **review_row(s, v, lead),
        "rep": {"id": rep.id, "name": rep.name},
        "criteria": v.criteria,
        "strengths": v.strengths,
        "improvements": v.improvements,
        "call": {
            "id": call.id,
            "phone": call.phone,
            "started_at": iso(call.started_at),
            "duration_s": call.duration_s,
            "contact": contact.name if contact else None,
        },
        "transcript": coaching.parse(call.transcript or ""),
    }


class SimulateIn(BaseModel):
    agent_id: int | None = None


@router.post("/simulate")
def simulate(body: SimulateIn, s: DB, me: Me) -> dict[str, Any]:
    """Pretend a sales call just ended: create the call, review it, send the feedback ticket."""
    dept = sales_dept(s)
    if body.agent_id and body.agent_id != me.id:
        if not is_lead(me, s):
            raise HTTPException(403, "Hovor za iného obchodníka môže spustiť len vedúci.")
        rep = s.get(Agent, body.agent_id)
    else:
        rep = me
    if rep is None or rep.department_id != dept.id:
        raise HTTPException(422, "Obchodný hovor môže mať len človek z Obchodného centra.")
    now = clock.now()
    r = random.Random(now.timestamp())
    call, sc = make_call(s, r, rep, now - timedelta(minutes=1))
    v = record_review(s, call, sc, at=now)
    audit(s, me, "call.reviewed", "call", call.id, f"Hovor {rep.name} ohodnotený na {v.score}/100")
    s.commit()
    return {"review_id": v.id, "ticket_id": v.ticket_id, "score": v.score, "engine": v.engine}


def seed_reviews(s: Session, r: random.Random, now: datetime, per_rep: int = 8) -> None:
    """Demo history: a few reviewed calls per sales person over the last 60 days."""
    for rep in sales_people(s):
        idx, _profile = profile_for(s, rep)
        times = sorted(now - timedelta(days=r.uniform(1, 60)) for _ in range(per_rep))
        for k, at in enumerate(times):
            at = at.replace(hour=r.randint(8, 15), minute=r.choice([0, 10, 20, 30, 40, 50]))
            while at.weekday() >= 5:
                at -= timedelta(days=1)
            boost = 0.5 * k / max(1, per_rep - 1) if idx == CD.IMPROVING else 0.0
            call, sc = make_call(s, r, rep, at, boost=boost)
            record_review(
                s,
                call,
                sc,
                at=at + timedelta(minutes=2),
                use_ai=False,
                resolved=at < now - timedelta(days=4),
            )
