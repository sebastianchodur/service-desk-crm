"""P11 voice agent: the simulated phone line, its calls and what the agent may do in the CRM."""

from __future__ import annotations

import copy
import random
import re
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from crm import clock, learning, voice, webhooks
from crm import seeddata as D
from crm.api.core import DB, Me, audit, iso, visible_departments
from crm.api.learning import kb_index
from crm.models import Agent, Call, Company, Contact, Department, Order, VoiceCall, VoiceTurn

router = APIRouter(prefix="/api/voice", tags=["voice"])

STATUS_SK = {
    "active": "prebieha",
    "resolved": "vybavil asistent",
    "ordered": "objednávka",
    "transferred": "prepojené na človeka",
    "ended": "zavesil",
}


def sk_date(d: datetime) -> str:
    return f"{d.day}. {d.month}. {d.year}"


class DBTools:
    """voice.Tools on top of the CRM database, for one call."""

    def __init__(self, s: Session, vc: VoiceCall, now: datetime) -> None:
        self.s, self.vc, self.now = s, vc, now

    def caller(self) -> dict[str, Any] | None:
        if self.vc.company_id is None:
            return None
        co = self.s.get(Company, self.vc.company_id)
        ct = self.s.get(Contact, self.vc.contact_id) if self.vc.contact_id else None
        assert co is not None
        return {
            "company": co.name,
            "contact": ct.name if ct else "neznámy kontakt",
            "tier": co.tier,
        }

    def find_company(self, text: str) -> dict[str, Any] | None:
        said = set(learning.terms(text))
        digits = re.sub(r"\D", "", text)
        best: tuple[int, Company] | None = None
        for co in self.s.scalars(select(Company)):
            own = set(learning.terms(co.name))
            hit = (len(digits) >= 6 and digits == co.ico) or bool(own and own <= said)
            if hit and (best is None or len(own) > best[0]):
                best = (len(own), co)
        if best is None:
            return None
        co = best[1]
        self.vc.company_id = co.id
        return {"company": co.name, "tier": co.tier}

    def orders(self, number: str | None) -> list[dict[str, Any]]:
        q = select(Order).order_by(Order.created_at.desc())
        if number:
            q = q.where(Order.number == number.upper().replace(" ", "-"))
        elif self.vc.company_id:
            q = q.where(Order.company_id == self.vc.company_id).limit(3)
        else:
            return []
        return [
            {
                "number": o.number,
                "date": sk_date(o.created_at),
                "summary": o.summary,
                "total": o.total,
                "status": o.status,
                "due": sk_date(o.created_at + timedelta(days=14)),
            }
            for o in self.s.scalars(q)
        ]

    def knowledge(self, question: str) -> dict[str, Any]:
        a = learning.by_rules(kb_index(self.s), question)
        if not a.answered:
            return {"answered": False, "text": "", "source": None}
        return {"answered": True, "text": a.text, "source": a.sources[0]["title"]}

    def catalog(self) -> list[dict[str, Any]]:
        return [{"name": n, "price": p} for n, p in D.ORDER_ITEMS]

    def create_order(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        if self.vc.company_id is None:
            return {"error": "Volajúci nie je priradený k firme."}
        last = self.s.scalar(select(func.max(Order.number))) or "OBJ-2600000"
        number = f"OBJ-{int(last.split('-')[1]) + 1}"
        total = round(sum(i["qty"] * i["price"] for i in items), 2)
        o = Order(
            company_id=self.vc.company_id,
            number=number,
            summary=", ".join(f"{i['qty']}× {i['name']}" for i in items)[:160],
            total=total,
            status="new",
            created_at=self.now,
        )
        self.s.add(o)
        self.s.flush()
        self.vc.order_id = o.id
        audit(self.s, None, "order.created", "order", o.id, f"Objednávka {number} z hlasovej linky")
        return {"number": number, "total": total}

    def transfer(self, reason: str, summary: str) -> dict[str, Any]:
        line = voice.BY_KEY[self.vc.line]
        dept = self.s.scalars(select(Department).where(Department.code == line.dept)).one()
        people = list(
            self.s.scalars(
                select(Agent)
                .where(Agent.department_id == dept.id, Agent.active.is_(True))
                .order_by(Agent.id)
            )
        )
        load = dict(
            self.s.execute(
                select(VoiceCall.transferred_to_id, func.count()).group_by(
                    VoiceCall.transferred_to_id
                )
            ).all()
        )
        # someone online first, an agent before a supervisor, then whoever got fewer hand-overs
        who = min(
            people, key=lambda a: (a.status != "online", a.role != "agent", load.get(a.id, 0), a.id)
        )
        transcript = "\n".join(
            f"{'Volajúci' if t.role == 'caller' else 'Asistent'}: {t.text}"
            for t in self.s.scalars(
                select(VoiceTurn)
                .where(VoiceTurn.voice_call_id == self.vc.id, VoiceTurn.role != "tool")
                .order_by(VoiceTurn.id)
            )
        )
        call = Call(
            direction="in",
            phone=self.vc.phone,
            company_id=self.vc.company_id,
            contact_id=self.vc.contact_id,
            agent_id=who.id,
            department_id=dept.id,
            started_at=self.vc.started_at,
            wait_s=int((self.now - self.vc.started_at).total_seconds()),
            duration_s=0,
            outcome="answered",
            notes=f"Prepojené z hlasového asistenta ({line.name}). {summary}"[:2000],
            transcript=transcript,
        )
        self.s.add(call)
        self.s.flush()
        self.vc.transferred_to_id, self.vc.call_id, self.vc.reason = who.id, call.id, reason[:160]
        webhooks.emit(
            self.s,
            "voice.transferred",
            {
                "voice_call_id": self.vc.id,
                "line": line.name,
                "agent": who.name,
                "reason": reason,
                "summary": summary,
            },
        )
        return {"agent": who.name, "department": dept.name}


# ---- reading -------------------------------------------------------------------------------
def turns_of(s: Session, vc: VoiceCall) -> list[VoiceTurn]:
    return list(
        s.scalars(select(VoiceTurn).where(VoiceTurn.voice_call_id == vc.id).order_by(VoiceTurn.id))
    )


def call_row(s: Session, vc: VoiceCall) -> dict[str, Any]:
    co = s.get(Company, vc.company_id) if vc.company_id else None
    ct = s.get(Contact, vc.contact_id) if vc.contact_id else None
    to = s.get(Agent, vc.transferred_to_id) if vc.transferred_to_id else None
    order = s.get(Order, vc.order_id) if vc.order_id else None
    return {
        "id": vc.id,
        "line": vc.line,
        "line_name": voice.BY_KEY[vc.line].name,
        "phone": vc.phone,
        "company": {"id": co.id, "name": co.name} if co else None,
        "contact": ct.name if ct else None,
        "status": vc.status,
        "status_text": STATUS_SK[vc.status],
        "engine": vc.engine,
        "transferred_to": to.name if to else None,
        "reason": vc.reason,
        "order": order.number if order else None,
        "call_id": vc.call_id,
        "started_at": iso(vc.started_at),
        "ended_at": iso(vc.ended_at),
    }


def call_detail(s: Session, vc: VoiceCall) -> dict[str, Any]:
    return {
        **call_row(s, vc),
        "turns": [
            {"role": t.role, "text": t.text, "data": t.data, "at": iso(t.at)}
            for t in turns_of(s, vc)
        ],
    }


def line_dept_ids(s: Session) -> dict[str, int]:
    codes = {d.code: d.id for d in s.scalars(select(Department))}
    return {ln.key: codes[ln.dept] for ln in voice.LINES}


def get_call(s: Session, me: Agent, cid: int, *, own_call: bool = False) -> VoiceCall:
    """Anyone may finish a test call they started; the log is limited to one's departments."""
    vc = s.get(VoiceCall, cid)
    vis = visible_departments(me)
    if vc is None or (not own_call and vis is not None and line_dept_ids(s)[vc.line] not in vis):
        raise HTTPException(404, "Hovor neexistuje")
    return vc


# ---- the call itself -----------------------------------------------------------------------
def start_call(s: Session, line_key: str, phone: str, at: datetime) -> VoiceCall:
    if line_key not in voice.BY_KEY:
        raise HTTPException(422, "Neznáma linka")
    contact = s.scalars(select(Contact).where(Contact.phone == phone)).first()
    vc = VoiceCall(
        line=line_key,
        phone=phone,
        company_id=contact.company_id if contact else None,
        contact_id=contact.id if contact else None,
        started_at=at,
        state={},
    )
    s.add(vc)
    s.flush()
    tools = DBTools(s, vc, at)
    s.add(
        VoiceTurn(
            voice_call_id=vc.id,
            role="agent",
            text=voice.greeting(voice.BY_KEY[line_key], tools.caller()),
            at=at,
        )
    )
    s.flush()
    return vc


def caller_says(
    s: Session, vc: VoiceCall, text: str, at: datetime, *, use_ai: bool | None = None
) -> voice.Reply:
    if vc.status != "active":
        raise HTTPException(409, "Hovor už skončil")
    s.add(VoiceTurn(voice_call_id=vc.id, role="caller", text=text, at=at))
    s.flush()
    history = [(t.role, t.text) for t in turns_of(s, vc) if t.role != "tool"]
    state = copy.deepcopy(vc.state)  # a fresh object, so the JSON column sees the change
    reply = voice.respond(
        voice.BY_KEY[vc.line], text, state, history, DBTools(s, vc, at), use_ai=use_ai
    )
    for a in reply.actions:
        s.add(VoiceTurn(voice_call_id=vc.id, role="tool", text=a["tool"], data=a, at=at))
    s.add(
        VoiceTurn(voice_call_id=vc.id, role="agent", text=reply.text, at=at + timedelta(seconds=2))
    )
    vc.state, vc.engine = state, reply.engine
    if reply.status != "active":
        vc.status, vc.ended_at = reply.status, at + timedelta(seconds=8)
    s.flush()
    return reply


class StartIn(BaseModel):
    line: str
    phone: str = Field(min_length=3, max_length=32)


class SayIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)


