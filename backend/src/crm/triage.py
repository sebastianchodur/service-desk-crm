"""Triage of an inbound e-mail: department, category and priority.

Two engines with the same output:
- rules: the routing rules from Settings (first keyword found wins). Free and instant,
  but an e-mail without a known keyword falls to the customer centre as "Všeobecné".
- claude: one structured-output call. Used only when CRM_AI_ENABLED=1 and an Anthropic
  credential is set; any error falls back to the rules.

`backend/evals/run_triage_eval.py` measures both on hand-labelled e-mails.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, Field

from crm import seeddata as D

MODEL = os.environ.get("CRM_AI_MODEL", "claude-opus-5-5")
PRIORITIES = ("low", "normal", "high", "urgent")

DEPARTMENTS = {code: (name, desc) for code, name, _box, _ph, desc, _teams in D.DEPARTMENTS}
CATEGORIES: dict[str, list[str]] = {
    code: sorted({c[0] for c in scenarios}) for code, scenarios in D.TICKET_SCENARIOS.items()
}
for _code, _cats in CATEGORIES.items():
    if "Všeobecné" not in _cats:
        _cats.append("Všeobecné")
FALLBACK = ("CUST", "Všeobecné", "normal")

DeptCode = Literal["TECH", "CUST", "IT", "SALES", "BILL", "LOG"]
Priority = Literal["low", "normal", "high", "urgent"]


class TriageOut(BaseModel):
    department: DeptCode
    category: str = Field(description="One category from the list for the chosen department")
    priority: Priority
    reason: str = Field(description="One short sentence in Slovak: why this department")


@dataclass
class Result:
    department: str
    category: str
    priority: str
    reason: str
    engine: str  # "rules" | "claude"
    input_tokens: int = 0
    output_tokens: int = 0

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def ai_enabled() -> bool:
    return os.environ.get("CRM_AI_ENABLED") == "1" and bool(os.environ.get("ANTHROPIC_API_KEY"))


# ---- rules -----------------------------------------------------------------------------------
Rule = tuple[str, str, str, str]  # keyword, department code, category, priority


def by_rules(subject: str, body: str, rules: list[Rule]) -> Result:
    text = f"{subject} {body}".lower()
    for kw, code, cat, prio in rules:
        if kw.lower() in text:
            return Result(code, cat, prio, f"Pravidlo: v texte je „{kw}“.", "rules")
    code, cat, prio = FALLBACK
    return Result(code, cat, prio, "Žiadne pravidlo nesedí, ide na zákaznícke centrum.", "rules")


# ---- Claude ----------------------------------------------------------------------------------
def system_prompt() -> str:
    lines = [
        "Zatrieďuješ e-maily zákazníkov firmy Vektra Servis s.r.o. (servis a predaj",
        "gastro zariadení: kávovary, konvektomaty, chladenie, umývačky, pokladnice).",
        "Vyber jedno oddelenie, jednu kategóriu z jeho zoznamu a prioritu.",
        "",
        "Oddelenia:",
    ]
    for code, (name, desc) in DEPARTMENTS.items():
        lines.append(f"- {code} ({name}): {desc} Kategórie: {', '.join(CATEGORIES[code])}.")
    lines += [
        "",
        "Priorita:",
        "- urgent: prevádzka zákazníka stojí alebo hrozí škoda (nechladí, nefunguje pokladnica",
        "  a nemôže predávať, únik vody, výpadok celej prevádzky).",
        "- high: vážna porucha alebo reklamácia s dopadom, ale prevádzka beží obmedzene.",
        "- normal: bežná požiadavka, otázka, faktúra, dodávka.",
        "- low: informatívna správa, žiadosť bez termínu.",
        "",
        "Rozhoduje, čo zákazník potrebuje vyriešiť, nie slová, ktoré len spomenie.",
        "Keď je v e-maile viac tém, vyber tú, ktorá je pre zákazníka najnaliehavejšia.",
        "Dôvod napíš jednou krátkou vetou po slovensky.",
    ]
    return "\n".join(lines)


def by_claude(subject: str, body: str) -> Result:
    import anthropic

    client = anthropic.Anthropic()
    response = client.beta.messages.parse(
        model=MODEL,
        max_tokens=2000,
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=system_prompt(),
        messages=[{"role": "user", "content": f"Predmet: {subject}\n\n{body}"}],
        output_format=TriageOut,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise RuntimeError(f"no triage ({response.stop_reason})")
    out = response.parsed_output
    category = out.category if out.category in CATEGORIES[out.department] else "Všeobecné"
    return Result(
        out.department,
        category,
        out.priority,
        out.reason,
        "claude",
        response.usage.input_tokens,
        response.usage.output_tokens,
    )


def triage(subject: str, body: str, rules: list[Rule]) -> Result:
    """Claude when switched on, otherwise (or on any error) the rules."""
    if ai_enabled():
        try:
            return by_claude(subject, body)
        except Exception:  # API down, no credit, refusal: the rules still answer
            pass
    return by_rules(subject, body, rules)
