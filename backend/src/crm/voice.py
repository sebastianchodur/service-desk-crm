"""P11 voice agent: one phone number, three lines, a virtual agent until it cannot help.

The caller picks a line (1 customer line, 2 sales, 3 technical support). The agent answers
from the CRM (orders, invoices, the knowledge base) and can place an order. Whenever it
cannot move the call forward, or the caller asks for a person, it hands the call to a person
in the right department with a summary, so the caller does not have to repeat anything.

Two engines, like the rest of the CRM: the rules below (free, used for the demo) and Claude
with tool use (`CRM_AI_ENABLED=1`). Any Claude error falls back to the rules. The phone and
the voice are simulated: the browser does speech to text and text to speech, the server only
sees text. This module knows nothing about the database; `Tools` is the CRM side.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from crm.learning import fold, terms

MODEL = os.environ.get("CRM_AI_MODEL", "claude-opus-5-5")
PHONE = "+421 2 3300 4400"  # made up, like every number in the demo
MAX_FAILS = 2  # two answers the agent does not have -> a person


@dataclass(frozen=True)
class Line:
    key: str
    digit: str
    name: str
    dept: str  # department code that takes over
    does: str


LINES = [
    Line(
        "customer",
        "1",
        "Zákaznícka linka",
        "CUST",
        "faktúry, objednávky, zmluvy a otázky k produktom",
    ),
    Line("sales", "2", "Predaj", "SALES", "nová objednávka tovaru a cenník"),
    Line("tech", "3", "Technická podpora", "TECH", "poruchy, chybové kódy, prepojenie na technika"),
]
BY_KEY = {ln.key: ln for ln in LINES}
MENU = (
    "Dobrý deň, dovolali ste sa do Vektra Servis. Odpovedá vám virtuálny asistent, hovor "
    "zaznamenávame. Zákaznícka linka: jednotka. Predaj: dvojka. Technická podpora: trojka. "
    "Kedykoľvek môžete povedať: chcem hovoriť s človekom."
)
ORDER_STATUS = {
    "new": "prijatá, pripravujeme ju",
    "shipped": "odoslaná, je na ceste",
    "delivered": "doručená",
    "invoiced": "doručená a vyfakturovaná",
    "returned": "vrátená",
}

HUMAN = re.compile(
    r"\b(clovek\w*|operator\w*|specialist\w*|kolegu|kolegyn\w*|ziveho|zivu|prepoj\w*)\b"
)
BYE = re.compile(r"\b(dovidenia|dopocutia|zbohom|nic viac|uz nic|to bolo vsetko)\b")
YES = re.compile(r"^\W*(ano|hej|jasne|ok|dobre|potvrdzujem|suhlasim|presne|pomohlo|v poriadku)\b")
NO = re.compile(r"^\W*(nie|nepomohlo|stale|nefunguje|ani)\b")
DANGER = re.compile(
    r"\b(dym\w*|iskr\w*|plyn\w*|hori|horia|zapach spalen\w*|dymi|kopne|kopol|elektrin\w* ran\w*)\b"
)
DONE = re.compile(
    r"\b(to je vsetko|to je zatial vsetko|nic viac|staci|hotovo|nie dakujem|to bude vsetko)\b"
)
ORDER_NO = re.compile(r"\b(?:obj|objednavk\w*|cislo)\W*(\d{6,8})\b")
NUMBER_WORDS = {
    "jeden": 1,
    "jedna": 1,
    "jedno": 1,
    "dva": 2,
    "dve": 2,
    "tri": 3,
    "styri": 4,
    "pat": 5,
    "sest": 6,
    "desat": 10,
}
GENERIC = {"servi", "prace", "techn", "balen", "prena"}  # stems too common to pick a product


class Tools(Protocol):
    """What the agent can look up or do in the CRM. Every method returns plain data."""

    def caller(self) -> dict[str, Any] | None: ...  # company, contact, tier; None if unknown
    def find_company(self, text: str) -> dict[str, Any] | None: ...
    def orders(self, number: str | None) -> list[dict[str, Any]]: ...
    def knowledge(self, question: str) -> dict[str, Any]: ...  # answered, text, source
    def catalog(self) -> list[dict[str, Any]]: ...  # name, price
    def create_order(self, items: list[dict[str, Any]]) -> dict[str, Any]: ...  # number, total
    def transfer(self, reason: str, summary: str) -> dict[str, Any]: ...  # agent, department


@dataclass
class Reply:
    text: str
    status: str = "active"  # active | resolved | ordered | transferred | ended
    actions: list[dict[str, Any]] = field(default_factory=list)  # tool calls, for the transcript
    engine: str = "rules"


def greeting(line: Line, caller: dict[str, Any] | None) -> str:
    who = f" Vidím, že voláte z firmy {caller['company'].rstrip('.')}." if caller else ""
    return f"{line.name}.{who} S čím vám môžem pomôcť?"


def eur(x: float) -> str:
    return f"{x:,.2f}".replace(",", " ").replace(".", ",") + " eur"


# ---- rules ---------------------------------------------------------------------------------
def summary_of(history: list[tuple[str, str]], reason: str) -> str:
    said = [t for r, t in history if r == "caller"][-3:]
    return f"{reason}. Volajúci povedal: " + " / ".join(said) if said else reason


def hand_over(
    tools: Tools, history: list[tuple[str, str]], reason: str, actions: list[dict[str, Any]]
) -> Reply:
    who = tools.transfer(reason, summary_of(history, reason))
    actions.append({"tool": "transfer", "input": {"reason": reason}, "output": who})
    return Reply(
        f"Prepájam vás na kolegu {who['agent']} z oddelenia {who['department']}. "
        "Zhrnul som mu, o čo ide, nebudete to musieť opakovať.",
        "transferred",
        actions,
    )


def match_products(text: str, catalog: list[dict[str, Any]]) -> list[tuple[dict[str, Any], int]]:
    """Products the caller named, with the quantity said right before the product word."""
    words = re.findall(r"[a-z0-9]+", fold(text))
    said = set(terms(text))
    out = []
    for item in catalog:
        own = [w for w in terms(item["name"]) if w not in GENERIC and not w.isdigit()]
        if not own or not said & set(own):
            continue
        qty = 1
        for i, w in enumerate(words):
            if i > 0 and any(w[:4] == stem[:4] for stem in own):
                prev = (
                    words[i - 1]
                    if words[i - 1] not in ("ks", "kusy", "kusov", "x")
                    else words[i - 2]
                    if i > 1
                    else ""
                )
                qty = (
                    int(prev)
                    if prev.isdigit() and 0 < int(prev) <= 50
                    else NUMBER_WORDS.get(prev, qty)
                )
                break
        out.append((item, qty))
    return out


def by_rules(
    line: Line, text: str, state: dict[str, Any], history: list[tuple[str, str]], tools: Tools
) -> Reply:
    t = fold(text).strip()
    actions: list[dict[str, Any]] = []
    if HUMAN.search(t):
        return hand_over(tools, history, "Volajúci chce hovoriť s človekom", actions)
    if line.key == "tech" and DANGER.search(t):
        hand = hand_over(tools, history, "Možné nebezpečenstvo (dym, iskrenie, plyn)", actions)
        hand.text = "Zariadenie prosím hneď vypnite a odpojte, nič na ňom neskúšajte. " + hand.text
        return hand
    if line.key == "sales":
        return sales(t, text, state, history, tools, actions)
    awaiting = state.pop("awaiting", None)
    if awaiting == "helped":
        if YES.search(t):
            state["helped"] = True
            return Reply("Som rád, že to pomohlo. Potrebujete ešte niečo?", "active", actions)
        if NO.search(t):
            return hand_over(tools, history, "Rada asistenta nepomohla", actions)
    if BYE.search(t) or (state.get("helped") and NO.search(t)):
        return Reply(
            "Ďakujem za zavolanie, pekný deň. Dovidenia.",
            "resolved" if state.get("helped") else "ended",
            actions,
        )
    if awaiting == "order_no" and (m := re.search(r"\d{6,8}", t)):
        return order_info(f"obj {m.group(0)}", state, tools, actions)
    if line.key == "customer" and (
        ORDER_NO.search(t) or re.search(r"faktur|objednav|platb|zasielk|dorucen|balik", t)
    ):
        return order_info(t, state, tools, actions)
    kb = tools.knowledge(text)
    actions.append(
        {
            "tool": "knowledge",
            "input": {"question": text},
            "output": {"answered": kb["answered"], "source": kb.get("source")},
        }
    )
    if kb["answered"]:
        state["awaiting"] = "helped"
        return Reply(f"{kb['text']} Pomohlo vám to?", "active", actions)
    state["fails"] = state.get("fails", 0) + 1
    if state["fails"] >= MAX_FAILS:
        why = (
            "Asistent nemá v podkladoch radu k tejto poruche"
            if line.key == "tech"
            else "Asistent dvakrát nevedel odpovedať"
        )
        return hand_over(tools, history, why, actions)
    if line.key == "tech":
        return Reply(
            "K tomu nemám v podkladoch radu. Povedzte mi prosím typ zariadenia a kód chyby z displeja, "
            "alebo vás hneď prepojím na technika.",
            "active",
            actions,
        )
    return Reply(
        "Toto v našich podkladoch nemám. Skúste to povedať inak, alebo vás prepojím na kolegu.",
        "active",
        actions,
    )


def order_info(t: str, state: dict[str, Any], tools: Tools, actions: list[dict[str, Any]]) -> Reply:
    m = ORDER_NO.search(t)
    number = f"OBJ-{m.group(1)}" if m else None
    if number is None and tools.caller() is None:
        state["awaiting"] = "order_no"
        return Reply(
            "Povedzte mi prosím číslo objednávky, je na faktúre, napríklad OBJ 2600123.",
            "active",
            actions,
        )
    rows = tools.orders(number)
    actions.append({"tool": "orders", "input": {"number": number}, "output": rows})
    if not rows:
        state["fails"] = state.get("fails", 0) + 1
        return Reply(
            "Takú objednávku nevidím. Skontrolujte prosím číslo, alebo vás prepojím na kolegu.",
            "active",
            actions,
        )
    parts = []
    for o in rows[:3]:
        s = f"Objednávka {o['number']} z {o['date']}: {o['summary']}, {eur(o['total'])}, {ORDER_STATUS.get(o['status'], o['status'])}."
        if o["status"] == "invoiced":
            s += f" Faktúra je splatná {o['due']}."
        parts.append(s)
    state["awaiting"] = "helped"
    return Reply(" ".join(parts) + " Pomohlo vám to?", "active", actions)


def sales(
    t: str,
    text: str,
    state: dict[str, Any],
    history: list[tuple[str, str]],
    tools: Tools,
    actions: list[dict[str, Any]],
) -> Reply:
    cart: list[dict[str, Any]] = state.setdefault("cart", [])
    awaiting = state.pop("awaiting", None)
    if re.search(r"\bzlav|\bzľav|lepsiu cenu|individualn", t):
        return hand_over(tools, history, "Volajúci chce zľavu alebo individuálnu cenu", actions)
    if awaiting == "company":
        co = tools.find_company(text)
        actions.append({"tool": "find_company", "input": {"text": text}, "output": co})
        if not co:
            state["awaiting"] = "company"
            state["fails"] = state.get("fails", 0) + 1
            if state["fails"] >= MAX_FAILS:
                return hand_over(tools, history, "Asistent nenašiel firmu volajúceho", actions)
            return Reply(
                "Takú firmu v systéme nevidím. Povedzte prosím presný názov alebo IČO.",
                "active",
                actions,
            )
        state["company"] = co["company"]
        return Reply(f"Ďakujem, {co['company']}. Čo si želáte objednať?", "active", actions)
    if awaiting == "confirm":
        if YES.search(t):
            order = tools.create_order(cart)
            actions.append({"tool": "create_order", "input": {"items": cart}, "output": order})
            state["helped"] = True
            return Reply(
                f"Objednávka {order['number']} je vytvorená, spolu {eur(order['total'])} bez DPH. "
                "Potvrdenie vám príde e-mailom. Ďakujeme a pekný deň.",
                "ordered",
                actions,
            )
        state["cart"] = []
        return Reply(
            "Dobre, objednávku som zrušil. Čo mám objednať namiesto toho?", "active", actions
        )
    if BYE.search(t) and not cart:
        return Reply("Ďakujem za zavolanie, dovidenia.", "ended", actions)
    if tools.caller() is None and not state.get("company"):
        state["awaiting"] = "company"
        state["pending_text"] = text
        return Reply(
            "Rád vám pripravím objednávku. Pre ktorú firmu ju robíme? Povedzte názov.",
            "active",
            actions,
        )
    if state.get("pending_text"):
        text = state.pop("pending_text") + " " + text
    catalog = tools.catalog()
    found = match_products(text, catalog)
    if re.search(r"kolko stoj|cena|cennik|co ponukate|co mate", t) and not DONE.search(t):
        if found:
            return Reply(
                " ".join(f"{i['name']} stojí {eur(i['price'])} bez DPH." for i, _ in found),
                "active",
                actions,
            )
        top = ", ".join(i["name"] for i in catalog[:5])
        return Reply(f"Máme napríklad: {top}. Čo vás zaujíma?", "active", actions)
    if found:
        for item, qty in found:
            cart.append({"name": item["name"], "qty": qty, "price": item["price"]})
        said = ", ".join(f"{q} krát {i['name']}" for i, q in found)
        return Reply(f"Pridal som: {said}. Ešte niečo, alebo je to všetko?", "active", actions)
    if DONE.search(t) or (NO.search(t) and cart):
        if not cart:
            return Reply("Zatiaľ nemám nič v objednávke. Čo si želáte objednať?", "active", actions)
        lines = ", ".join(f"{c['qty']} krát {c['name']}" for c in cart)
        total = sum(c["qty"] * c["price"] for c in cart)
        state["awaiting"] = "confirm"
        return Reply(
            f"Zhrniem: {lines}, spolu {eur(total)} bez DPH. Mám objednávku potvrdiť?",
            "active",
            actions,
        )
    state["fails"] = state.get("fails", 0) + 1
    if state["fails"] >= MAX_FAILS:
        return hand_over(tools, history, "Asistent nerozumel, čo chce volajúci objednať", actions)
    return Reply(
        "Tento tovar v cenníku nenachádzam. Povedzte prosím názov inak, alebo vás prepojím na obchodníka.",
        "active",
        actions,
    )


# ---- Claude with tool use --------------------------------------------------------------------
TOOL_DEFS: dict[str, dict[str, Any]] = {
    "orders": {
        "name": "orders",
        "description": "Objednávky a faktúry volajúceho. Bez čísla vráti posledné tri objednávky identifikovanej firmy.",
        "input_schema": {
            "type": "object",
            "properties": {"number": {"type": "string", "description": "napr. OBJ-2600123"}},
        },
    },
    "knowledge": {
        "name": "knowledge",
        "description": "Vyhľadá odpoveď v znalostnej báze firmy (poruchy, chybové kódy, zmluvy, postupy). Odpovedaj len z toho, čo vráti.",
        "input_schema": {
            "type": "object",
            "properties": {"question": {"type": "string"}},
            "required": ["question"],
        },
    },
    "find_company": {
        "name": "find_company",
        "description": "Nájde firmu zákazníka podľa názvu alebo IČO, keď volajúci nie je identifikovaný podľa čísla.",
        "input_schema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    "catalog": {
        "name": "catalog",
        "description": "Cenník tovaru, ktorý sa dá objednať, s cenami bez DPH.",
        "input_schema": {"type": "object", "properties": {}},
    },
    "create_order": {
        "name": "create_order",
        "description": "Vytvorí objednávku. Volaj len po tom, čo si volajúcemu zhrnul položky a cenu a on jasne povedal áno.",
        "input_schema": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"name": {"type": "string"}, "qty": {"type": "integer"}},
                        "required": ["name", "qty"],
                    },
                },
                "confirmed_by_caller": {"type": "boolean"},
            },
            "required": ["items", "confirmed_by_caller"],
        },
    },
    "transfer": {
        "name": "transfer",
        "description": "Prepojí hovor na človeka z oddelenia tejto linky. Použi, keď volajúci chce človeka, keď nevieš pomôcť alebo rada nepomohla.",
        "input_schema": {
            "type": "object",
            "properties": {
                "reason": {"type": "string"},
                "summary": {"type": "string", "description": "2-3 vety pre kolegu"},
            },
            "required": ["reason", "summary"],
        },
    },
    "end_call": {
        "name": "end_call",
        "description": "Ukončí hovor, keď je vec vybavená a volajúci sa rozlúčil.",
        "input_schema": {
            "type": "object",
            "properties": {"resolved": {"type": "boolean"}},
            "required": ["resolved"],
        },
    },
}
LINE_TOOLS = {
    "customer": ["orders", "knowledge", "find_company", "transfer", "end_call"],
    "sales": ["catalog", "find_company", "create_order", "orders", "transfer", "end_call"],
    "tech": ["knowledge", "transfer", "end_call"],
}
SYSTEM = """Si hlasový asistent firmy Vektra Servis (predaj a servis gastro zariadení) na linke: {line} ({does}).
Hovoríš po telefóne, takže odpovedaj po slovensky, krátko (najviac dve vety), bez odrážok a bez formátovania.
Volajúci: {caller}

