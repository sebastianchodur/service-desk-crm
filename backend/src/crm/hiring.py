"""P9 hiring: compare a CV with the criteria of a position, fairly, and prepare the interview.

The screener only suggests. It sorts candidates and shows, for every criterion, a quote
from the CV, but it never rejects anyone: moving a candidate to "rejected" needs a person
and a written reason. Under the EU AI Act, AI that ranks job applicants is a high-risk use,
so the human decision and the evidence for every point are part of the design.

Fairness rules, the same for both engines:
- the CV is anonymized first: name, contact data, date of birth, address and nationality
  are removed before anything is judged;
- only the criteria of the position count, each with a quote from the CV as evidence;
- a gap between jobs, the school's name or the way the CV is written are not judged;
- a missing hard requirement is flagged for the person, not used to reject.

Two engines with the same output: rules (free, transparent text checks) and Claude (one
structured-output call, only with CRM_AI_ENABLED=1 and a key; any error falls back to rules).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field

from crm.hiring_data import SHORT, THIS_YEAR, Crit, Job

MODEL = os.environ.get("CRM_AI_MODEL", "claude-opus-5-5")
LEVEL_LABEL = {2: "spĺňa", 1: "čiastočne", 0: "nenašlo sa"}
RATING_LABEL = {1: "nespĺňa", 2: "slabšie", 3: "spĺňa", 4: "výborne"}
RECOMMENDATION = {
    "strong_no": "Určite nie",
    "no": "Skôr nie",
    "yes": "Skôr áno",
    "strong_yes": "Určite áno",
}
PERSONAL = re.compile(
    r"^(meno|e-mail|email|telefón|tel\.|mobil|dátum narodenia|narodená?|vek|adresa|bydlisko|"
    r"štátna príslušnosť|národnosť|rodinný stav|pohlavie|foto)\b",
    re.IGNORECASE,
)
PHONE = re.compile(r"\+?\d[\d ]{8,}\d")
RANGE = re.compile(r"(\d{4})\s*[–-]\s*(\d{4}|súčasnosť|teraz|dnes)", re.IGNORECASE)


def anonymize(cv: str, name: str | None = None) -> str:
    """Drop personal lines (name, contact, birth date, address, nationality) and the name."""
    out = []
    for line in cv.splitlines():
        if PERSONAL.match(line.strip()) or "@" in line or PHONE.search(line):
            continue
        out.append(line)
    text = "\n".join(out).strip()
    if name:
        for part in name.split():
            if len(part) > 2:
                text = re.sub(rf"\b{re.escape(part)}\b", "[meno]", text)
    return text


def _lines(text: str) -> list[str]:
    return [
        ln.strip().lstrip("-• ").strip()
        for ln in text.splitlines()
        if ln.strip() and not ln.strip().endswith(":")
    ]


def _years(line: str) -> int:
    total = 0
    for a, b in RANGE.findall(line):
        end = int(b) if b.isdigit() else THIS_YEAR
        total += max(0, end - int(a))
    m = re.search(r"(\d+)\s*(rok|roky|rokov)\b", line)
    if m and not total:
        total = int(m.group(1))
    return total


@dataclass
class Screening:
    criteria: list[dict[str, Any]]  # key, label, must, weight, level 0-2, evidence, comment
    score: int
    missing_musts: list[str]
    summary: str
    engine: str
    input_tokens: int = 0
    output_tokens: int = 0
    extra: dict[str, Any] = field(default_factory=dict)


def match_score(criteria: list[dict[str, Any]]) -> int:
    total = sum(c["weight"] for c in criteria)
    return round(sum(c["weight"] * c["level"] / 2 for c in criteria) / total * 100) if total else 0


def _finish(job: Job, criteria: list[dict[str, Any]], engine: str, **extra: Any) -> Screening:
    score = match_score(criteria)
    missing = [c["label"] for c in criteria if c["must"] and c["level"] == 0]

    def names(level: int, must_only: bool = False) -> str:
        return ", ".join(
            SHORT.get(c["key"], c["label"])
            for c in criteria
            if c["level"] == level and (c["must"] or not must_only)
        )

    parts = [f"Zhoda s požiadavkami {score} zo 100."]
    if met := names(2):
        parts.append(f"Spĺňa: {met}.")
    if gone := names(0, must_only=True):
        parts.append(f"V životopise chýba povinné: {gone}.")
    if unsure := names(1, must_only=True):
        parts.append(f"Overiť na pohovore: {unsure}.")
    parts.append("Rozhoduje človek, toto je len návrh.")
    return Screening(criteria, score, missing, " ".join(parts), engine, extra=extra)


def _crit_row(c: Crit, level: int, evidence: str, comment: str) -> dict[str, Any]:
    return {
        "key": c.key,
        "label": c.label,
        "must": c.must,
        "weight": c.weight,
        "level": level,
        "evidence": evidence[:220],
        "comment": comment,
    }


def by_rules(job: Job, cv: str) -> Screening:
    lines = _lines(cv)
    rows = []
    for c in job.criteria:
        if c.domain:
            # only job lines with a period count; "I am looking for a technician job" is not practice
            hits = [
                ln
                for ln in lines
                if re.search(c.domain, ln, re.IGNORECASE)
                and (RANGE.search(ln) or re.search(r"\d+\s*(rok|roky|rokov)\b", ln))
            ]
            years = sum(_years(ln) for ln in hits)
            level = 2 if hits and years >= c.min_years else 1 if hits else 0
            note = (
                f"Prax v odbore: {years} r. (požiadavka {c.min_years} r.)."
                if hits
                else "Prax v odbore sa v životopise nenašla."
            )
            rows.append(_crit_row(c, level, hits[0] if hits else "", note))
            continue
        strong = next((ln for ln in lines if re.search(c.strong, ln, re.IGNORECASE)), None)
        partial = next((ln for ln in lines if re.search(c.partial, ln, re.IGNORECASE)), None)
        if strong:
            rows.append(_crit_row(c, 2, strong, c.good))
        elif partial:
            rows.append(_crit_row(c, 1, partial, "Čiastočne, treba overiť na pohovore."))
        else:
            rows.append(_crit_row(c, 0, "", "V životopise sa k tomu nič nenašlo."))
    return _finish(job, rows, "rules")


# ---- Claude ----------------------------------------------------------------------------------
class CritOut(BaseModel):
    key: str = Field(description="The criterion key")
    level: int = Field(description="2 meets it, 1 partly or unclear, 0 nothing in the CV")
    evidence: str = Field(description="A short quote from the CV, empty when level is 0")
    comment: str = Field(description="One sentence in Slovak: why this level")


class ScreenOut(BaseModel):
    criteria: list[CritOut]


def system_prompt(job: Job) -> str:
    lines = [
        f"Porovnávaš anonymizovaný životopis s požiadavkami na pozíciu „{job.title}“ vo firme",
        "Vektra Servis s.r.o. (predaj a servis gastro zariadení). Výsledok je len návrh pre",
        "človeka, ktorý rozhoduje. Nikoho nezamietaš.",
        "",
        "Kritériá (kľúč: čo znamená „spĺňa“):",
    ]
    for c in job.criteria:
        extra = f", aspoň {c.min_years} r. praxe" if c.min_years else ""
        lines.append(f"- {c.key} ({'povinné' if c.must else 'výhoda'}{extra}): {c.good}")
    lines += [
        "",
        "Pravidlá:",
        "- Hodnoť len tieto kritériá, nič iné. Každé: 2 spĺňa, 1 čiastočne alebo nejasne, 0 nič.",
        "- Ku každému kritériu s úrovňou 1 alebo 2 daj krátky citát zo životopisu.",
        "- Nehodnoť ani neodvodzuj vek, pohlavie, pôvod, rodinný stav, zdravie ani adresu.",
        "- Prestávka medzi zamestnaniami, názov školy a štýl písania sa nehodnotia.",
        "- Pri praxi počítaj roky z uvedených období; keď chýbajú, daj 1 a napíš, čo overiť.",
        "- Komentár píš po slovensky, vecne, jednou vetou.",
    ]
    return "\n".join(lines)


def by_claude(job: Job, cv: str) -> Screening:
    import anthropic

    client = anthropic.Anthropic()
    response = client.beta.messages.parse(
        model=MODEL,
        max_tokens=3000,
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=system_prompt(job),
        messages=[{"role": "user", "content": f"Životopis:\n{cv}"}],
        output_format=ScreenOut,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise RuntimeError(f"no screening ({response.stop_reason})")
    given = {c.key: c for c in response.parsed_output.criteria}
    if any(c.key not in given for c in job.criteria):
        raise RuntimeError("screening is missing criteria")
    rows = [
        _crit_row(
            c, max(0, min(2, given[c.key].level)), given[c.key].evidence, given[c.key].comment
        )
        for c in job.criteria
    ]
    s = _finish(job, rows, "claude")
    s.input_tokens = response.usage.input_tokens
    s.output_tokens = response.usage.output_tokens
    return s


def ai_enabled() -> bool:
    return os.environ.get("CRM_AI_ENABLED") == "1" and bool(os.environ.get("ANTHROPIC_API_KEY"))


def screen(job: Job, cv: str, *, name: str | None = None, use_ai: bool | None = None) -> Screening:
    """Anonymize, then Claude when switched on, otherwise (or on any error) the rules."""
    blind = anonymize(cv, name)
    if ai_enabled() if use_ai is None else use_ai:
        try:
            return by_claude(job, blind)
        except Exception:  # API down, no credit, refusal: the rules still answer
            pass
    return by_rules(job, blind)


# ---- interview -------------------------------------------------------------------------------
def interview_kit(job: Job, screening: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The same questions for every candidate, plus a check where the CV says too little."""
    level = {c["key"]: c["level"] for c in screening}
    kit = []
    for c in job.criteria:
        lv = level.get(c.key, 0)
        kit.append(
            {
                "key": c.key,
                "label": c.label,
                "must": c.must,
                "question": c.question,
                "listen_for": c.listen_for,
                "check": None
                if lv == 2
                else f"Životopis to {'len čiastočne dokladá' if lv == 1 else 'nedokladá'}. Overte: {c.good.lower()}",
            }
        )
    return kit


def summarize_scorecards(job: Job, cards: list[dict[str, Any]]) -> dict[str, Any]:
    """Average rating per criterion (1-4) and how the interviewers recommend."""
    per: dict[str, list[int]] = {c.key: [] for c in job.criteria}
    recs: dict[str, int] = dict.fromkeys(RECOMMENDATION, 0)
    for card in cards:
        for k, v in card["ratings"].items():
            if k in per and v:
                per[k].append(int(v))
        recs[card["recommendation"]] = recs.get(card["recommendation"], 0) + 1
    avg = {k: round(sum(v) / len(v), 1) for k, v in per.items() if v}
    return {
        "count": len(cards),
        "average": round(sum(avg.values()) / len(avg), 1) if avg else None,
        "by_criterion": avg,
        "recommendations": recs,
        "split": len([r for r, n in recs.items() if n]) > 1
        and (recs["strong_no"] + recs["no"]) > 0
        and (recs["yes"] + recs["strong_yes"]) > 0,
    }