@router.get("/config")
def config(s: DB, me: Me) -> dict[str, Any]:
    callers: list[dict[str, str]] = []
    for co in s.scalars(select(Company).order_by(Company.id).limit(40)):
        ct = s.scalars(
            select(Contact).where(Contact.company_id == co.id, Contact.is_primary.is_(True))
        ).first()
        if ct and len(callers) < 6:
            callers.append({"phone": ct.phone, "name": ct.name, "company": co.name})
    return {
        "phone": voice.PHONE,
        "menu": voice.MENU,
        "lines": [
            {"key": ln.key, "digit": ln.digit, "name": ln.name, "does": ln.does}
            for ln in voice.LINES
        ],
        "callers": callers,
        "ai": voice.ai_enabled(),
    }


@router.post("/calls")
def create(data: StartIn, s: DB, me: Me) -> dict[str, Any]:
    vc = start_call(s, data.line, data.phone.strip(), clock.now())
    s.commit()
    return call_detail(s, vc)


@router.post("/calls/{cid}/say")
def say(cid: int, data: SayIn, s: DB, me: Me) -> dict[str, Any]:
    vc = get_call(s, me, cid, own_call=True)
    caller_says(s, vc, data.text.strip(), clock.now())
    s.commit()
    return call_detail(s, vc)