Pravidlá:
- Fakty ber len z nástrojov. Nič si nevymýšľaj: ceny, stavy objednávok ani technické rady.
- Keď nástroj odpoveď nemá, povedz to a ponúkni prepojenie na kolegu.
- Na človeka prepoj hneď, keď o to volajúci požiada, keď sa dvakrát nepohnete ďalej, keď rada nepomohla,
  pri zľave a pri čomkoľvek nebezpečnom (dym, iskrenie, únik plynu: najprv povedz, nech zariadenie vypne).
- Objednávku vytvor až po zhrnutí položiek a ceny a jasnom súhlase volajúceho.
- Neopakuj osobné údaje a nepýtaj sa na heslá ani čísla kariet."""


def run_tool(
    name: str, args: dict[str, Any], tools: Tools, catalog_prices: dict[str, float]
) -> dict[str, Any]:
    if name == "orders":
        return {"orders": tools.orders(args.get("number") or None)}
    if name == "knowledge":
        return tools.knowledge(str(args.get("question", "")))
    if name == "find_company":
        return tools.find_company(str(args.get("text", ""))) or {"found": False}
    if name == "catalog":
        return {"items": tools.catalog()}
    if name == "create_order":
        if not args.get("confirmed_by_caller"):
            return {"error": "Najprv zhrň objednávku a počkaj na súhlas volajúceho."}
        items = [
            {"name": i["name"], "qty": int(i.get("qty", 1)), "price": catalog_prices[i["name"]]}
            for i in args.get("items", [])
            if i.get("name") in catalog_prices
        ]
        return tools.create_order(items) if items else {"error": "Položky nie sú v cenníku."}
    if name == "transfer":
        return tools.transfer(str(args.get("reason", "")), str(args.get("summary", "")))
    if name == "end_call":
        return {"ok": True}
    return {"error": f"unknown tool {name}"}


def to_messages(history: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """The transcript as alternating user/assistant text, starting with the caller."""
    msgs: list[dict[str, Any]] = [{"role": "user", "content": "(Hovor sa začal.)"}]
    for role, text in history:
        r = "user" if role == "caller" else "assistant"
        if msgs[-1]["role"] == r:
            msgs[-1]["content"] += "\n" + text
        else:
            msgs.append({"role": r, "content": text})
    return msgs


def by_claude(
    line: Line, history: list[tuple[str, str]], tools: Tools, client: Any = None
) -> Reply:
    """A manual tool-use loop for one caller turn. The transcript is resent as text each turn."""
    if client is None:
        import anthropic

        client = anthropic.Anthropic()
    who = tools.caller()
    caller = (
        f"{who['contact']} z firmy {who['company']} (zmluva {who['tier']})"
        if who
        else "neidentifikované číslo"
    )
    prices = {i["name"]: i["price"] for i in tools.catalog()}
    msgs = to_messages(history)
    actions: list[dict[str, Any]] = []
    status = "active"
    for _ in range(6):
        r = client.beta.messages.create(
            model=MODEL,
            max_tokens=2000,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=SYSTEM.format(line=line.name, does=line.does, caller=caller),
            tools=[TOOL_DEFS[n] for n in LINE_TOOLS[line.key]],
            messages=msgs,
        )
        if r.stop_reason == "refusal":
            raise RuntimeError("refusal")
        msgs.append(
            {"role": "assistant", "content": r.content}
        )  # thinking blocks kept as they came
        uses = [b for b in r.content if b.type == "tool_use"]
        if not uses:
            text = " ".join(b.text for b in r.content if b.type == "text").strip()
            if not text:
                raise RuntimeError(f"empty reply ({r.stop_reason})")
            return Reply(text, status, actions, "claude")
        results = []
        for u in uses:
            out = run_tool(u.name, dict(u.input), tools, prices)
            actions.append({"tool": u.name, "input": dict(u.input), "output": out})
            if u.name == "transfer" and "error" not in out:
                status = "transferred"
            elif u.name == "create_order" and "error" not in out and status == "active":
                status = "ordered"
            elif u.name == "end_call" and status == "active":
                status = "resolved" if u.input.get("resolved") else "ended"
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": u.id,
                    "content": json.dumps(out, ensure_ascii=False, default=str),
                }
            )
        msgs.append({"role": "user", "content": results})
    raise RuntimeError("too many tool steps")


def ai_enabled() -> bool:
    return os.environ.get("CRM_AI_ENABLED") == "1" and bool(os.environ.get("ANTHROPIC_API_KEY"))


def respond(
    line: Line,
    text: str,
    state: dict[str, Any],
    history: list[tuple[str, str]],
    tools: Tools,
    *,
    use_ai: bool | None = None,
    client: Any = None,
) -> Reply:
    """One caller turn. `history` already ends with what the caller just said."""
    if ai_enabled() if use_ai is None else use_ai:
        try:
            return by_claude(line, history, tools, client)
        except Exception:
            pass
    return by_rules(line, text, state, history, tools)
