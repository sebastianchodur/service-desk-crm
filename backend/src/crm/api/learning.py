"""P10 Learning API: learning paths over the knowledge base, quizzes, review and the ask bot.

Flow: a supervisor gives a person a learning path (a new hire gets one from the onboarding
task of P9) -> the person reads each article and answers its questions -> wrong answers come
back on day 1, 3 and 7 (Leitner boxes) -> any time they can ask the bot, which answers only
from the knowledge base with the article named, or says it does not know -> questions it
could not answer are knowledge gaps the supervisor sees next to the most missed questions.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from crm import clock, learning, webhooks
from crm import learning_data as LD
from crm.api.core import DB, ROLE_RANK, Me, audit, iso, require, visible_departments
from crm.models import (
    Agent,
    Article,
    AskLog,
    CardState,
    Department,
    LearningAssignment,
    QuizQuestion,
)

router = APIRouter(prefix="/api/learning", tags=["learning"])


# ---- paths -------------------------------------------------------------------------------
def path_articles(s: Session, key: str) -> list[Article]:
    """The shared basics first, then the department's published articles."""
    dept = s.scalars(select(Department).where(Department.code == key)).first()
    if dept is None:
        raise HTTPException(404, "Neznáma cesta")
    published = list(
        s.scalars(select(Article).where(Article.status == "published").order_by(Article.id))
    )
    shared = [a for t in LD.SHARED for a in published if a.title == t]
    own = [a for a in published if a.department_id == dept.id and a not in shared]
    return shared + own


def questions_by_article(s: Session, ids: list[int]) -> dict[int, list[QuizQuestion]]:
    out: dict[int, list[QuizQuestion]] = {i: [] for i in ids}
    if ids:
        for q in s.scalars(
            select(QuizQuestion).where(QuizQuestion.article_id.in_(ids)).order_by(QuizQuestion.id)
        ):
            out[q.article_id].append(q)
    return out


def cards_of(s: Session, agent_id: int) -> dict[int, CardState]:
    return {
        c.question_id: c for c in s.scalars(select(CardState).where(CardState.agent_id == agent_id))
    }


def path_progress(s: Session, agent_id: int, key: str) -> dict[str, Any]:
    arts = path_articles(s, key)
    qs = questions_by_article(s, [a.id for a in arts])
    cards = cards_of(s, agent_id)
    lessons: list[dict[str, Any]] = []
    for a in arts:
        own = qs[a.id]
        right = [q for q in own if q.id in cards and cards[q.id].right > 0]
        lessons.append(
            {
                "article_id": a.id,
                "title": a.title,
                "category": a.category,
                "questions": len(own),
                "right": len(right),
                "done": bool(own) and len(right) == len(own),
                "started": any(q.id in cards for q in own),
            }
        )
    done = sum(lesson["done"] for lesson in lessons)
    total_q = sum(len(v) for v in qs.values())
    learned = sum(
        1
        for v in qs.values()
        for q in v
        if q.id in cards and cards[q.id].box >= learning.LEARNED_BOX
    )
    return {
        "key": key,
        "name": LD.PATH_NAMES.get(key, key),
        "lessons": lessons,
        "done": done,
        "total": len(lessons),
        "percent": round(100 * done / len(lessons)) if lessons else 0,
        "learned": learned,
        "questions": total_q,
    }


def refresh_completion(s: Session, agent_id: int, now: datetime) -> None:
    for a in s.scalars(
        select(LearningAssignment).where(
            LearningAssignment.agent_id == agent_id, LearningAssignment.completed_at.is_(None)
        )
    ):
        if path_progress(s, agent_id, a.path_key)["percent"] == 100:
            a.completed_at = now


def due_cards(s: Session, agent_id: int, now: datetime) -> list[CardState]:
    return list(
        s.scalars(
            select(CardState)
            .where(CardState.agent_id == agent_id, CardState.due_at <= now)
            .order_by(CardState.box, CardState.due_at)
        )
    )


def assignment_row(s: Session, a: LearningAssignment, now: datetime) -> dict[str, Any]:
    p = path_progress(s, a.agent_id, a.path_key)
    by = s.get(Agent, a.assigned_by_id) if a.assigned_by_id else None
    return {
        "id": a.id,
        **{k: p[k] for k in ("key", "name", "done", "total", "percent", "learned", "questions")},
        "assigned_by": by.name if by else None,
        "assigned_at": iso(a.assigned_at),
        "due_at": iso(a.due_at),
        "completed_at": iso(a.completed_at),
        "overdue": a.completed_at is None and a.due_at < now,
    }