@router.post("/calls/{cid}/hangup")
def hangup(cid: int, s: DB, me: Me) -> dict[str, Any]:
    vc = get_call(s, me, cid, own_call=True)
    if vc.status == "active":
        vc.status = "resolved" if vc.state.get("helped") else "ended"
        vc.ended_at = clock.now()
        s.commit()
    return call_detail(s, vc)


@router.get("/calls")
def list_calls(s: DB, me: Me) -> dict[str, Any]:
    vis = visible_departments(me)
    depts = line_dept_ids(s)
    lines = [k for k, d in depts.items() if vis is None or d in vis]
    rows = list(
        s.scalars(
            select(VoiceCall)
            .where(VoiceCall.line.in_(lines))
            .order_by(VoiceCall.started_at.desc())
            .limit(60)
        )
    )
    all_calls = list(
        s.scalars(select(VoiceCall).where(VoiceCall.line.in_(lines), VoiceCall.status != "active"))
    )
    n = len(all_calls) or 1
    stats = {
        k: sum(c.status == k for c in all_calls)
        for k in ("resolved", "ordered", "transferred", "ended")
    }
    return {
        "items": [call_row(s, vc) for vc in rows],
        "stats": {
            **stats,
            "total": len(all_calls),
            "handled_pct": round(100 * (stats["resolved"] + stats["ordered"]) / n),
        },
    }


