"""P9 Hiring API: positions, candidates, CV screening, interview kits and scorecards.

Flow: a candidate applies -> the CV is anonymized and compared with the position's
criteria (Claude or rules) -> the candidate gets a confirmation e-mail -> a person moves the
candidate through the stages; every move is theirs, and rejecting needs a written reason ->
interviewers fill in scorecards with the same questions for everyone -> when someone is
hired, the hiring manager gets onboarding tasks.

Who sees what: managers and admins see every position; a supervisor sees the positions of
their own department; agents see none.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from crm import clock, hiring, webhooks
from crm import hiring_data as H
from crm.api.core import DB, ROLE_RANK, Me, audit, iso
from crm.models import Agent, AuditLog, Candidate, Department, Email, JobOpening, Scorecard, Task

router = APIRouter(prefix="/api/hiring", tags=["hiring"])

STAGES = ["new", "screened", "interview", "offer", "hired", "rejected"]
STAGE_LABEL = {
    "new": "Nový",
    "screened": "Preverený",
    "interview": "Pohovor",
    "offer": "Ponuka",
    "hired": "Prijatý",
    "rejected": "Zamietnutý",
}
ONBOARDING = [
    ("Pripraviť prístupy do CRM a e-mail", 0),
    ("Školenie BOZP a bezpečnosť práce", 1),
    ("Prvý týždeň s mentorom: zoznámenie s tímom a postupmi", 2),
    ("Prideliť zaškolenie oddelenia v sekcii Zaškolenie", 2),
    ("Rozhovor po prvom mesiaci", 30),
]


def job_def(job: JobOpening) -> H.Job:
    return H.JOB_BY_KEY[job.key]


def can_see(me: Agent, job: JobOpening) -> bool:
    return (
        ROLE_RANK[me.role] >= ROLE_RANK["manager"]
        or me.id == job.hiring_manager_id
        or (me.role == "supervisor" and me.department_id == job.department_id)
    )


def _job(s: Session, me: Agent, jid: int) -> JobOpening:
    job = s.get(JobOpening, jid)
    if job is None:
        raise HTTPException(404, "Pozícia neexistuje")
    if not can_see(me, job):
        raise HTTPException(403, "Táto pozícia nepatrí do vášho oddelenia.")
    return job


def _candidate(s: Session, me: Agent, cid: int) -> tuple[Candidate, JobOpening]:
    c = s.get(Candidate, cid)
    if c is None:
        raise HTTPException(404, "Uchádzač neexistuje")
    return c, _job(s, me, c.job_id)


def blind_label(c: Candidate) -> str:
    return f"Uchádzač {c.id:03d}"


# ---- e-mails to the candidate --------------------------------------------------------------
def send_mail(
    s: Session,
    job: JobOpening,
    c: Candidate,
    subject: str,
    body: str,
    at: datetime,
    me: Agent | None,
) -> Email:
    dept = s.get(Department, job.department_id)
    assert dept is not None
    e = Email(
        thread_key=f"cand-{c.id}",
        direction="out",
        folder="sent",
        mailbox_department_id=dept.id,
        from_addr=f"Kariéra Vektra Servis <{dept.mailbox}>",
        to_addr=f"{c.name} <{c.email}>",
        subject=subject,
        body=body,
        read=True,
        agent_id=me.id if me else None,
        created_at=at,
    )
    s.add(e)
    return e


def _first(name: str) -> str:
    return name.split()[0]


def mail_received(job: JobOpening) -> tuple[str, str]:
    return (
        f"Prijali sme váš životopis: {job.title}",
        f"Dobrý deň,\n\nďakujeme za záujem o pozíciu {job.title}. Váš životopis sme prijali. "
        "Prečíta ho človek z nášho tímu a do 10 pracovných dní sa vám ozveme, ako to ďalej bude.\n\n"
        "Pri prvom triedení nám pomáha program, ktorý porovná životopis s požiadavkami pozície. "
        "O každom ďalšom kroku však rozhoduje človek.\n\nS pozdravom\nVektra Servis s.r.o.",
    )


def mail_invite(job: JobOpening, c: Candidate, when: datetime) -> tuple[str, str]:
    return (
        f"Pozvánka na pohovor: {job.title}",
        f"Dobrý deň, {_first(c.name)},\n\nradi by sme vás pozvali na pohovor na pozíciu {job.title}. "
        f"Navrhujeme {when.day}. {when.month}. o {when:%H:%M} v našej kancelárii na Mlynských Nivách "
        "v Bratislave, pohovor potrvá asi 45 minút. Ak vám termín nevyhovuje, odpovedzte na tento e-mail.\n\n"
        "S pozdravom\nVektra Servis s.r.o.",
    )


def mail_rejected(job: JobOpening, c: Candidate) -> tuple[str, str]:
    return (
        f"Vaša prihláška: {job.title}",
        f"Dobrý deň, {_first(c.name)},\n\nďakujeme za čas, ktorý ste venovali prihláške na pozíciu {job.title}. "
        "Tentoraz sme sa rozhodli pokračovať s inými uchádzačmi. Ak chcete vedieť dôvod, odpovedzte na tento "
        "e-mail a radi vám ho napíšeme.\n\nS pozdravom\nVektra Servis s.r.o.",
    )


# ---- serializers ---------------------------------------------------------------------------
def candidate_row(c: Candidate, cards: list[Scorecard]) -> dict[str, Any]:
    recs = [k.recommendation for k in cards]
    ratings = [int(v) for k in cards for v in k.ratings.values() if v]
    return {
        "id": c.id,
        "name": c.name,
        "blind": blind_label(c),
        "stage": c.stage,
        "score": c.screen_score,
        "engine": c.screen_engine,
        "missing_musts": c.missing_musts,
        "source": c.source,
        "applied_at": iso(c.applied_at),
        "updated_at": iso(c.updated_at),
        "scorecards": len(cards),
        "interview_avg": round(sum(ratings) / len(ratings), 1) if ratings else None,
        "recommendations": recs,
    }


def _cards(s: Session, cids: list[int]) -> dict[int, list[Scorecard]]:
    out: dict[int, list[Scorecard]] = {i: [] for i in cids}
    if cids:
        for k in s.scalars(select(Scorecard).where(Scorecard.candidate_id.in_(cids))):
            out[k.candidate_id].append(k)
    return out


def job_row(s: Session, job: JobOpening) -> dict[str, Any]:
    counts = dict(
        s.execute(
            select(Candidate.stage, func.count())
            .where(Candidate.job_id == job.id)
            .group_by(Candidate.stage)
        ).all()
    )
    dept = s.get(Department, job.department_id)
    hm = s.get(Agent, job.hiring_manager_id)
    return {
        "id": job.id,
        "title": job.title,
        "department": dept.name if dept else "",
        "hiring_manager": {"id": hm.id, "name": hm.name} if hm else None,
        "location": job.location,
        "employment": job.employment,
        "salary": job.salary,
        "status": job.status,
        "created_at": iso(job.created_at),
        "counts": {st: counts.get(st, 0) for st in STAGES},
        "total": sum(counts.values()),
    }


@router.get("/jobs")
def jobs(s: DB, me: Me) -> dict[str, Any]:
    rows = [j for j in s.scalars(select(JobOpening).order_by(JobOpening.id)) if can_see(me, j)]
    return {
        "items": [job_row(s, j) for j in rows],
        "stages": [{"key": k, "label": STAGE_LABEL[k]} for k in STAGES],
        "ai": hiring.ai_enabled(),
    }


@router.get("/jobs/{jid}")
def job_detail(jid: int, s: DB, me: Me) -> dict[str, Any]:
    job = _job(s, me, jid)
    cands = list(
        s.scalars(
            select(Candidate)
            .where(Candidate.job_id == job.id)
            .order_by(Candidate.screen_score.desc())
        )
    )
    cards = _cards(s, [c.id for c in cands])
    return {
        **job_row(s, job),
        "description": job.description,
        "criteria": job.criteria,
        "candidates": [candidate_row(c, cards[c.id]) for c in cands],
        "stages": [{"key": k, "label": STAGE_LABEL[k]} for k in STAGES],
    }


@router.get("/candidates/{cid}")
def candidate_detail(cid: int, s: DB, me: Me) -> dict[str, Any]:
    c, job = _candidate(s, me, cid)
    jd = job_def(job)
    cards = _cards(s, [c.id])[c.id]
    card_rows = [
        {
            "id": k.id,
            "interviewer": {
                "id": k.interviewer_id,
                "name": (a.name if (a := s.get(Agent, k.interviewer_id)) else ""),
            },
            "ratings": k.ratings,
            "recommendation": k.recommendation,
            "notes": k.notes,
            "created_at": iso(k.created_at),
        }
        for k in sorted(cards, key=lambda k: k.created_at)
    ]
    emails = s.scalars(
        select(Email).where(Email.thread_key == f"cand-{c.id}").order_by(Email.created_at)
    )
    history = s.scalars(
        select(AuditLog)
        .where(AuditLog.entity == "candidate", AuditLog.entity_id == c.id)
        .order_by(AuditLog.at)
    )
    by = s.get(Agent, c.stage_by_id) if c.stage_by_id else None
    return {
        **candidate_row(c, cards),
        "email": c.email,
        "phone": c.phone,
        "job": {"id": job.id, "title": job.title, "criteria": job.criteria},
        "stage_reason": c.stage_reason,
        "stage_by": by.name if by else None,
        "cv": c.cv_text,
        "cv_blind": hiring.anonymize(c.cv_text, c.name),
        "screening": c.screen_criteria,
        "summary": c.screen_summary,
        "kit": hiring.interview_kit(jd, c.screen_criteria),
        "scorecards": card_rows,
        "scorecard_summary": hiring.summarize_scorecards(
            jd, [{"ratings": k.ratings, "recommendation": k.recommendation} for k in cards]
        ),
        "emails": [
            {
                "id": e.id,
                "subject": e.subject,
                "body": e.body,
                "created_at": iso(e.created_at),
                "transport": e.transport,
            }
            for e in emails
        ],
        "history": [{"at": iso(a.at), "summary": a.summary} for a in history],
        "stages": [{"key": k, "label": STAGE_LABEL[k]} for k in STAGES],
        "rating_labels": hiring.RATING_LABEL,
        "recommendation_labels": hiring.RECOMMENDATION,
    }


# ---- actions -------------------------------------------------------------------------------
class ApplyIn(BaseModel):
    name: str = Field(min_length=3, max_length=80)
    email: str = Field(min_length=5, max_length=120)
    phone: str = Field(default="", max_length=32)
    source: str = "web Vektra Servis"
    cv_text: str = Field(min_length=40)


def add_candidate(
    s: Session,
    job: JobOpening,
    data: ApplyIn,
    *,
    at: datetime,
    me: Agent | None,
    use_ai: bool | None = None,
) -> Candidate:
    r = hiring.screen(job_def(job), data.cv_text, name=data.name, use_ai=use_ai)
    c = Candidate(
        job_id=job.id,
        name=data.name.strip(),
        email=data.email.strip(),
        phone=data.phone.strip(),
        source=data.source,
        cv_text=data.cv_text,
        stage="new",
        screen_engine=r.engine,
        screen_score=r.score,
        screen_criteria=r.criteria,
        screen_summary=r.summary,
        missing_musts=r.missing_musts,
        applied_at=at,
        updated_at=at,
    )
    s.add(c)
    s.flush()
    subject, body = mail_received(job)
    send_mail(s, job, c, subject, body, at, None)
    s.add(
        AuditLog(
            at=at,
            actor_id=me.id if me else None,
            action="candidate.applied",
            entity="candidate",
            entity_id=c.id,
            summary=f"Prihláška cez {c.source}, zhoda {r.score}/100 ({'Claude' if r.engine == 'claude' else 'pravidlá'})",
        )
    )
    webhooks.emit(
        s,
        "candidate.applied",
        {
            "candidate_id": c.id,
            "job": job.title,
            "score": r.score,
            "missing_musts": r.missing_musts,
        },
    )
    return c


@router.post("/jobs/{jid}/candidates")
def apply(jid: int, data: ApplyIn, s: DB, me: Me) -> dict[str, Any]:
    job = _job(s, me, jid)
    c = add_candidate(s, job, data, at=clock.now(), me=me)
    s.commit()
    return {"id": c.id, "score": c.screen_score, "engine": c.screen_engine}


@router.post("/jobs/{jid}/demo-candidate")
def demo_candidate(jid: int, s: DB, me: Me) -> dict[str, Any]:
    """Make up an applicant with a generated CV, to show the flow without typing one."""
    job = _job(s, me, jid)
    now = clock.now()
    r = random.Random(now.timestamp())
    data = fake_applicant(s, r, job)
    c = add_candidate(s, job, data, at=now, me=me)
    s.commit()
    return {"id": c.id, "score": c.screen_score, "engine": c.screen_engine}


class StageIn(BaseModel):
    stage: str
    reason: str = ""
    interview_at: datetime | None = None


def move(
    s: Session,
    c: Candidate,
    job: JobOpening,
    stage: str,
    reason: str,
    me: Agent,
    at: datetime,
    interview_at: datetime | None = None,
) -> None:
    if stage not in STAGES:
        raise HTTPException(422, "Neznáma fáza")
    reason = reason.strip()
    if (stage == "rejected" or c.stage in ("rejected", "hired")) and len(reason) < 10:
        raise HTTPException(
            422, "Napíšte dôvod (aspoň 10 znakov). Zamietnutie aj návrat musí mať dôvod od človeka."
        )
    old = c.stage
    c.stage, c.stage_reason, c.stage_by_id, c.updated_at = stage, reason or None, me.id, at
    if stage == "interview" and old != "interview":
        when = interview_at or _next_slot(at)
        subject, body = mail_invite(job, c, when)
        send_mail(s, job, c, subject, body, at, me)
        s.add(
            Task(
                title=f"Pohovor: {c.name}, {job.title}",
                kind="meeting",
                due_at=when,
                duration_min=45,
                priority="normal",
                assignee_id=job.hiring_manager_id,
                created_at=at,
            )
        )
    elif stage == "rejected":
        subject, body = mail_rejected(job, c)
        send_mail(s, job, c, subject, body, at, me)
    elif stage == "hired":
        for title, days in ONBOARDING:
            s.add(
                Task(
                    title=f"Nástup {c.name}: {title}",
                    kind="todo",
                    due_at=at + timedelta(days=days + 14),
                    priority="normal",
                    assignee_id=job.hiring_manager_id,
                    created_at=at,
                )
            )
    s.add(
        AuditLog(
            at=at,
            actor_id=me.id,
            action="candidate.stage",
            entity="candidate",
            entity_id=c.id,
            summary=f"{me.name}: {STAGE_LABEL[old]} → {STAGE_LABEL[stage]}"
            + (f". Dôvod: {reason}" if reason else ""),
        )
    )
    webhooks.emit(
        s,
        "candidate.stage_changed",
        {"candidate_id": c.id, "job": job.title, "from": old, "to": stage, "by": me.name},
    )


def _next_slot(at: datetime) -> datetime:
    d = at + timedelta(days=3)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d.replace(hour=10, minute=0, second=0, microsecond=0)


@router.post("/candidates/{cid}/stage")
def change_stage(cid: int, data: StageIn, s: DB, me: Me) -> dict[str, Any]:
    c, job = _candidate(s, me, cid)
    move(s, c, job, data.stage, data.reason, me, clock.now(), data.interview_at)
    s.commit()
    return {"id": c.id, "stage": c.stage}


class ScorecardIn(BaseModel):
    ratings: dict[str, int]
    recommendation: str
    notes: str = ""


@router.post("/candidates/{cid}/scorecards")
def add_scorecard(cid: int, data: ScorecardIn, s: DB, me: Me) -> dict[str, Any]:
    c, job = _candidate(s, me, cid)
    if c.stage not in ("interview", "offer", "hired"):
        raise HTTPException(422, "Hodnotiaci hárok sa vypĺňa po pohovore.")
    keys = {k["key"] for k in job.criteria}
    if data.recommendation not in hiring.RECOMMENDATION:
        raise HTTPException(422, "Neznáme odporúčanie")
    if any(k not in keys or not 1 <= v <= 4 for k, v in data.ratings.items()):
        raise HTTPException(422, "Hodnotenie je 1 až 4 pri kritériách pozície.")
    now = clock.now()
    k = Scorecard(
        candidate_id=c.id,
        interviewer_id=me.id,
        ratings=data.ratings,
        recommendation=data.recommendation,
        notes=data.notes,
        created_at=now,
    )
    s.add(k)
    c.updated_at = now
    s.flush()
    audit(
        s,
        me,
        "candidate.scorecard",
        "candidate",
        c.id,
        f"{me.name} vyplnil(a) hodnotiaci hárok: {hiring.RECOMMENDATION[data.recommendation]}",
    )
    s.commit()
    return {"id": k.id}


@router.post("/candidates/{cid}/rescreen")
def rescreen(cid: int, s: DB, me: Me) -> dict[str, Any]:
    c, job = _candidate(s, me, cid)
    r = hiring.screen(job_def(job), c.cv_text, name=c.name)
    c.screen_engine, c.screen_score, c.screen_criteria = r.engine, r.score, r.criteria
    c.screen_summary, c.missing_musts, c.updated_at = r.summary, r.missing_musts, clock.now()
    audit(
        s, me, "candidate.screened", "candidate", c.id, f"Nové porovnanie so zhodou {r.score}/100"
    )
    s.commit()
    return {"score": r.score, "engine": r.engine}


# ---- demo data -----------------------------------------------------------------------------
def fake_applicant(
    s: Session, r: random.Random, job: JobOpening, levels: dict[str, int] | None = None
) -> ApplyIn:
    from crm import seeddata as D
    from crm.seed import feminine

    jd = job_def(job)
    woman = r.random() < 0.45
    first = r.choice(D.FIRST_F if woman else D.FIRST_M)
    last = r.choice(D.SURNAMES)
    last = feminine(last) if woman else last
    name = f"{first} {last}"
    email = f"{_ascii(first)}.{_ascii(last)}{r.randint(1, 99)}@{r.choice(['gmail.com', 'azet.sk', 'post.sk', 'centrum.sk'])}"
    phone = f"+421 9{r.choice([0, 1, 4, 5, 8])}{r.randint(0, 9)} {r.randint(100, 999)} {r.randint(100, 999)}"
    lv = levels or {c.key: r.choices([2, 1, 0], weights=[5, 3, 2])[0] for c in jd.criteria}
    cv = H.build_cv(r, jd, lv, name=name, email=email, phone=phone, woman=woman)
    return ApplyIn(name=name, email=email, phone=phone, source=r.choice(H.SOURCES), cv_text=cv)


def _ascii(t: str) -> str:
    import unicodedata

    return "".join(
        ch for ch in unicodedata.normalize("NFKD", t.lower()) if ch.isascii() and ch.isalpha()
    )


def seed_hiring(s: Session, r: random.Random, now: datetime) -> None:
    """Three open positions with candidates in every stage. Rule engine only."""
    hr = s.scalars(select(Agent).where(Agent.role == "admin").order_by(Agent.id)).first()
    plan = {
        "technik": [
            "new",
            "new",
            "new",
            "screened",
            "screened",
            "interview",
            "interview",
            "offer",
            "rejected",
            "rejected",
        ],
        "obchodnik": [
            "new",
            "new",
            "screened",
            "interview",
            "interview",
            "rejected",
            "rejected",
            "new",
        ],
        "operator": [
            "new",
            "new",
            "screened",
            "interview",
            "offer",
            "hired",
            "rejected",
            "new",
            "screened",
        ],
    }
    for jd in H.JOBS:
        dept = s.scalars(select(Department).where(Department.code == jd.dept)).one()
        hm = (
            s.scalars(
                select(Agent)
                .where(Agent.department_id == dept.id, Agent.role == "supervisor")
                .order_by(Agent.id)
            ).first()
            or hr
        )
        assert hm is not None and hr is not None
        opened = now - timedelta(days=r.randint(28, 40))
        job = JobOpening(
            key=jd.key,
            title=jd.title,
            department_id=dept.id,
            hiring_manager_id=hm.id,
            location=jd.location,
            employment=jd.employment,
            salary=jd.salary,
            description=jd.description,
            criteria=[
                {
                    "key": c.key,
                    "label": c.label,
                    "must": c.must,
                    "weight": c.weight,
                    "good": c.good,
                    "short": H.SHORT[c.key],
                    "min_years": c.min_years,
                }
                for c in jd.criteria
            ],
            created_at=opened,
        )
        s.add(job)
        s.flush()
        stages = plan[jd.key]
        for stage in stages:
            # later stages are the stronger candidates, as in a real funnel
            good = stage in ("interview", "offer", "hired")
            weights = [4, 3, 1] if good else [3, 3, 3] if stage != "rejected" else [1, 3, 5]
            levels = {c.key: r.choices([2, 1, 0], weights=weights)[0] for c in jd.criteria}
            if good:
                for c in jd.criteria:
                    if c.must:
                        levels[c.key] = 2
            applied = opened + timedelta(
                days=r.uniform(1, (now - opened).days - 1), hours=r.randint(0, 10)
            )
            if stage == "new":
                applied = now - timedelta(days=r.uniform(0.5, 4))
            applied = applied.replace(hour=r.randint(7, 21), minute=r.randint(0, 59))
            cand = add_candidate(
                s, job, fake_applicant(s, r, job, levels), at=applied, me=None, use_ai=False
            )
            t = applied + timedelta(days=r.randint(1, 3))
            path = {
                "screened": ["screened"],
                "interview": ["screened", "interview"],
                "offer": ["screened", "interview", "offer"],
                "hired": ["screened", "interview", "offer", "hired"],
                "rejected": ["rejected"],
            }.get(stage, [])
            for st in path:
                t = t.replace(hour=r.randint(8, 15), minute=r.randint(0, 59))
                reason = ""
                if st == "rejected":
                    miss = (
                        cand.missing_musts
                        or [x["label"] for x in cand.screen_criteria if x["level"] < 2][:1]
                    )
                    reason = (
                        f"Nespĺňa povinnú požiadavku: {miss[0].lower()}."
                        if miss
                        else "Iní uchádzači sú bližšie požiadavkám."
                    )
                elif st == "hired":
                    reason = "Najlepšie hodnotenie z pohovorov, nástup od januára."
                move(
                    s,
                    cand,
                    job,
                    st,
                    reason,
                    hm if st != "screened" else hr,
                    min(t, now - timedelta(hours=2)),
                )
                if st == "interview":
                    t += timedelta(days=4)
                    for who in (hm, hr):
                        ratings = {
                            k: max(
                                1,
                                min(
                                    4,
                                    2
                                    + levels[k] // 1
                                    - (1 if levels[k] == 0 else 0)
                                    + r.choice([-1, 0, 0, 1]),
                                ),
                            )
                            for k in levels
                        }
                        avg = sum(ratings.values()) / len(ratings)
                        rec = (
                            "strong_yes"
                            if avg >= 3.5
                            else "yes"
                            if avg >= 2.8
                            else "no"
                            if avg >= 2
                            else "strong_no"
                        )
                        s.add(
                            Scorecard(
                                candidate_id=cand.id,
                                interviewer_id=who.id,
                                ratings=ratings,
                                recommendation=rec,
                                notes=r.choice(
                                    [
                                        "Konkrétne príklady z praxe, odpovede s jasným postupom.",
                                        "Pri praxi odpovedal(a) všeobecne, treba overiť referencie.",
                                        "Dobrý dojem, otázky na zaškolenie a pohotovosť.",
                                        "Silný v odborných otázkach, slabší pri práci so zákazníkom.",
                                    ]
                                ),
                                created_at=min(t, now - timedelta(hours=1)),
                            )
                        )
                t += timedelta(days=r.randint(2, 5))
