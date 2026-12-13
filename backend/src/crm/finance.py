"""Finance rules without a database: reading a bank statement, matching payments to invoices,
and who approves what.

Matching works like an accountant does it, from the surest clue to the weakest:
1. the variable symbol (VS) of an open invoice, in its own column or written in the message;
2. the account the company paid from before, with the exact amount of one open invoice;
3. the payer's name and the exact amount: only a suggestion, a person confirms it;
4. the exact amount alone, if exactly one open invoice has it: also only a suggestion.
Anything else waits for a person. A payment is never booked on a guess.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime

CENT = 0.005

# ---- bank statement ---------------------------------------------------------------------------
# The CSV most Slovak internet banking exports look like: semicolons, decimal comma, d.m.yyyy.
COLUMNS = {
    "datum": "date",
    "suma": "amount",
    "mena": "currency",
    "vs": "vs",
    "variabilny symbol": "vs",
    "protiucet": "iban",
    "nazov protistrany": "name",
    "sprava pre prijimatela": "message",
    "sprava": "message",
    "referencia": "ref",
}


@dataclass
class Line:
    booked_at: datetime
    amount: float
    currency: str = "EUR"
    vs: str = ""
    iban: str = ""
    name: str = ""
    message: str = ""
    ref: str = ""

    @property
    def key(self) -> str:
        """The same transaction imported twice must give the same key."""
        raw = self.ref or "|".join(
            [
                self.booked_at.date().isoformat(),
                f"{self.amount:.2f}",
                self.vs,
                self.iban,
                self.message,
            ]
        )
        return hashlib.sha256(raw.encode()).hexdigest()


def plain(text: str) -> str:
    """Lowercase, no diacritics: 'Dátum' -> 'datum'."""
    t = unicodedata.normalize("NFKD", text.strip().lower())
    return "".join(ch for ch in t if not unicodedata.combining(ch))


def parse_amount(text: str) -> float:
    t = text.strip().replace(" ", "").replace(" ", "").replace("EUR", "").replace("€", "")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")  # 1.234,50 -> 1234.50
    return round(float(t), 2)


def parse_date(text: str) -> datetime:
    t = text.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", t):
        return datetime.fromisoformat(t[:10])
    d, m, y = (int(x) for x in re.split(r"[./]", t.replace(" ", ""))[:3])
    return datetime(y, m, d)


def digits(text: str) -> str:
    return re.sub(r"\D", "", text).lstrip("0")


def parse_statement(content: str) -> tuple[list[Line], list[str]]:
    """Lines it could read and a list of problems (row number + what is wrong)."""
    text = content.lstrip("﻿")
    first = text.splitlines()[0] if text.strip() else ""
    delim = ";" if first.count(";") >= first.count(",") else ","
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    if not rows:
        return [], ["Súbor je prázdny."]
    head = [COLUMNS.get(plain(h), "") for h in rows[0]]
    missing = [n for n in ("date", "amount") if n not in head]
    if missing:
        return [], ["Chýba stĺpec Dátum alebo Suma. Prvý riadok musí byť hlavička výpisu."]
    lines: list[Line] = []
    problems: list[str] = []
    for i, row in enumerate(rows[1:], start=2):
        if not any(c.strip() for c in row):
            continue
        rec = {head[j]: row[j].strip() for j in range(min(len(head), len(row))) if head[j]}
        try:
            lines.append(
                Line(
                    booked_at=parse_date(rec["date"]),
                    amount=parse_amount(rec["amount"]),
                    currency=(rec.get("currency") or "EUR").upper(),
                    vs=digits(rec.get("vs", "")),
                    iban=rec.get("iban", "").replace(" ", "").upper(),
                    name=rec.get("name", ""),
                    message=rec.get("message", ""),
                    ref=rec.get("ref", ""),
                )
            )
        except (ValueError, KeyError, IndexError):
            problems.append(f"Riadok {i}: neviem prečítať dátum alebo sumu.")
    return lines, problems


# ---- matching ---------------------------------------------------------------------------------
@dataclass
class OpenInvoice:
    order_id: int
    vs: str
    company_id: int
    company: str
    remaining: float
    iban: str | None = None


@dataclass
class OpenPayable:
    approval_id: int
    vs: str
    supplier: str
    amount: float


@dataclass
class Match:
    status: str  # matched | partial | overpaid | suggested | unmatched | ignored | outgoing
    rule: str = ""  # vs | vs_in_message | iban_amount | name_amount | amount | payable
    order_id: int | None = None
    approval_id: int | None = None
    note: str = ""
    difference: float = 0.0


RULE_TEXT = {
    "vs": "podľa variabilného symbolu",
    "vs_in_message": "variabilný symbol v správe pre prijímateľa",
    "iban_amount": "podľa účtu, z ktorého firma platila predtým, a sumy",
    "name_amount": "podľa názvu platiteľa a sumy",
    "amount": "len podľa sumy",
    "payable": "úhrada schválenej faktúry dodávateľa",
    "manual": "spárované ručne",
}

LEGAL = re.compile(r"\b(s ?r ?o|spol|a ?s|k ?s|v ?o ?s|sro|as|z ?s|se)\b")
FEES = re.compile(r"poplatok|vedenie uctu|uroky|urok\b")


def name_words(name: str) -> set[str]:
    t = LEGAL.sub(" ", re.sub(r"[^a-z0-9 ]", " ", plain(name)))
    return {w for w in t.split() if len(w) >= 4}


def same_payer(a: str, b: str) -> bool:
    return bool(name_words(a) & name_words(b))


def vs_in_message(message: str, known: set[str]) -> str:
    for token in re.findall(r"\d{4,10}", message):
        vs = str(token).lstrip("0")
        if vs in known:
            return vs
    return ""


def by_amount(invoices: list[OpenInvoice], amount: float) -> list[OpenInvoice]:
    return [i for i in invoices if abs(i.remaining - amount) < CENT]


def match(p: Line, invoices: list[OpenInvoice], payables: list[OpenPayable] | None = None) -> Match:
    """Decide what one statement line pays. Pure: the caller books the result."""
    if p.currency != "EUR":
        return Match("unmatched", note=f"Platba v mene {p.currency}, treba prepočet.")
    if p.amount < 0:
        return match_outgoing(p, payables or [])
    if FEES.search(plain(p.name + " " + p.message)):
        return Match("ignored", note="Úroky alebo poplatok banky, nie je to úhrada faktúry.")
    by_vs = {i.vs: i for i in invoices}
    vs, rule = (
        (p.vs, "vs") if p.vs in by_vs else (vs_in_message(p.message, set(by_vs)), "vs_in_message")
    )
    if vs:
        inv = by_vs[vs]
        diff = round(p.amount - inv.remaining, 2)
        if abs(diff) < CENT:
            return Match("matched", rule, inv.order_id)
        if diff < 0:
            return Match(
                "partial", rule, inv.order_id, note=f"Chýba ešte {-diff:.2f} €.", difference=diff
            )
        return Match(
            "overpaid", rule, inv.order_id, note=f"Preplatok {diff:.2f} €.", difference=diff
        )
    wrong_vs = f"Variabilný symbol {p.vs} nepatrí žiadnej otvorenej faktúre. " if p.vs else ""
    if p.iban:
        known = [i for i in by_amount(invoices, p.amount) if i.iban and i.iban == p.iban]
        if len(known) == 1:
            return Match("matched", "iban_amount", known[0].order_id, note=wrong_vs.strip())
    named = [i for i in by_amount(invoices, p.amount) if same_payer(p.name, i.company)]
    if len(named) == 1:
        return Match("suggested", "name_amount", named[0].order_id, note=wrong_vs.strip())
    same = by_amount(invoices, p.amount)
    if len(same) == 1:
        return Match(
            "suggested", "amount", same[0].order_id, note=wrong_vs + "Zhoduje sa len suma."
        )
    if len(same) > 1:
        return Match("unmatched", note=wrong_vs + f"Túto sumu má {len(same)} otvorených faktúr.")
    return Match("unmatched", note=wrong_vs + "Nenašla sa faktúra s touto sumou ani symbolom.")


def match_outgoing(p: Line, payables: list[OpenPayable]) -> Match:
    if FEES.search(plain(p.name + " " + p.message)):
        return Match("ignored", note="Poplatok banke.")
    amount = -p.amount
    for a in payables:
        if a.vs and a.vs == p.vs and abs(a.amount - amount) < CENT:
            return Match("outgoing", "payable", approval_id=a.approval_id)
    for a in payables:
        if abs(a.amount - amount) < CENT and same_payer(p.name, a.supplier):
            return Match("outgoing", "payable", approval_id=a.approval_id)
    return Match(
        "unmatched", note="Odchádzajúca platba bez schválenej faktúry. Over, kto ju zadal."
    )


# ---- approvals --------------------------------------------------------------------------------
# Limits in EUR, inclusive of VAT. Above the first one accounting checks it, above the second
# the management signs too. A credit note gives money back to a customer, so accounting
# always sees it.
FINANCE_LIMIT = 1000.0
BOARD_LIMIT = 5000.0
STUCK_DAYS = 2
DUE_SOON_DAYS = 3

KIND = {
    "supplier_invoice": "Faktúra dodávateľa",
    "expense": "Výdavok",
    "credit_note": "Dobropis zákazníkovi",
}


@dataclass
class Person:
    id: int
    name: str


@dataclass
class Org:
    """Who holds which role. head_of: department id -> its head."""

    head_of: dict[int, Person]
    finance: Person  # head of accounting
    board: Person  # management (admin)
    deputy: Person  # stands in when the board member asks for themselves
    labels: dict[str, str] = field(
        default_factory=lambda: {
            "head": "Vedúci oddelenia",
            "finance": "Fakturácia",
            "board": "Vedenie firmy",
        }
    )


def approval_steps(
    kind: str, amount: float, department_id: int, requester_id: int, org: Org
) -> list[dict[str, object]]:
    """The approval chain. Nobody approves their own request and nobody signs twice."""
    wanted: list[tuple[str, Person]] = [("head", org.head_of[department_id])]
    if kind == "credit_note" or amount > FINANCE_LIMIT:
        wanted.append(("finance", org.finance))
    if amount > BOARD_LIMIT:
        wanted.append(("board", org.board))
    steps: list[dict[str, object]] = []
    used = {requester_id}
    for role, person in wanted:
        if person.id in used:
            # The step goes one level up: to the management, or to its deputy when the
            # management itself asks. Someone who already signs is not asked twice.
            alt = org.deputy if org.board.id == requester_id else org.board
            if alt.id in used:
                continue
            person, role = alt, ("deputy" if alt is org.deputy else "board")
        used.add(person.id)
        steps.append(
            {
                "label": org.labels.get(role, "Zástup vedenia"),
                "approver_id": person.id,
                "decision": None,
                "at": None,
                "comment": "",
            }
        )
    return steps


def euro(v: float) -> str:
    return f"{v:,.0f}".replace(",", " ") + " €"


def rules_text() -> list[str]:
    return [
        "Každú žiadosť schvaľuje vedúci oddelenia, ktoré ju podalo.",
        f"Nad {euro(FINANCE_LIMIT)} ju kontroluje aj Fakturácia, dobropis vždy.",
        f"Nad {euro(BOARD_LIMIT)} ju podpisuje aj vedenie firmy.",
        "Nikto neschvaľuje vlastnú žiadosť: jeho krok prejde o úroveň vyššie.",
        "Zamietnutie musí mať dôvod. Žiadateľ ho dostane spolu so zamietnutím.",
        f"Žiadosť, ktorá čaká na jedného človeka viac ako {STUCK_DAYS} dni, je označená ako zaseknutá.",
    ]