@router.get("/me")
def me_view(s: DB, me: Me) -> dict[str, Any]:
    now = clock.now()
    rows = s.scalars(
        select(LearningAssignment)
        .where(LearningAssignment.agent_id == me.id)
        .order_by(LearningAssignment.assigned_at)
    )
    asks = s.scalars(
        select(AskLog).where(AskLog.agent_id == me.id).order_by(AskLog.created_at.desc()).limit(5)
    )
    dept = s.get(Department, me.department_id)
    return {
        "assignments": [assignment_row(s, a, now) for a in rows],
        "due": len(due_cards(s, me.id, now)),
        "own_path": dept.code if dept else None,
        "paths": [{"key": k, "name": v} for k, v in LD.PATH_NAMES.items()],
        "recent": [ask_row(a) for a in asks],
        "lead": ROLE_RANK[me.role] >= ROLE_RANK["supervisor"],
        "ai": learning.ai_enabled(),
    }


@router.get("/paths/{key}")
def path_view(key: str, s: DB, me: Me) -> dict[str, Any]:
    return path_progress(s, me.id, key)


@router.get("/lessons/{aid}")
def lesson(aid: int, s: DB, me: Me) -> dict[str, Any]:
    a = s.get(Article, aid)
    if a is None or a.status != "published":
        raise HTTPException(404, "Článok neexistuje")
    qs = questions_by_article(s, [a.id])[a.id]
    cards = cards_of(s, me.id)
    dept = s.get(Department, a.department_id)
    return {
        "article": {
            "id": a.id,
            "title": a.title,
            "category": a.category,
            "body": a.body,
            "department": dept.name if dept else "",
        },
        "questions": [
            {
                "id": q.id,
                "question": q.question,
                "options": q.options,
                "source": q.source,
                "box": cards[q.id].box if q.id in cards else 0,
                "answered_right": q.id in cards and cards[q.id].right > 0,
            }
            for q in qs
        ],
        "can_draft": ROLE_RANK[me.role] >= ROLE_RANK["supervisor"] and learning.ai_enabled(),
    }


class AnswerIn(BaseModel):
    question_id: int
    choice: int


def support_sentence(body: str, right: str) -> str:
    """The sentence of the article that holds the right answer, to show why."""
    want = set(learning.terms(right))
    sents = learning.sentences(body)
    return max(sents, key=lambda t: len(want & set(learning.terms(t))), default=body)


def record_answer(
    s: Session, agent_id: int, q: QuizQuestion, right: bool, now: datetime
) -> CardState:
    card = s.scalars(
        select(CardState).where(CardState.agent_id == agent_id, CardState.question_id == q.id)
    ).first()
    if card is None:
        card = CardState(
            agent_id=agent_id, question_id=q.id, box=1, due_at=now, right=0, wrong=0, last_at=now
        )
        s.add(card)
        box = 0  # a first right answer goes to box 1, not 2
    else:
        box = card.box
    card.box, card.due_at = learning.next_review(box, right, now)
    card.last_at = now
    if right:
        card.right += 1
    else:
        card.wrong += 1
    return card


@router.post("/answer")
def answer(data: AnswerIn, s: DB, me: Me) -> dict[str, Any]:
    q = s.get(QuizQuestion, data.question_id)
    if q is None:
        raise HTTPException(404, "Otázka neexistuje")
    if not 0 <= data.choice < len(q.options):
        raise HTTPException(422, "Neplatná odpoveď")
    now = clock.now()
    right = data.choice == q.correct
    card = record_answer(s, me.id, q, right, now)
    s.flush()
    refresh_completion(s, me.id, now)
    art = s.get(Article, q.article_id)
    s.commit()
    return {
        "right": right,
        "correct": q.correct,
        "correct_text": q.options[q.correct],
        "why": support_sentence(art.body, q.options[q.correct]) if art else "",
        "box": card.box,
        "next_at": iso(card.due_at),
    }


