"""Deterministic seed: the same seed and anchor time always give the same data.

Everything is placed relative to `now`, so the demo always looks current: tickets from
the last 60 days, open ones from the last few days, tasks for today and next week.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from crm import hours, mail, sla, sms, webhooks
from crm import seeddata as D
from crm.models import (
    Agent,
    Article,
    AuditLog,
    Call,
    Company,
    Contact,
    Contract,
    Deal,
    Department,
    Email,
    Note,
    Order,
    RoutingRule,
    SavedView,
    Setting,
    SlaRule,
    Sms,
    Task,
    Team,
    Template,
    Ticket,
    TicketMessage,
)

DAYS = 60
STAGES = ["lead", "qualified", "proposal", "negotiation", "won", "lost"]
STAGE_PROB = {"lead": 10, "qualified": 25, "proposal": 50, "negotiation": 70, "won": 100, "lost": 0}

ASCII = str.maketrans(
    "áäčďéíĺľňóôŕšťúýžěřůÁÄČĎÉÍĹĽŇÓÔŔŠŤÚÝŽĚŘŮ", "aacdeillnoorstuyzeruAACDEILLNOORSTUYZERU"
)


def slug(text: str) -> str:
    out = text.translate(ASCII).lower()
    return "".join(c if c.isalnum() else "-" for c in out).strip("-").replace("--", "-")


def feminine(surname: str) -> str:
    if surname.endswith("ý"):
        return surname[:-1] + "á"
    if surname.endswith("í"):
        return surname
    if surname.endswith("a"):
        return surname[:-1] + "ová"
    if surname.endswith("ek"):
        return surname[:-2] + "ková"
    return surname + "ová"


class Seeder:
    def __init__(self, s: Session, seed: int, now: datetime) -> None:
        self.s = s
        self.r = random.Random(seed)
        self.now = now.replace(microsecond=0)
        self.used_names: set[str] = set()
        self.phone_n = 0

    # ---- helpers -------------------------------------------------------------------------
    def person(self) -> tuple[str, str]:
        while True:
            if self.r.random() < 0.5:
                first, last = self.r.choice(D.FIRST_M), self.r.choice(D.SURNAMES)
            else:
                first, last = self.r.choice(D.FIRST_F), feminine(self.r.choice(D.SURNAMES))
            name = f"{first} {last}"
            if name not in self.used_names:
                self.used_names.add(name)
                return first, name

    def phone(self, cz: bool = False) -> str:
        self.phone_n += 1
        tail = self.r.randint(100000, 999988)
        if cz:
            return f"+420 7{self.r.randint(10, 79)} {tail // 1000:03d} {tail % 1000:03d}"
        return f"+421 9{self.r.choice([0, 1, 4, 5, 8])}{self.r.randint(0, 9)} {tail // 1000:03d} {tail % 1000:03d}"

    def past(self, max_days: float, recent_bias: float = 1.0) -> datetime:
        """A moment in the past, in working hours, more often recent when bias > 1."""
        days = max_days * (self.r.random() ** recent_bias)
        t = self.now - timedelta(days=days)
        hour = self.r.choices(range(7, 20), weights=[3, 8, 10, 9, 7, 5, 6, 8, 7, 5, 3, 2, 1])[0]
        t = t.replace(hour=hour, minute=self.r.randint(0, 59), second=self.r.randint(0, 59))
        if t.weekday() == 6:
            t -= timedelta(days=1)
        return min(t, self.now - timedelta(minutes=self.r.randint(3, 40)))

    def audit(
        self, at: datetime, actor: int | None, action: str, entity: str, eid: int | None, text: str
    ) -> None:
        self.s.add(
            AuditLog(
                at=at, actor_id=actor, action=action, entity=entity, entity_id=eid, summary=text
            )
        )

    # ---- master data ---------------------------------------------------------------------
    def org(self) -> None:
        self.depts: dict[str, Department] = {}
        self.teams: dict[str, list[Team]] = {}
        for code, name, box, ph, desc, teams in D.DEPARTMENTS:
            d = Department(
                code=code, name=name, mailbox=f"{box}@{D.ORG_DOMAIN}", phone=ph, description=desc
            )
            self.s.add(d)
            self.s.flush()
            self.depts[code] = d
            self.teams[code] = []
            for tn in teams:
                t = Team(department_id=d.id, name=tn)
                self.s.add(t)
                self.teams[code].append(t)
        self.s.flush()

        self.agents: dict[str, list[Agent]] = {c: [] for c in self.depts}
        # Fixed, recognisable demo users first (used by the user switcher defaults).
        fixed = [
            ("Katarína Hudáková", "admin", "CUST", 0),
            ("Martin Oravec", "manager", "TECH", 0),
            ("Zuzana Bieliková", "supervisor", "CUST", 0),
            ("Tomáš Rusnák", "agent", "TECH", 0),
            ("Lucia Kollárová", "agent", "IT", 0),
            ("Peter Gajdoš", "supervisor", "SALES", 1),
        ]
        for name, role, code, team_i in fixed:
            self.used_names.add(name)
            self._agent(name, role, code, self.teams[code][team_i])
        for code in self.depts:
            have_sup = any(a.role == "supervisor" for a in self.agents[code])
            for team in self.teams[code]:
                n = 3 if code in {"TECH", "CUST", "IT"} else 2
                for i in range(n):
                    _, name = self.person()
                    role = "supervisor" if not have_sup and i == 0 else "agent"
                    have_sup = have_sup or role == "supervisor"
                    self._agent(name, role, code, team)
        self.s.flush()
        self.all_agents = [a for lst in self.agents.values() for a in lst]

    def _agent(self, name: str, role: str, code: str, team: Team) -> None:
        first, last = name.split(" ", 1)
        a = Agent(
            name=name,
            email=f"{slug(first)[0]}.{slug(last)}@{D.ORG_DOMAIN}",
            phone=f"+421 2 5000 {self.r.randint(2000, 2999)}",
            role=role,
            department_id=self.depts[code].id,
            team_id=team.id,
            status=self.r.choices(["online", "away", "offline"], weights=[6, 2, 2])[0],
            languages=["sk", "cs"] + (["en"] if self.r.random() < 0.5 else []),
        )
        self.s.add(a)
        self.agents[code].append(a)

    def rules(self) -> None:
        for tier, prio, fr, res in D.SLA_RULES:
            self.s.add(
                SlaRule(
                    tier=tier,
                    priority=prio,
                    first_response_min=fr,
                    resolution_min=res,
                    calendar=D.SLA_CALENDAR[tier],
                )
            )
        self.s.add(Setting(key=hours.KEY, value=dict(hours.DEFAULT)))
        for i, (kw, code, cat, prio) in enumerate(D.ROUTING_RULES):
            self.s.add(
                RoutingRule(
                    position=i + 1,
                    keyword=kw,
                    department_id=self.depts[code].id,
                    category=cat,
                    priority=prio,
                )
            )
        for ch, name, subj, tbody, tcode in D.TEMPLATES:
            self.s.add(
                Template(
                    channel=ch,
                    name=name,
                    subject=subj,
                    body=tbody,
                    department_id=self.depts[tcode].id if tcode else None,
                    uses=self.r.randint(3, 140),
                )
            )
        self.s.flush()
        self.sla_map = {(t, p): sla.Target(fr, res) for t, p, fr, res in D.SLA_RULES}

    def customers(self, n_companies: int = 58) -> None:
        self.companies: list[Company] = []
        self.contacts: dict[int, list[Contact]] = {}
        words = self.r.sample(D.NAME_WORDS, n_companies)
        sales = self.agents["SALES"]
        for i in range(n_companies):
            seg, prefixes = self.r.choice(D.SEGMENTS)
            cz = self.r.random() < 0.18
            city = self.r.choice(D.CITIES_CZ if cz else D.CITIES_SK)
            name = f"{self.r.choice(prefixes)} {words[i]} {self.r.choice(D.LEGAL)}"
            tier = self.r.choices(["standard", "business", "premium"], weights=[5, 4, 2])[0]
            tags = self.r.sample(D.COMPANY_TAGS, self.r.choice([0, 1, 1, 2, 2, 3]))
            if tier == "premium" and "VIP" not in tags and self.r.random() < 0.6:
                tags.append("VIP")
            c = Company(
                name=name,
                ico=f"{self.r.randint(30000000, 59999999)}",
                city=city,
                country="CZ" if cz else "SK",
                segment=seg,
                tier=tier,
                owner_id=self.r.choice(sales).id,
                website=f"www.{slug(words[i])}.demo",
                address=f"{self.r.choice(D.STREETS)} {self.r.randint(1, 120)}, {city}",
                employees=self.r.choice([4, 8, 12, 18, 25, 40, 60, 120, 250]),
                tags=tags,
                health=self.r.randint(28, 98),
                created_at=self.now - timedelta(days=self.r.randint(70, 2200)),
            )
            self.s.add(c)
            self.s.flush()
            self.companies.append(c)
            people = []
            for j in range(self.r.choice([1, 2, 2, 3, 3, 4])):
                first, pname = self.person()
                pos = "konateľ" if j == 0 else self.r.choice(D.CONTACT_POSITIONS)
                ct = Contact(
                    company_id=c.id,
                    name=pname,
                    position=pos,
                    email=f"{slug(first)}.{slug(pname.split(' ', 1)[1])}@{slug(words[i])}.demo",
                    phone=self.phone(cz),
                    preferred_channel=self.r.choices(["email", "phone", "sms"], weights=[5, 4, 2])[
                        0
                    ],
                    is_primary=j == 0,
                    sms_opt_in=self.r.random() < 0.85,
                    tags=["rozhoduje"] if j == 0 else [],
                )
                self.s.add(ct)
                people.append(ct)
            self.s.flush()
            self.contacts[c.id] = people
            # contracts and orders
            for k, (prod, base) in enumerate(
                self.r.sample(D.PRODUCTS, self.r.choice([1, 1, 2, 3]))
            ):
                start = self.now - timedelta(days=self.r.randint(30, 900))
                end = start + timedelta(days=365 * self.r.choice([1, 2, 3]))
                days_left = (end - self.now).days
                status = "ended" if days_left < 0 else "expiring" if days_left < 45 else "active"
                self.s.add(
                    Contract(
                        company_id=c.id,
                        number=f"ZM-{c.id:03d}{k + 1}",
                        product=prod,
                        monthly_value=round(base * self.r.uniform(0.9, 1.4)),
                        start=start,
                        end=end,
                        status=status,
                    )
                )
            for k in range(self.r.randint(1, 5)):
                items = self.r.sample(D.ORDER_ITEMS, self.r.randint(1, 3))
                created = self.past(240, 1.3)
                age = (self.now - created).days
                status = (
                    "new"
                    if age < 2
                    else "shipped"
                    if age < 5
                    else self.r.choice(["delivered", "invoiced", "invoiced"])
                )
                if self.r.random() < 0.04:
                    status = "returned"
                self.s.add(
                    Order(
                        company_id=c.id,
                        number=f"OBJ-{2600000 + c.id * 10 + k}",
                        summary=", ".join(n for n, _ in items),
                        total=round(sum(p for _, p in items) * self.r.uniform(0.95, 1.05), 2),
                        status=status,
                        created_at=created,
                    )
                )
            for _ in range(self.r.choice([0, 1, 1, 2, 3])):
                self.s.add(
                    Note(
                        company_id=c.id,
                        agent_id=self.r.choice(self.all_agents).id,
                        body=self.r.choice(D.COMPANY_NOTES),
                        pinned=self.r.random() < 0.2,
                        created_at=self.past(DAYS * 3, 1.2),
                    )
                )
        self.s.flush()

    # ---- service desk --------------------------------------------------------------------
    def tickets(self, n: int = 460) -> None:
        self.ticket_list: list[Ticket] = []
        dept_weights = {"TECH": 30, "CUST": 22, "IT": 22, "SALES": 8, "BILL": 10, "LOG": 10}
        codes = list(dept_weights)
        for i in range(n):
            code = self.r.choices(codes, weights=[dept_weights[c] for c in codes])[0]
            cat, subj, body, pw, tags = self.r.choice(D.TICKET_SCENARIOS[code])
            company = self.r.choice(self.companies)
            contact = self.r.choice(self.contacts[company.id])
            prio = self.r.choices(["low", "normal", "high", "urgent"], weights=pw)[0]
            created = self.past(DAYS, 1.6)
            target = self.sla_map[(company.tier, prio)]
            cal_name = D.SLA_CALENDAR[company.tier]
            first_due, res_due = sla.deadlines(created, target, hours.calendar(cal_name))
            age_h = (self.now - created).total_seconds() / 3600
            channel = self.r.choices(
                ["email", "phone", "web", "sms", "chat"], weights=[9, 6, 4, 1, 2]
            )[0]
            team = self.r.choice(self.teams[code])
            pool = [a for a in self.agents[code] if a.team_id == team.id] or self.agents[code]
            assignee: Agent | None = self.r.choice(pool)

            # Status follows age: old tickets are closed, fresh ones open.
            if age_h < 1.5:
                status = self.r.choice(["new", "new", "open"])
            elif age_h < 48:
                status = self.r.choices(
                    ["new", "open", "pending", "on_hold", "resolved"], weights=[2, 6, 3, 1, 3]
                )[0]
            elif age_h < 24 * 7:
                status = self.r.choices(
                    ["open", "pending", "on_hold", "resolved", "closed"], weights=[3, 2, 1, 5, 4]
                )[0]
            else:
                status = self.r.choices(["open", "resolved", "closed"], weights=[1, 3, 14])[0]
            if status == "new" and self.r.random() < 0.6:
                assignee = None

            breach_first = self.r.random() < 0.12
            fr_window = (first_due - created).total_seconds()
            first_resp: datetime | None = None
            if status != "new":
                factor = self.r.uniform(1.1, 2.5) if breach_first else self.r.uniform(0.1, 0.9)
                first_resp = min(
                    created + timedelta(seconds=fr_window * factor), self.now - timedelta(minutes=2)
                )
            resolved_at: datetime | None = None
            if status in {"resolved", "closed"}:
                res_window = (res_due - created).total_seconds()
                factor = (
                    self.r.uniform(1.05, 1.8)
                    if self.r.random() < 0.1
                    else self.r.uniform(0.15, 0.95)
                )
                resolved_at = min(
                    created + timedelta(seconds=res_window * factor),
                    self.now - timedelta(minutes=5),
                )
                if first_resp and resolved_at < first_resp:
                    resolved_at = first_resp + timedelta(minutes=10)
            paused = None
            if status == "pending":
                base = first_resp or created
                paused = min(
                    base + timedelta(minutes=self.r.randint(10, 300)),
                    self.now - timedelta(minutes=1),
                )

            all_tags = list(tags)
            if company.tier == "premium":
                all_tags.append("premium")
            t = Ticket(
                number=f"TK-{24100 + i}",
                subject=subj,
                company_id=company.id,
                contact_id=contact.id,
                department_id=self.depts[code].id,
                team_id=team.id,
                assignee_id=assignee.id if assignee else None,
                status=status,
                priority=prio,
                category=cat,
                channel=channel,
                tags=all_tags,
                created_at=created,
                updated_at=resolved_at or first_resp or created,
                first_response_due=first_due,
                resolution_due=res_due,
                first_responded_at=first_resp,
                resolved_at=resolved_at,
                sla_paused_at=paused,
                sla_calendar=cal_name,
                satisfaction=self.r.choices([5, 4, 3, 2, 1], weights=[10, 6, 2, 1, 1])[0]
                if resolved_at and self.r.random() < 0.55
                else None,
            )
            self.s.add(t)
            self.s.flush()
            self.ticket_list.append(t)
            self._conversation(t, code, body, contact, assignee, created, first_resp, resolved_at)

        # A few merged and escalated tickets so those views are not empty.
        closed = [t for t in self.ticket_list if t.status == "closed"]
        for t in self.r.sample(closed, 6):
            parent = self.r.choice(
                [x for x in self.ticket_list if x.company_id == t.company_id and x.id != t.id]
                or [closed[0]]
            )
            if parent.id == t.id:
                continue
            t.merged_into_id = parent.id
            self.s.add(
                TicketMessage(
                    ticket_id=t.id,
                    kind="system",
                    body=f"Zlúčené do tiketu {parent.number}.",
                    created_at=t.updated_at,
                )
            )
        for t in self.r.sample([x for x in self.ticket_list if x.status in {"open", "on_hold"}], 8):
            t.escalated = True
            t.tags = [*t.tags, "eskalované"]
            self.s.add(
                TicketMessage(
                    ticket_id=t.id,
                    kind="system",
                    created_at=t.updated_at,
                    body="Eskalované zo Zákazníckeho centra, treba technika na mieste.",
                )
            )
        self.s.flush()

    def _conversation(
        self,
        t: Ticket,
        code: str,
        body: str,
        contact: Contact,
        agent: Agent | None,
        created: datetime,
        first_resp: datetime | None,
        resolved_at: datetime | None,
    ) -> None:
        atts = ["foto_zariadenia.jpg"] if self.r.random() < 0.25 else []
        if t.category in {"Poškodenie", "Upomienka"}:
            atts = (
                ["foto_1.jpg", "foto_2.jpg"] if t.category == "Poškodenie" else ["vypis_platba.pdf"]
            )
        self.s.add(
            TicketMessage(
                ticket_id=t.id,
                kind="customer",
                contact_id=contact.id,
                body=body,
                attachments=atts,
                created_at=created,
            )
        )
        self.audit(
            created, None, "ticket.created", "ticket", t.id, f"{t.number} vytvorený cez {t.channel}"
        )
        if agent:
            self.audit(
                created + timedelta(minutes=2),
                None,
                "ticket.assigned",
                "ticket",
                t.id,
                f"{t.number} pridelený agentovi {agent.name} podľa smerovacieho pravidla",
            )
        if first_resp and agent:
            reply = self.r.choice(D.REPLIES[code])
            self.s.add(
                TicketMessage(
                    ticket_id=t.id,
                    kind="reply",
                    agent_id=agent.id,
                    body=reply,
                    created_at=first_resp,
                )
            )
            if self.r.random() < 0.35:
                self.s.add(
                    TicketMessage(
                        ticket_id=t.id,
                        kind="note",
                        agent_id=agent.id,
                        body=self.r.choice(D.INTERNAL_NOTES),
                        created_at=first_resp + timedelta(minutes=self.r.randint(1, 30)),
                    )
                )
            if self.r.random() < 0.45:
                at = first_resp + timedelta(minutes=self.r.randint(20, 400))
                if at < (resolved_at or self.now):
                    self.s.add(
                        TicketMessage(
                            ticket_id=t.id,
                            kind="customer",
                            contact_id=contact.id,
                            body=self.r.choice(D.CUSTOMER_FOLLOWUPS),
                            created_at=at,
                        )
                    )
        if resolved_at and agent:
            self.s.add(
                TicketMessage(
                    ticket_id=t.id,
                    kind="system",
                    created_at=resolved_at,
                    body=f"Stav zmenený na {'vyriešený' if t.status == 'resolved' else 'uzavretý'}.",
                )
            )
            self.audit(
                resolved_at, agent.id, "ticket.status", "ticket", t.id, f"{t.number} vyriešený"
            )
        # email copy for email-channel tickets
        if t.channel == "email":
            dept = self.depts[code]
            key = f"th-{t.id}"
            self.s.add(
                Email(
                    thread_key=key,
                    direction="in",
                    folder="inbox",
                    mailbox_department_id=dept.id,
                    from_addr=f"{contact.name} <{contact.email}>",
                    to_addr=dept.mailbox,
                    subject=t.subject,
                    body=body,
                    read=t.status != "new",
                    company_id=t.company_id,
                    contact_id=contact.id,
                    ticket_id=t.id,
                    attachments=atts,
                    created_at=created,
                )
            )
            if first_resp and agent:
                self.s.add(
                    Email(
                        thread_key=key,
                        direction="out",
                        folder="sent",
                        mailbox_department_id=dept.id,
                        from_addr=f"{agent.name} <{dept.mailbox}>",
                        to_addr=contact.email,
                        subject=f"Re: {t.subject} [{t.number}]",
                        body=self.r.choice(D.REPLIES[code]),
                        read=True,
                        company_id=t.company_id,
                        contact_id=contact.id,
                        agent_id=agent.id,
                        ticket_id=t.id,
                        created_at=first_resp,
                    )
                )

    def loose_emails(self, n: int = 90) -> None:
        """Emails that are not (yet) tickets: questions, invoices, offers, newsletters."""
        subjects = {
            "SALES": [
                "Dopyt po cenovej ponuke",
                "Termín stretnutia",
                "Re: Ponuka na kávovary",
                "Otázka k prenájmu",
            ],
            "BILL": ["Faktúra č. 2026{n}", "Potvrdenie platby", "Otázka k vyúčtovaniu"],
            "CUST": [
                "Poďakovanie za rýchly servis",
                "Otázka k vernostnému programu",
                "Zmena otváracích hodín",
            ],
            "LOG": ["Kedy príde moja objednávka?", "Potvrdenie doručenia", "Vrátenie dielu"],
            "TECH": ["Návod na odvápnenie", "Termín prehliadky", "Fotky typového štítku"],
            "IT": ["Prístup do portálu", "Nový cenník do pokladnice", "Otázka k aktualizácii"],
        }
        bodies = [
            "Dobrý deň, posielam otázku, prosím o odpoveď do konca týždňa. Ďakujem.",
            "Dobrý deň, ďakujeme za včerajší servis, všetko funguje. Pekný deň.",
            "Dobrý deň, mohli by ste nám poslať aktuálny cenník? Zvažujeme rozšírenie.",
            "Dobrý deň, v prílohe posielam požadované dokumenty.",
        ]
        for _ in range(n):
            code = self.r.choice(list(subjects))
            dept = self.depts[code]
            company = self.r.choice(self.companies)
            contact = self.r.choice(self.contacts[company.id])
            created = self.past(DAYS / 2, 1.8)
            inbound = self.r.random() < 0.75
            subject = self.r.choice(subjects[code]).replace("{n}", str(self.r.randint(1000, 9999)))
            if inbound:
                fresh = (self.now - created).total_seconds() < 3 * 86400
                self.s.add(
                    Email(
                        thread_key=f"lx-{self.r.randint(10**6, 10**7)}",
                        direction="in",
                        folder="inbox" if fresh or self.r.random() < 0.3 else "archive",
                        mailbox_department_id=dept.id,
                        from_addr=f"{contact.name} <{contact.email}>",
                        to_addr=dept.mailbox,
                        subject=subject,
                        body=self.r.choice(bodies),
                        read=not fresh or self.r.random() < 0.4,
                        starred=self.r.random() < 0.08,
                        company_id=company.id,
                        contact_id=contact.id,
                        attachments=["dokument.pdf"] if self.r.random() < 0.2 else [],
                        created_at=created,
                    )
                )
            else:
                agent = self.r.choice(self.agents[code])
                self.s.add(
                    Email(
                        thread_key=f"lx-{self.r.randint(10**6, 10**7)}",
                        direction="out",
                        folder="sent",
                        mailbox_department_id=dept.id,
                        from_addr=f"{agent.name} <{dept.mailbox}>",
                        to_addr=contact.email,
                        subject=subject,
                        body=self.r.choice(bodies),
                        read=True,
                        company_id=company.id,
                        contact_id=contact.id,
                        agent_id=agent.id,
                        created_at=created,
                    )
                )
        self.s.flush()

    def sms_log(self, n: int = 260) -> None:
        open_or_recent = [t for t in self.ticket_list if (self.now - t.created_at).days < 30]
        for i in range(n):
            t = self.r.choice(open_or_recent)
            contact = self.s.get(Contact, t.contact_id)
            assert contact is not None
            dept_code = next(c for c, d in self.depts.items() if d.id == t.department_id)
            name, text = self.r.choice(D.SMS_TEXTS)
            body = text.format(
                date=(t.created_at + timedelta(days=1)).strftime("%d.%m."),
                ticket=t.number,
                order=f"OBJ-{self.r.randint(2600000, 2600999)}",
                invoice=f"FV2026{self.r.randint(1000, 9999)}",
            )
            created = t.created_at + timedelta(minutes=self.r.randint(5, 600))
            if created > self.now - timedelta(minutes=1):
                created = self.now - timedelta(minutes=self.r.randint(2, 50))
            phone = sms.normalize_phone(contact.phone)
            status = "delivered"
            err = None
            if self.r.random() < 0.05:
                status, err = "failed", "Účastník nedostupný u operátora"
            agent = self.r.choice(self.agents[dept_code])
            self.s.add(
                Sms(
                    direction="out",
                    phone=phone,
                    sender_id="VEKTRA",
                    body=body,
                    encoding=sms.encoding(body),
                    segments=sms.segments(body),
                    cost_eur=sms.price(body),
                    status=status,
                    error=err,
                    provider_ref=f"GW{500000 + i}",
                    company_id=t.company_id,
                    contact_id=contact.id,
                    agent_id=agent.id,
                    ticket_id=t.id,
                    campaign=None if name != "Upomienka" else "Upomienky",
                    created_at=created,
                    sent_at=created + timedelta(seconds=2),
                    delivered_at=created + timedelta(seconds=self.r.randint(3, 40))
                    if status == "delivered"
                    else None,
                )
            )
            if status == "delivered" and self.r.random() < 0.18:
                reply = self.r.choice(D.SMS_INBOUND)
                at = min(
                    created + timedelta(minutes=self.r.randint(1, 90)),
                    self.now - timedelta(minutes=1),
                )
                self.s.add(
                    Sms(
                        direction="in",
                        phone=phone,
                        sender_id=phone,
                        body=reply,
                        encoding=sms.encoding(reply),
                        segments=sms.segments(reply),
                        cost_eur=0.0,
                        status="received",
                        provider_ref=f"GW{700000 + i}",
                        company_id=t.company_id,
                        contact_id=contact.id,
                        ticket_id=t.id,
                        created_at=at,
                    )
                )
        self.s.flush()

    def calls(self, n: int = 420) -> None:
        for i in range(n):
            company = self.r.choice(self.companies)
            contact = self.r.choice(self.contacts[company.id])
            code = self.r.choices(list(self.depts), weights=[28, 30, 18, 12, 6, 6])[0]
            agent = self.r.choice(self.agents[code])
            direction = (
                "out"
                if code == "SALES" and self.r.random() < 0.7
                else self.r.choice(["in", "in", "out"])
            )
            outcome = self.r.choices(
                ["answered", "no_answer", "voicemail", "busy", "callback"],
                weights=[70, 10, 7, 5, 8] if direction == "out" else [88, 0, 0, 0, 12],
            )[0]
            if direction == "in" and outcome != "answered" and self.r.random() < 0.6:
                outcome = "missed"
            dur = self.r.randint(40, 900) if outcome == "answered" else self.r.randint(0, 35)
            linked = [
                t for t in self.ticket_list if t.company_id == company.id and t.channel == "phone"
            ]
            tk = self.r.choice(linked) if linked and self.r.random() < 0.5 else None
            started = tk.created_at if tk else self.past(DAYS, 1.5)
            notes_key = outcome if outcome in D.CALL_NOTES else "no_answer"
            self.s.add(
                Call(
                    direction=direction,
                    phone=contact.phone,
                    company_id=company.id,
                    contact_id=contact.id,
                    agent_id=agent.id if outcome != "missed" else None,
                    department_id=self.depts[code].id,
                    ticket_id=tk.id if tk else None,
                    started_at=started,
                    wait_s=self.r.randint(3, 240) if direction == "in" else 0,
                    duration_s=dur,
                    outcome=outcome,
                    notes=self.r.choice(D.CALL_NOTES[notes_key]) if outcome != "missed" else "",
                    recording=f"rec_{i:05d}.mp3" if outcome == "answered" else None,
                )
            )
        self.s.flush()

    # ---- sales and planning --------------------------------------------------------------
    def deals(self, n: int = 74) -> None:
        self.deal_list: list[Deal] = []
        sales = self.agents["SALES"]
        for _ in range(n):
            company = self.r.choice(self.companies)
            stage = self.r.choices(STAGES, weights=[14, 14, 12, 9, 13, 8])[0]
            created = self.past(120, 1.1)
            close = self.now + timedelta(days=self.r.randint(-20, 90))
            if stage in {"won", "lost"}:
                close = min(
                    created + timedelta(days=self.r.randint(5, 60)), self.now - timedelta(hours=3)
                )
            d = Deal(
                title=f"{self.r.choice(D.DEAL_TITLES)}, {company.name.split(' s.r.o.')[0].split(' a.s.')[0]}",
                company_id=company.id,
                contact_id=self.contacts[company.id][0].id,
                owner_id=company.owner_id or self.r.choice(sales).id,
                stage=stage,
                value=float(
                    self.r.choice([1800, 2400, 3900, 5200, 6800, 9500, 12400, 18600, 24000, 38500])
                ),
                probability=STAGE_PROB[stage],
                source=self.r.choice(D.DEAL_SOURCES),
                expected_close=close,
                lost_reason=self.r.choice(D.LOST_REASONS) if stage == "lost" else None,
                created_at=created,
                updated_at=max(created, self.now - timedelta(days=self.r.randint(0, 10))),
            )
            self.s.add(d)
            self.s.flush()
            self.deal_list.append(d)
            self.audit(
                created, d.owner_id, "deal.created", "deal", d.id, f"Obchod {d.title} založený"
            )
            if stage in {"won", "lost"}:
                self.audit(
                    close,
                    d.owner_id,
                    "deal.stage",
                    "deal",
                    d.id,
                    f"Obchod {d.title} {'vyhraný' if stage == 'won' else 'prehraný'}",
                )

    def coaching(self) -> None:
        """P8: reviewed sales calls with feedback tickets (rule engine, never a paid call)."""
        from crm.api.coaching import seed_reviews

        seed_reviews(self.s, self.r, self.now)

    def hiring(self) -> None:
        """P9: three open positions with candidates, screened by the rules (never a paid call)."""
        from crm.api.hiring import seed_hiring

        seed_hiring(self.s, self.r, self.now)

    def learning(self) -> None:
        """P10: quiz questions, learning paths with progress, questions asked to the bot."""
        from crm.api.learning import seed_learning

        seed_learning(self.s, self.r, self.now)

    def voice(self) -> None:
        """P11: calls to the virtual agent on the three lines, played through the rules."""
        from crm.api.voice import seed_voice

        seed_voice(self.s, self.r, self.now)

    def portal(self) -> None:
        """P12: equipment per company, who may sign in to the portal, paid invoices."""
        from crm.api.portal import seed_portal

        seed_portal(self.s, self.r, self.now)

    def finance(self) -> None:
        """Approvals, bank payments behind every paid invoice, reminders for late ones."""
        from crm.api.finance import seed_finance

        seed_finance(self.s, self.r, self.now)

    def tasks(self, n: int = 190) -> None:
        kinds = list(D.TASK_TITLES)
        for _ in range(n):
            agent = self.r.choice(self.all_agents)
            kind = self.r.choice(kinds)
            if kind == "meeting" and self.r.random() < 0.5:
                agent = self.r.choice(self.agents["SALES"])
            offset_h = self.r.choice(
                [-72, -30, -6, -2, 1, 2, 4, 6, 24, 26, 30, 48, 50, 72, 96, 120, 150]
            )
            due = (self.now + timedelta(hours=offset_h)).replace(
                minute=self.r.choice([0, 15, 30, 45]), second=0
            )
            due = due.replace(hour=min(max(due.hour, 8), 17))
            if due.weekday() >= 5:
                due += timedelta(days=7 - due.weekday())
            company = self.r.choice(self.companies)
            tk = (
                self.r.choice([t for t in self.ticket_list if t.status not in {"closed"}])
                if self.r.random() < 0.35
                else None
            )
            deal = (
                self.r.choice(self.deal_list)
                if kind in {"meeting", "follow_up"} and self.r.random() < 0.5
                else None
            )
            if tk:
                company = self.s.get(Company, tk.company_id) or company
            if deal:
                company = self.s.get(Company, deal.company_id) or company
            done = due < self.now and self.r.random() < 0.55
            self.s.add(
                Task(
                    title=self.r.choice(D.TASK_TITLES[kind]),
                    kind=kind,
                    due_at=due,
                    duration_min=60 if kind == "meeting" else 30,
                    done=done,
                    priority=self.r.choices(["low", "normal", "high"], weights=[2, 6, 2])[0],
                    assignee_id=agent.id,
                    company_id=company.id,
                    contact_id=self.contacts[company.id][0].id,
                    ticket_id=tk.id if tk else None,
                    deal_id=deal.id if deal else None,
                    created_at=due - timedelta(days=self.r.randint(1, 10)),
                )
            )
        self.s.flush()

    def knowledge(self) -> None:
        for code, cat, title, body in D.KB_ARTICLES:
            self.s.add(
                Article(
                    title=title,
                    category=cat,
                    department_id=self.depts[code].id,
                    body=body,
                    status="published" if self.r.random() < 0.9 else "draft",
                    visibility=self.r.choice(["internal", "internal", "public"]),
                    author_id=self.r.choice(self.agents[code]).id,
                    views=self.r.randint(12, 900),
                    helpful=self.r.randint(2, 80),
                    not_helpful=self.r.randint(0, 9),
                    updated_at=self.past(200, 1.0),
                )
            )
        self.s.flush()

    def views(self) -> None:
        shared: list[tuple[str, dict[str, Any]]] = [
            ("Nepridelené", {"assignee": "none", "status": ["new", "open"]}),
            ("Porušené SLA", {"sla": "breached", "status": ["new", "open", "pending", "on_hold"]}),
            ("Urgentné otvorené", {"priority": ["urgent"], "status": ["new", "open"]}),
            (
                "Premium zákazníci",
                {"tag": "premium", "status": ["new", "open", "pending", "on_hold"]},
            ),
            ("Eskalované", {"tag": "eskalované"}),
        ]
        for name, f in shared:
            self.s.add(
                SavedView(
                    name=name, owner_id=None, filters=f, created_at=self.now - timedelta(days=30)
                )
            )
        tech = self.agents["TECH"][1] if len(self.agents["TECH"]) > 1 else self.agents["TECH"][0]
        self.s.add(
            SavedView(
                name="Moje chladenie",
                owner_id=tech.id,
                filters={"category": "Porucha chladenia", "assignee": "me"},
                created_at=self.now - timedelta(days=10),
            )
        )

    def logins(self) -> None:
        for a in self.all_agents:
            for d in range(0, 5):
                at = (self.now - timedelta(days=d)).replace(
                    hour=self.r.randint(7, 9), minute=self.r.randint(0, 59)
                )
                if at < self.now and self.r.random() < 0.7:
                    self.audit(at, a.id, "auth.login", "agent", a.id, f"{a.name} sa prihlásil(a)")

    def run(self) -> None:
        self.org()
        self.rules()
        self.customers()
        self.tickets()
        self.loose_emails()
        self.sms_log()
        self.calls()
        self.deals()
        self.coaching()
        self.hiring()
        self.tasks()
        self.knowledge()
        self.learning()
        self.voice()
        self.portal()
        self.finance()
        self.views()
        self.logins()
        webhooks.seed_hooks(self.s, self.now)
        self.s.commit()


def seed(s: Session, *, seed: int = 7, now: datetime | None = None) -> None:
    from crm import clock

    hours.reset_default()  # the demo data always uses the default business hours
    with mail.suppressed():
        Seeder(s, seed, now or clock.now()).run()
