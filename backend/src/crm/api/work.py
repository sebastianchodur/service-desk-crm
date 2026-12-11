"""Sales pipeline, tasks and calendar, knowledge base, saved views."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select

from crm import clock
from crm.api.core import DB, Lookup, Me, audit, iso
from crm.models import Article, Deal, SavedView, Task
from crm.seed import STAGE_PROB, STAGES

router = APIRouter(prefix="/api", tags=["work"])


# ---- deals -------------------------------------------------------------------------------
def deal_row(d: Deal, lk: Lookup) -> dict[str, Any]:
    return {
        "id": d.id,
        "title": d.title,
        "company": lk.company(d.company_id),
        "contact": lk.contact(d.contact_id),
        "owner": lk.agent(d.owner_id),
        "stage": d.stage,
        "value": d.value,
        "probability": d.probability,
        "source": d.source,
        "expected_close": iso(d.expected_close),
        "lost_reason": d.lost_reason,
        "created_at": iso(d.created_at),
        "updated_at": iso(d.updated_at),
    }


@router.get("/deals")
def list_deals(
    s: DB,
    me: Me,
    owner_id: str | None = None,
    q: str | None = None,
    source: str | None = None,
    min_value: float = 0,
    closing: str | None = None,
) -> dict[str, Any]:
    query = select(Deal).where(Deal.value >= min_value)
    if owner_id == "me":
        query = query.where(Deal.owner_id == me.id)
    elif owner_id:
        query = query.where(Deal.owner_id == int(owner_id))
    if source:
        query = query.where(Deal.source == source)
    if q:
        query = query.where(Deal.title.ilike(f"%{q}%"))
    now = clock.now()
    if closing == "month":
        query = query.where(Deal.expected_close < now + timedelta(days=30))
    elif closing == "overdue":
        query = query.where(Deal.expected_close < now, Deal.stage.not_in(["won", "lost"]))
    rows = list(s.scalars(query.order_by(Deal.updated_at.desc())))
    lk = Lookup(s)
    totals = {st: {"count": 0, "value": 0.0, "weighted": 0.0} for st in STAGES}
    for d in rows:
        totals[d.stage]["count"] += 1
        totals[d.stage]["value"] += d.value
        totals[d.stage]["weighted"] += d.value * d.probability / 100
    return {"items": [deal_row(d, lk) for d in rows], "stages": STAGES, "totals": totals}


class DealIn(BaseModel):
    title: str = Field(min_length=3)
    company_id: int
    contact_id: int | None = None
    owner_id: int | None = None
    value: float = Field(ge=0)
    stage: str = "lead"
    source: str = "telefonát"
    expected_close: str | None = None


@router.post("/deals")
def create_deal(data: DealIn, s: DB, me: Me) -> dict[str, Any]:
    now = clock.now()
    if data.stage not in STAGES:
        raise HTTPException(422, "Neznáma fáza")
    d = Deal(
        title=data.title,
        company_id=data.company_id,
        contact_id=data.contact_id,
        owner_id=data.owner_id or me.id,
        stage=data.stage,
        value=data.value,
        probability=STAGE_PROB[data.stage],
        source=data.source,
        expected_close=datetime.fromisoformat(data.expected_close)
        if data.expected_close
        else now + timedelta(days=30),
        created_at=now,
        updated_at=now,
    )
    s.add(d)
    s.flush()
    audit(s, me, "deal.created", "deal", d.id, f"Obchod {d.title} založený")
    s.commit()
    return deal_row(d, Lookup(s))


class DealPatch(BaseModel):
    stage: str | None = None
    value: float | None = None
    probability: int | None = None
    owner_id: int | None = None
    expected_close: str | None = None
    lost_reason: str | None = None


@router.patch("/deals/{did}")
def patch_deal(did: int, ch: DealPatch, s: DB, me: Me) -> dict[str, Any]:
    d = s.get(Deal, did)
    if d is None:
        raise HTTPException(404, "Obchod neexistuje")
    if ch.stage and ch.stage != d.stage:
        if ch.stage not in STAGES:
            raise HTTPException(422, "Neznáma fáza")
        audit(s, me, "deal.stage", "deal", d.id, f"Obchod {d.title}, fáza {d.stage} → {ch.stage}")
        d.stage = ch.stage
        d.probability = STAGE_PROB[ch.stage]
        if ch.stage in {"won", "lost"}:
            d.expected_close = clock.now()
    if ch.value is not None:
        d.value = ch.value
    if ch.probability is not None:
        d.probability = max(0, min(100, ch.probability))
    if ch.owner_id is not None:
        d.owner_id = ch.owner_id
    if ch.expected_close:
        d.expected_close = datetime.fromisoformat(ch.expected_close)
    if ch.lost_reason is not None:
        d.lost_reason = ch.lost_reason
    d.updated_at = clock.now()
    s.commit()
    return deal_row(d, Lookup(s))


# ---- tasks -------------------------------------------------------------------------------
def task_row(t: Task, lk: Lookup, now: datetime) -> dict[str, Any]:
    return {
        "id": t.id,
        "title": t.title,
        "kind": t.kind,
        "due_at": iso(t.due_at),
        "duration_min": t.duration_min,
        "done": t.done,
        "priority": t.priority,
        "assignee": lk.agent(t.assignee_id),
        "company": lk.company(t.company_id),
        "contact": lk.contact(t.contact_id),
        "ticket_id": t.ticket_id,
        "deal_id": t.deal_id,
        "overdue": not t.done and t.due_at < now,
    }


@router.get("/tasks")
def list_tasks(
    s: DB,
    me: Me,
    assignee: str = "me",
    date_from: str | None = None,
    date_to: str | None = None,
    done: bool | None = None,
    kind: str | None = None,
) -> dict[str, Any]:
    query = select(Task).order_by(Task.due_at)
    if assignee == "me":
        query = query.where(Task.assignee_id == me.id)
    elif assignee == "team" and me.team_id:
        from crm.models import Agent

        query = query.where(
            Task.assignee_id.in_(select(Agent.id).where(Agent.team_id == me.team_id))
        )
    elif assignee not in {"all", "team"}:
        query = query.where(Task.assignee_id == int(assignee))
    if date_from:
        query = query.where(Task.due_at >= datetime.fromisoformat(date_from))
    if date_to:
        query = query.where(Task.due_at < datetime.fromisoformat(date_to) + timedelta(days=1))
    if done is not None:
        query = query.where(Task.done.is_(done))
    if kind:
        query = query.where(Task.kind == kind)
    now = clock.now()
    lk = Lookup(s)
    return {"items": [task_row(t, lk, now) for t in s.scalars(query)]}


class TaskIn(BaseModel):
    title: str = Field(min_length=2)
    kind: str = "todo"
    due_at: str
    duration_min: int = 30
    priority: str = "normal"
    assignee_id: int | None = None
    company_id: int | None = None
    contact_id: int | None = None
    ticket_id: int | None = None
    deal_id: int | None = None


@router.post("/tasks")
def create_task(data: TaskIn, s: DB, me: Me) -> dict[str, Any]:
    now = clock.now()
    t = Task(
        **{
            **data.model_dump(),
            "due_at": datetime.fromisoformat(data.due_at),
            "assignee_id": data.assignee_id or me.id,
        },
        created_at=now,
    )
    s.add(t)
    s.flush()
    audit(s, me, "task.created", "task", t.id, f"Úloha „{t.title}“")
    s.commit()
    return task_row(t, Lookup(s), now)


class TaskPatch(BaseModel):
    done: bool | None = None
    due_at: str | None = None
    assignee_id: int | None = None


@router.patch("/tasks/{tid}")
def patch_task(tid: int, ch: TaskPatch, s: DB, me: Me) -> dict[str, Any]:
    t = s.get(Task, tid)
    if t is None:
        raise HTTPException(404, "Úloha neexistuje")
    if ch.done is not None:
        t.done = ch.done
        if ch.done:
            audit(s, me, "task.done", "task", t.id, f"Úloha „{t.title}“ splnená")
    if ch.due_at:
        t.due_at = datetime.fromisoformat(ch.due_at)
    if ch.assignee_id:
        t.assignee_id = ch.assignee_id
    s.commit()
    return task_row(t, Lookup(s), clock.now())


# ---- knowledge base ----------------------------------------------------------------------
def article_row(a: Article, lk: Lookup, body: bool = False) -> dict[str, Any]:
    row = {
        "id": a.id,
        "title": a.title,
        "category": a.category,
        "department_id": a.department_id,
        "status": a.status,
        "visibility": a.visibility,
        "author": lk.agent(a.author_id),
        "views": a.views,
        "helpful": a.helpful,
        "not_helpful": a.not_helpful,
        "updated_at": iso(a.updated_at),
        "excerpt": a.body[:160],
    }
    if body:
        row["body"] = a.body
    return row


@router.get("/articles")
def list_articles(
    s: DB,
    me: Me,
    q: str | None = None,
    category: str | None = None,
    department_id: int | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    query = select(Article).order_by(Article.views.desc())
    if q:
        query = query.where(or_(Article.title.ilike(f"%{q}%"), Article.body.ilike(f"%{q}%")))
    if category:
        query = query.where(Article.category == category)
    if department_id:
        query = query.where(Article.department_id == department_id)
    if status:
        query = query.where(Article.status == status)
    lk = Lookup(s)
    rows = list(s.scalars(query))
    cats = sorted({a.category for a in s.scalars(select(Article))})
    return {"items": [article_row(a, lk) for a in rows], "categories": cats}


@router.get("/articles/{aid}")
def get_article(aid: int, s: DB, me: Me) -> dict[str, Any]:
    a = s.get(Article, aid)
    if a is None:
        raise HTTPException(404, "Článok neexistuje")
    a.views += 1
    s.commit()
    return article_row(a, Lookup(s), body=True)


@router.post("/articles/{aid}/feedback")
def article_feedback(aid: int, s: DB, me: Me, helpful: bool = True) -> dict[str, Any]:
    a = s.get(Article, aid)
    if a is None:
        raise HTTPException(404, "Článok neexistuje")
    if helpful:
        a.helpful += 1
    else:
        a.not_helpful += 1
    s.commit()
    return article_row(a, Lookup(s), body=True)


class ArticleIn(BaseModel):
    title: str = Field(min_length=3)
    category: str
    department_id: int
    body: str = Field(min_length=3)
    status: str = "draft"
    visibility: str = "internal"


@router.post("/articles")
def create_article(data: ArticleIn, s: DB, me: Me) -> dict[str, Any]:
    a = Article(**data.model_dump(), author_id=me.id, updated_at=clock.now())
    s.add(a)
    s.flush()
    audit(s, me, "article.created", "article", a.id, f"Článok „{a.title}“")
    s.commit()
    return article_row(a, Lookup(s), body=True)


@router.put("/articles/{aid}")
def update_article(aid: int, data: ArticleIn, s: DB, me: Me) -> dict[str, Any]:
    a = s.get(Article, aid)
    if a is None:
        raise HTTPException(404, "Článok neexistuje")
    for k, v in data.model_dump().items():
        setattr(a, k, v)
    a.updated_at = clock.now()
    audit(s, me, "article.updated", "article", a.id, f"Článok „{a.title}“ upravený")
    s.commit()
    return article_row(a, Lookup(s), body=True)


# ---- saved views -------------------------------------------------------------------------
@router.get("/views")
def list_views(s: DB, me: Me) -> list[dict[str, Any]]:
    q = (
        select(SavedView)
        .where(or_(SavedView.owner_id.is_(None), SavedView.owner_id == me.id))
        .order_by(SavedView.id)
    )
    return [
        {"id": v.id, "name": v.name, "shared": v.owner_id is None, "filters": v.filters}
        for v in s.scalars(q)
    ]


class ViewIn(BaseModel):
    name: str = Field(min_length=2)
    filters: dict[str, Any]
    shared: bool = False


@router.post("/views")
def create_view(data: ViewIn, s: DB, me: Me) -> dict[str, Any]:
    v = SavedView(
        name=data.name,
        owner_id=None if data.shared else me.id,
        filters=data.filters,
        created_at=clock.now(),
    )
    s.add(v)
    s.flush()
    audit(s, me, "view.created", "view", v.id, f"Uložený pohľad „{v.name}“")
    s.commit()
    return {"id": v.id, "name": v.name, "shared": data.shared, "filters": v.filters}


@router.delete("/views/{vid}")
def delete_view(vid: int, s: DB, me: Me) -> dict[str, bool]:
    v = s.get(SavedView, vid)
    if v is None:
        raise HTTPException(404, "Pohľad neexistuje")
    if v.owner_id not in {None, me.id}:
        raise HTTPException(403, "Cudzí pohľad")
    s.delete(v)
    s.commit()
    return {"ok": True}