@router.get("/review")
def review(s: DB, me: Me) -> dict[str, Any]:
    now = clock.now()
    cards = due_cards(s, me.id, now)[:10]
    out = []
    for c in cards:
        q = s.get(QuizQuestion, c.question_id)
        a = s.get(Article, q.article_id) if q else None
        if q and a:
            out.append(
                {
                    "id": q.id,
                    "question": q.question,
                    "options": q.options,
                    "box": c.box,
                    "article": {"id": a.id, "title": a.title},
                }
            )
    return {"items": out, "due": len(due_cards(s, me.id, now))}


# ---- ask the bot -------------------------------------------------------------------------
def kb_index(s: Session) -> learning.Index:
    arts = s.scalars(select(Article).where(Article.status == "published").order_by(Article.id))
    return learning.Index([learning.Doc(a.id, a.title, a.body) for a in arts])


def ask_row(a: AskLog) -> dict[str, Any]:
    return {
        "id": a.id,
        "question": a.question,
        "answer": a.answer,
        "answered": a.answered,
        "engine": a.engine,
        "helpful": a.helpful,
        "resolved": a.resolved,
        "article_ids": a.article_ids,
        "created_at": iso(a.created_at),
    }


class AskIn(BaseModel):
    question: str = Field(min_length=5, max_length=400)


def ask_bot(
    s: Session, agent: Agent, question: str, at: datetime, *, use_ai: bool | None = None
) -> tuple[AskLog, learning.Answer]:
    ans = learning.answer(kb_index(s), question.strip(), use_ai=use_ai)
    log = AskLog(
        agent_id=agent.id,
        question=question.strip(),
        answer=ans.text,
        article_ids=[src["id"] for src in ans.sources],
        answered=ans.answered,
        engine=ans.engine,
        created_at=at,
    )
    s.add(log)
    s.flush()
    if not ans.answered:
        webhooks.emit(
            s, "knowledge.gap", {"ask_id": log.id, "question": log.question, "asked_by": agent.name}
        )
    return log, ans


@router.post("/ask")
def ask(data: AskIn, s: DB, me: Me) -> dict[str, Any]:
    log, ans = ask_bot(s, me, data.question, clock.now())
    s.commit()
    return {**ask_row(log), "sources": ans.sources}


class FeedbackIn(BaseModel):
    helpful: bool


@router.post("/asks/{aid}/feedback")
def ask_feedback(aid: int, data: FeedbackIn, s: DB, me: Me) -> dict[str, Any]:
    a = s.get(AskLog, aid)
    if a is None or a.agent_id != me.id:
        raise HTTPException(404, "Otázka neexistuje")
    a.helpful = data.helpful
    s.commit()
    return {"ok": True}


# ---- supervisor view ---------------------------------------------------------------------
def team_agents(s: Session, me: Agent) -> list[Agent]:
    depts = visible_departments(me)
    q = select(Agent).where(Agent.active.is_(True)).order_by(Agent.name)
    if depts is not None:
        q = q.where(Agent.department_id.in_(depts))
    return list(s.scalars(q))


@router.get("/team")
def team(s: DB, me: Me) -> dict[str, Any]:
    require(me, "supervisor")
    now = clock.now()
    agents = team_agents(s, me)
    ids = [a.id for a in agents]
    names = {a.id: a.name for a in agents}
    rows = []
    for a in s.scalars(
        select(LearningAssignment)
        .where(LearningAssignment.agent_id.in_(ids))
        .order_by(LearningAssignment.assigned_at.desc())
    ):
        cards = list(s.scalars(select(CardState).where(CardState.agent_id == a.agent_id)))
        r, w = sum(c.right for c in cards), sum(c.wrong for c in cards)
        rows.append(
            {
                **assignment_row(s, a, now),
                "agent": {"id": a.agent_id, "name": names[a.agent_id]},
                "accuracy": round(100 * r / (r + w)) if r + w else None,
                "due": sum(1 for c in cards if c.due_at <= now),
                "last_at": iso(max((c.last_at for c in cards), default=None)),
            }
        )
    # questions people get wrong most often: the article may be unclear
    stats: dict[int, list[int]] = {}
    for c in s.scalars(select(CardState).where(CardState.agent_id.in_(ids))):
        st = stats.setdefault(c.question_id, [0, 0, 0])
        st[0] += c.right
        st[1] += c.wrong
        st[2] += 1
    missed: list[dict[str, Any]] = []
    for qid, (r, w, people) in stats.items():
        if r + w >= 4 and w:
            q = s.get(QuizQuestion, qid)
            art = s.get(Article, q.article_id) if q else None
            if q and art:
                missed.append(
                    {
                        "question_id": qid,
                        "question": q.question,
                        "article": {"id": art.id, "title": art.title},
                        "wrong_pct": round(100 * w / (r + w)),
                        "people": people,
                    }
                )
    missed.sort(key=lambda m: (-m["wrong_pct"], -m["people"]))
    gaps = s.scalars(
        select(AskLog)
        .where(AskLog.agent_id.in_(ids), AskLog.answered.is_(False), AskLog.resolved.is_(False))
        .order_by(AskLog.created_at.desc())
    )
    unhelpful = s.scalars(
        select(AskLog)
        .where(AskLog.agent_id.in_(ids), AskLog.helpful.is_(False))
        .order_by(AskLog.created_at.desc())
        .limit(10)
    )
    return {
        "assignments": rows,
        "missed": missed[:8],
        "gaps": [{**ask_row(g), "agent": names.get(g.agent_id)} for g in gaps],
        "unhelpful": [{**ask_row(g), "agent": names.get(g.agent_id)} for g in unhelpful],
        "agents": [{"id": a.id, "name": a.name} for a in agents],
        "paths": [{"key": k, "name": v} for k, v in LD.PATH_NAMES.items()],
    }