@router.get("/calls/{cid}")
def detail(cid: int, s: DB, me: Me) -> dict[str, Any]:
    return call_detail(s, get_call(s, me, cid))


# ---- demo data -----------------------------------------------------------------------------
# (line, known caller?, what the caller says). Played through the rules engine by the seed.
SEED_CALLS: list[tuple[str, bool, list[str]]] = [
    (
        "tech",
        True,
        [
            "Kávovar Barista Pro ukazuje chybu E12, čo s tým?",
            "Áno, pomohlo, ďakujem.",
            "Nie, dovidenia.",
        ],
    ),
    ("tech", True, ["Z konvektomatu ide dym a vypadáva istič."]),
    ("tech", False, ["Fritéza nekúri.", "Fritéza Frita 20, svieti kód F3."]),
    (
        "tech",
        True,
        ["Chladiaci box nechladí, teplota stúpla nad 8 stupňov.", "Nie, stále nechladí."],
    ),
    (
        "customer",
        True,
        ["Aký je stav mojej objednávky?", "Áno, ďakujem.", "To bolo všetko, dovidenia."],
    ),
    ("customer", False, ["Chcem sa opýtať na faktúru.", "{order}", "Áno.", "Dovidenia."]),
    ("customer", True, ["Ako dlho platia vernostné body?", "Áno, to stačí.", "Dovidenia."]),
    ("customer", True, ["Chcem hovoriť s človekom, ide o reklamáciu."]),
    ("customer", True, ["Kedy nám príde nový zmluvný cenník?", "Myslím cenník na budúci rok."]),
    (
        "sales",
        True,
        [
            "Chcel by som objednať 2 filtre na vodu AquaClean a odvápňovacie tablety.",
            "To je všetko.",
            "Áno, potvrdzujem.",
        ],
    ),
    (
        "sales",
        True,
        [
            "Koľko stojí mlynček na kávu Gran?",
            "Objednám jeden mlynček Gran.",
            "To je všetko.",
            "Áno.",
        ],
    ),
    ("sales", True, ["Chceli by sme lepšiu cenu na konvektomat, berieme tri kusy."]),
    (
        "sales",
        False,
        ["Potrebujem objednať termotlačiareň bločkov.", "Bistro neexistuje.", "Ani to nie."],
    ),
]


def seed_voice(s: Session, r: random.Random, now: datetime) -> None:
    contacts = list(
        s.scalars(select(Contact).where(Contact.is_primary.is_(True)).order_by(Contact.id))
    )
    invoiced = list(
        s.scalars(select(Order.number).where(Order.status == "invoiced").order_by(Order.id))
    )
    for line, known, said in SEED_CALLS:
        at = (now - timedelta(days=r.randint(0, 13))).replace(
            hour=r.randint(8, 17), minute=r.randint(0, 59), second=0
        )
        phone = (
            r.choice(contacts).phone
            if known
            else f"+421 9{r.randint(10, 49)} {r.randint(100, 999)} {r.randint(100, 999)}"
        )
        vc = start_call(s, line, phone, at)
        for text in said:
            at += timedelta(seconds=r.randint(12, 40))
            if vc.status != "active":
                break
            text = text.replace("{order}", r.choice(invoiced).split("-")[1])
            caller_says(s, vc, text, at, use_ai=False)
        if vc.status == "active":
            vc.status = "resolved" if vc.state.get("helped") else "ended"
            vc.ended_at = at + timedelta(seconds=10)
    s.flush()