class AssignIn(BaseModel):
    agent_id: int
    path_key: str
    days: int = Field(default=14, ge=1, le=90)


@router.post("/assign")
def assign(data: AssignIn, s: DB, me: Me) -> dict[str, Any]:
    require(me, "supervisor")
    agent = s.get(Agent, data.agent_id)
    if agent is None or agent.id not in {a.id for a in team_agents(s, me)}:
        raise HTTPException(403, "Tento človek nie je vo vašom oddelení.")
    if data.path_key not in LD.PATH_NAMES:
        raise HTTPException(422, "Neznáma cesta")
    open_one = s.scalars(
        select(LearningAssignment).where(
            LearningAssignment.agent_id == agent.id,
            LearningAssignment.path_key == data.path_key,
            LearningAssignment.completed_at.is_(None),
        )
    ).first()
    if open_one:
        raise HTTPException(409, "Táto cesta je už pridelená a nedokončená.")
    now = clock.now()
    a = LearningAssignment(
        agent_id=agent.id,
        path_key=data.path_key,
        assigned_by_id=me.id,
        assigned_at=now,
        due_at=now + timedelta(days=data.days),
    )
    s.add(a)
    s.flush()
    refresh_completion(s, agent.id, now)
    audit(
        s,
        me,
        "learning.assigned",
        "agent",
        agent.id,
        f"{me.name} pridelil(a) zaškolenie {LD.PATH_NAMES[data.path_key]}",
    )
    s.commit()
    return {"id": a.id}


@router.post("/asks/{aid}/resolve")
def resolve_gap(aid: int, s: DB, me: Me) -> dict[str, Any]:
    require(me, "supervisor")
    a = s.get(AskLog, aid)
    if a is None or a.agent_id not in {x.id for x in team_agents(s, me)}:
        raise HTTPException(404, "Otázka neexistuje")
    a.resolved = True
    audit(s, me, "learning.gap_resolved", "ask", a.id, f"Medzera vyriešená: {a.question[:80]}")
    s.commit()
    return {"ok": True}


@router.post("/lessons/{aid}/draft")
def draft(aid: int, s: DB, me: Me) -> dict[str, Any]:
    """Claude drafts two more questions for an article. Off without a key."""
    require(me, "supervisor")
    if not learning.ai_enabled():
        raise HTTPException(422, "Návrh otázok potrebuje Claude (CRM_AI_ENABLED=1 a kľúč).")
    a = s.get(Article, aid)
    if a is None:
        raise HTTPException(404, "Článok neexistuje")
    try:
        drafts = learning.draft_questions(a.title, a.body)
    except Exception as e:
        raise HTTPException(502, f"Claude teraz neodpovedá: {e}") from e
    now = clock.now()
    r = random.Random(now.timestamp())
    for d in drafts:
        add_question(s, a.id, d.question, d.right, list(d.wrong), r, now, source="claude")
    audit(s, me, "learning.drafted", "article", a.id, f"Claude navrhol {len(drafts)} otázky")
    s.commit()
    return {"added": len(drafts)}


def add_question(
    s: Session,
    article_id: int,
    question: str,
    right: str,
    wrong: list[str],
    r: random.Random,
    at: datetime,
    source: str = "manual",
) -> QuizQuestion:
    options = [right, *wrong]
    r.shuffle(options)
    q = QuizQuestion(
        article_id=article_id,
        question=question,
        options=options,
        correct=options.index(right),
        source=source,
        created_at=at,
    )
    s.add(q)
    return q


# ---- demo data -----------------------------------------------------------------------------
SEED_ASKS = [
    "Čo znamená chyba E05 na kávovare?",
    "Koľko trvá výmena tesnenia na umývačke Hydra?",
    "Kedy schvaľuje dobropis vedúca fakturácie?",
    "Ako dlho môže pokladnica fungovať bez internetu?",
    "Aký zásah má zákazník so zmluvou Business?",
    "Ako overiť volajúceho pri zabudnutom hesle do portálu?",
    "Ako sa vypína konvektomat na noc?",
    "Môžem dať zákazníkovi zľavu za meškanie technika?",
    "Kde nájdem servisný manuál k fritéze?",
    "Koľko stojí výjazd technika mimo Bratislavy?",
    "Aký je postup pri úraze technika u zákazníka?",
    "Do kedy si kuriér vyzdvihne vrátený diel?",
]


def seed_learning(s: Session, r: random.Random, now: datetime) -> None:
    """Quiz questions for every article, paths for a few people per department, simulated
    answers over the last weeks, and questions asked to the bot. Rules only."""
    by_title = {a.title: a for a in s.scalars(select(Article))}
    for q in LD.QUESTIONS:
        art = by_title.get(q.article)
        if art:
            add_question(s, art.id, q.question, q.right, list(q.wrong), r, now - timedelta(days=60))
    s.flush()
    for dept in s.scalars(select(Department).order_by(Department.id)):
        people = list(
            s.scalars(
                select(Agent)
                .where(Agent.department_id == dept.id, Agent.role == "agent")
                .order_by(Agent.id)
            )
        )
        lead = s.scalars(
            select(Agent)
            .where(Agent.department_id == dept.id, Agent.role.in_(["supervisor", "manager"]))
            .order_by(Agent.id)
        ).first()
        for i, agent in enumerate(people[-3:]):
            start = now - timedelta(days=r.randint(8, 30), hours=r.randint(0, 6))
            s.add(
                LearningAssignment(
                    agent_id=agent.id,
                    path_key=dept.code,
                    assigned_by_id=lead.id if lead else None,
                    assigned_at=start,
                    due_at=start + timedelta(days=14),
                )
            )
            skill = [0.9, 0.75, 0.6][i % 3]
            reach = [1.0, 0.7, 0.35][i % 3]  # how far along the path they got
            simulate(s, r, agent.id, path_articles(s, dept.code), start, now, skill, reach)
        s.flush()
        for agent in people[-3:]:
            refresh_completion(s, agent.id, now)
    agents = list(s.scalars(select(Agent).where(Agent.role == "agent")))
    for text in SEED_ASKS:
        for _ in range(r.randint(1, 2)):
            who = r.choice(agents)
            ask_bot(
                s,
                who,
                text,
                (now - timedelta(days=r.randint(1, 20))).replace(
                    hour=r.randint(7, 17), minute=r.randint(0, 59)
                ),
                use_ai=False,
            )


def simulate(
    s: Session,
    r: random.Random,
    agent_id: int,
    arts: list[Article],
    start: datetime,
    now: datetime,
    skill: float,
    reach: float,
) -> None:
    qs = questions_by_article(s, [a.id for a in arts])
    t = start
    for a in arts[: max(1, round(len(arts) * reach))]:
        t += timedelta(hours=r.uniform(4, 30))
        if t >= now:
            return
        for q in qs[a.id]:
            at = t.replace(hour=r.randint(8, 16), minute=r.randint(0, 59))
            right = r.random() < skill
            card = record_answer(s, agent_id, q, right, min(at, now))
            # reviews that already came due
            while card.due_at < now and r.random() < 0.8:
                card = record_answer(
                    s,
                    agent_id,
                    q,
                    r.random() < min(0.97, skill + 0.1),
                    min(now, card.due_at + timedelta(hours=r.uniform(1, 9))),
                )
        s.flush()
