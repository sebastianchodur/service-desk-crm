"""P8 Sales call coaching: review a sales call and score the rep, fairly.

A review rates six parts of the call from 0 to 5 against one rubric. The call score
(0 to 100) is the weighted average of the parts that could be judged. A part that did
not happen (no objection was raised) is "nedá sa posúdiť" and its weight goes to the
others, so nobody loses points for something the customer never gave them a chance to do.

Fairness rules, the same for both engines:
- judge what the rep did, never the outcome: a lost deal can be a well-run call;
- every score needs evidence from the transcript;
- language, accent and grammar slips are not judged;
- the rep's overall score blends call quality (70 %) with closed-deal results (30 %),
  and the win rate is pulled toward the team average while a rep has few closed deals.

Two engines with the same output: rules (free, a set of transparent text checks) and
Claude (one structured-output call, only with CRM_AI_ENABLED=1 and a key; any error falls
back to the rules).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field

from crm.coaching_data import CUSTOMER, REP

MODEL = os.environ.get("CRM_AI_MODEL", "claude-opus-5-5")


@dataclass(frozen=True)
class Criterion:
    key: str
    label: str
    weight: int
    good: str  # what a 5 looks like, shown in the UI and given to Claude
    tip: str  # advice when the score is low


RUBRIC: list[Criterion] = [
    Criterion(
        "opening",
        "Otvorenie",
        10,
        "Predstaví sa menom a firmou, povie dôvod hovoru a overí, či má zákazník čas.",
        "Na začiatku povedzte meno, firmu a dôvod hovoru a spýtajte sa, či má zákazník teraz čas.",
    ),
    Criterion(
        "discovery",
        "Zisťovanie potrieb",
        25,
        "Kladie otvorené otázky (koľko, ako, čo vás trápi), počúva a nakoniec potreby zhrnie.",
        "Pred ponukou položte aspoň dve otvorené otázky a odpovede zákazníka zhrňte jednou vetou.",
    ),
    Criterion(
        "value",
        "Prínos pre zákazníka",
        20,
        "Spája ponuku s tým, čo zákazník povedal, a hovorí o jeho prínose, nie o parametroch.",
        "Namiesto zoznamu parametrov povedzte, čo konkrétne zákazník získa vzhľadom na to, čo vám povedal.",
    ),
    Criterion(
        "objection",
        "Práca s námietkou",
        15,
        "Prijme námietku bez hádky, doplňujúcou otázkou zistí, čo za ňou je, a odpovie na skutočný dôvod.",
        "Pri námietke najprv prejavte pochopenie a položte otázku, až potom odpovedajte. Zľava nie je prvá odpoveď.",
    ),
    Criterion(
        "next_step",
        "Dohodnutý ďalší krok",
        20,
        "Na konci navrhne konkrétny krok s dňom alebo časom a nechá si ho zákazníkom potvrdiť.",
        "Hovor ukončite konkrétnym krokom s dňom a časom (napr. „zavolám v piatok o 10:00“) a nechajte si ho potvrdiť.",
    ),
    Criterion(
        "talk_ratio",
        "Pomer reči",
        10,
        "Obchodník hovorí zhruba polovicu času alebo menej, zákazník má priestor.",
        "Dajte zákazníkovi viac priestoru: kratšie vety, viac otázok a pauza po odpovedi.",
    ),
]
WEIGHTS = {c.key: c.weight for c in RUBRIC}
LABELS = {c.key: c.label for c in RUBRIC}
QUALITY_SHARE = 0.7  # rep score: call quality vs closed-deal results
PRIOR_DEALS = 4  # win rate is shrunk toward the team rate as if the rep had 4 more deals
WINDOW = timedelta(days=90)


# ---- result type -----------------------------------------------------------------------------
@dataclass
class Review:
    criteria: list[dict[str, Any]]  # key, label, weight, score 0-5 or None, evidence, comment
    strengths: list[str]
    improvements: list[str]
    summary: str
    manager_note: str
    engine: str  # "rules" | "claude"
    score: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    extra: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.score = call_score(self.criteria)


def call_score(criteria: list[dict[str, Any]]) -> int:
    """Weighted average of the judged parts, 0-100. Unjudged parts give away their weight."""
    judged = [c for c in criteria if c.get("score") is not None]
    total_w = sum(WEIGHTS[c["key"]] for c in judged)
    if total_w == 0:
        return 0
    points: float = sum(WEIGHTS[c["key"]] * c["score"] / 5 for c in judged)
    return round(points / total_w * 100)


def parse(transcript: str) -> list[tuple[str, str]]:
    out = []
    for line in transcript.splitlines():
        who, _, text = line.partition(":")
        if text and who.strip() in (REP, CUSTOMER):
            out.append((who.strip(), text.strip()))
    return out


# ---- rules -----------------------------------------------------------------------------------
OPEN_Q = re.compile(r"\b(ak[ýáéí]|ako|čo|koľko|prečo|kedy|ktor[ýáéí]|ktoré)\b", re.I)
SUMMARY = re.compile(r"(ak tomu dobre rozumiem|ak to zhrniem|takže .{0,40}(ste|potrebujete))", re.I)
BENEFIT = re.compile(
    r"(takže|to znamená|nebude|vám (stačí|uvoľní|ušetr)|pri (vašom|vašich|\d+))", re.I
)
OBJECTION = re.compile(
    r"(drahé|lacnejš|neoplatí|oplatí|nemáme čas|prebrať so šéfom|zvažujeme|iná firma|konkurenc)",
    re.I,
)
EMPATHY = re.compile(r"\b(rozumiem|chápem)\b", re.I)
DISMISS = re.compile(r"(lepšie to už nebude|to je naša cena)", re.I)
DISCOUNT = re.compile(r"zľav", re.I)
WHEN = re.compile(
    r"(pondel|utor|stred|štvrt|piat|sobot|nedeľ|zajtra|dnes|o \d{1,2}[:.]\d{2}|do \w+)", re.I
)
CONFIRM_Q = re.compile(r"(platí\?|vyhovuje( vám)?( to)?\?)", re.I)
VAGUE_END = re.compile(r"(ozvite sa|premyslite)", re.I)


def _question(text: str) -> str:
    """The sentence that ends with the first question mark."""
    head = text.split("?")[0]
    return re.split(r"[.!]\s", head)[-1]


def _quote(text: str, n: int = 140) -> str:
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def by_rules(transcript: str) -> Review:
    lines = parse(transcript)
    rep_lines = [t for w, t in lines if w == REP]
    crit: dict[str, tuple[int | None, str, str]] = {}

    # opening
    first = rep_lines[0] if rep_lines else ""
    sc = 0
    sc += 2 if re.search(r"\btu \w+ \w+ z\b|\btu \w+,? vektra|volám sa", first, re.I) else 0
    sc += 1 if re.search(r"vektra", first, re.I) else 0
    sc += (
        1
        if re.search(r"volám,? (lebo|kvôli|ohľadom|o\b|po\b)|volám \w+ (o|po)\b", first, re.I)
        else 0
    )
    sc += 1 if re.search(r"máte (teraz )?(chvíľu|čas|\w+ minút)", first, re.I) else 0
    crit["opening"] = (
        min(sc, 5),
        _quote(first),
        "Predstavil sa, povedal dôvod a overil čas."
        if sc >= 4
        else "Chýba časť otvorenia: meno, dôvod hovoru alebo otázka na čas.",
    )

    # discovery: open questions before the first value statement, and a summary
    body = rep_lines[1:]  # the opening is judged on its own above
    questions = [t for t in body if "?" in t]
    open_q = [t for t in questions if OPEN_Q.search(_question(t))]
    summary = next((t for t in body if SUMMARY.search(t)), None)
    sc = min(5, 2 * len(open_q) + (1 if summary else 0))
    if not questions:
        sc = 0
    elif not open_q:
        sc = 1
    crit["discovery"] = (
        sc,
        _quote(
            summary
            or (
                open_q[0]
                if open_q
                else (questions[0] if questions else max(body or [first], key=len))
            )
        ),
        f"Otvorené otázky: {len(open_q)}" + (", potreby zhrnul." if summary else ", bez zhrnutia."),
    )

    # value
    benefit = next(
        (
            t
            for t in body
            if BENEFIT.search(t) and "?" not in t and not DISMISS.search(t) and t != summary
        ),
        None,
    )
    plain = next((t for t in body[:-1] if "?" not in t and t != summary), "")
    dump = next((t for t in body if t.count(",") >= 4), None)
    if benefit and summary:
        sc, note = 5, "Ponuku spojil s tým, čo zákazník povedal."
    elif benefit:
        sc, note = 4, "Hovoril o prínose, menej o konkrétnej situácii zákazníka."
    elif dump:
        sc, note = 1, "Vymenoval parametre bez väzby na potreby zákazníka."
    else:
        sc, note = 2, "Prínos zostal všeobecný."
    crit["value"] = (sc, _quote(benefit or dump or plain), note)

    # objection: only if the customer raised one
    idx = next((i for i, (w, t) in enumerate(lines) if w == CUSTOMER and OBJECTION.search(t)), None)
    if idx is None:
        crit["objection"] = (None, "", "Zákazník nevzniesol námietku, nedá sa posúdiť.")
    else:
        reply = next((t for w, t in lines[idx + 1 :] if w == REP), "")
        if DISMISS.search(reply):
            sc, note = 0, "Námietku odbil, nezistil, čo za ňou je."
        elif EMPATHY.search(reply) and "?" in reply:
            sc, note = 5, "Prijal námietku a otázkou zistil skutočný dôvod."
        elif DISCOUNT.search(reply):
            sc, note = 2, "Hneď ponúkol zľavu, dôvod námietky nezisťoval."
        elif EMPATHY.search(reply):
            sc, note = 3, "Prejavil pochopenie, ale nezisťoval dôvod."
        else:
            sc, note = 1, "Na námietku reagoval len čiastočne."
        crit["objection"] = (sc, _quote(reply), note)

    # next step: the last rep line
    last = rep_lines[-1] if rep_lines else ""
    if VAGUE_END.search(last):
        sc, note = 0, "Ďalší krok nechal na zákazníkovi."
    else:
        sc = (3 if WHEN.search(last) else 1) + (1 if CONFIRM_Q.search(last) else 0)
        confirmed = (
            lines and lines[-1][0] == CUSTOMER and re.search(r"\b(áno|platí)\b", lines[-1][1], re.I)
        )
        sc += 1 if confirmed and sc >= 3 else 0
        note = (
            "Konkrétny krok s termínom, zákazník potvrdil."
            if sc >= 4
            else "Krok bez konkrétneho termínu."
            if sc <= 2
            else "Krok s termínom, bez potvrdenia."
        )
    crit["next_step"] = (min(sc, 5), _quote(last), note)

    # talk ratio
    rep_words = sum(len(t.split()) for w, t in lines if w == REP)
    all_words = sum(len(t.split()) for _w, t in lines) or 1
    share = rep_words / all_words
    sc = 5 if share <= 0.72 else 4 if share <= 0.8 else 2 if share <= 0.88 else 1
    crit["talk_ratio"] = (
        sc,
        f"Obchodník hovoril {round(share * 100)} % slov.",
        "Zákazník mal dosť priestoru." if sc >= 4 else "Obchodník hovoril väčšinu času.",
    )

    criteria = [
        {
            "key": c.key,
            "label": c.label,
            "weight": c.weight,
            "score": crit[c.key][0],
            "evidence": crit[c.key][1],
            "comment": crit[c.key][2] or c.good,
        }
        for c in RUBRIC
    ]
    return _finish(criteria, "rules", share=share)


def _finish(criteria: list[dict[str, Any]], engine: str, **extra: Any) -> Review:
    judged = [c for c in criteria if c["score"] is not None]
    best = sorted(judged, key=lambda c: (-c["score"], -c["weight"]))
    worst = sorted(judged, key=lambda c: (c["score"], -c["weight"]))
    strengths = [f"{c['label']}: {c['comment']}" for c in best[:2] if c["score"] >= 4]
    improvements = [
        next(r.tip for r in RUBRIC if r.key == c["key"]) for c in worst[:2] if c["score"] <= 3
    ]
    score = call_score(criteria)
    summary = (
        f"Hovor dostal {score} zo 100. "
        + (f"Najsilnejšie: {best[0]['label'].lower()}. " if best and best[0]["score"] >= 4 else "")
        + (
            f"Najviac sa oplatí zlepšiť: {worst[0]['label'].lower()}."
            if worst and worst[0]["score"] <= 3
            else ""
        )
    ).strip()
    manager_note = (
        f"Na koučing: {worst[0]['label'].lower()} ({worst[0]['score']}/5)."
        if worst and worst[0]["score"] <= 2
        else "Bez potreby zásahu."
    )
    return Review(criteria, strengths, improvements, summary, manager_note, engine, extra=extra)


# ---- Claude ----------------------------------------------------------------------------------
class CriterionOut(BaseModel):
    key: str = Field(description="One of: " + ", ".join(WEIGHTS))
    score: int | None = Field(description="0 to 5, or null when the call gave no chance to show it")
    evidence: str = Field(description="A short quote of the rep from the transcript")
    comment: str = Field(description="One sentence in Slovak: why this score")


class ReviewOut(BaseModel):
    criteria: list[CriterionOut]
    strengths: list[str] = Field(description="1 to 3 concrete strengths, in Slovak")
    improvements: list[str] = Field(
        description="1 to 3 concrete, actionable improvements, in Slovak"
    )
    summary: str = Field(description="Two sentences in Slovak for the rep")
    manager_note: str = Field(description="One sentence in Slovak for the sales manager")


def system_prompt() -> str:
    lines = [
        "Hodnotíš obchodné hovory firmy Vektra Servis s.r.o. (predaj a servis gastro",
        "zariadení). Výsledok dostane obchodník ako spätnú väzbu a jeho vedúci ako podklad",
        "na koučing. Hodnoť férovo a rovnako pre každého.",
        "",
        "Kritériá, každé 0 až 5 (5 = presne takto):",
    ]
    for c in RUBRIC:
        lines.append(f"- {c.key} ({c.label}, váha {c.weight}): {c.good}")
    lines += [
        "",
        "Pravidlá:",
        "- Hodnoť len to, čo urobil obchodník. Nie výsledok hovoru, náladu ani rozpočet zákazníka.",
        "- Ku každému skóre daj krátky citát obchodníka z prepisu. Bez dôkazu nedávaj vysoké skóre.",
        "- Keď hovor nedal príležitosť (napr. zákazník nemal námietku), daj score null.",
        "- Nehodnoť prízvuk, nárečie, gramatiku ani štýl reči.",
        "- Silné stránky aj zlepšenia buď konkrétne a s odkazom na hovor. Zlepšenie musí byť",
        "  niečo, čo obchodník môže urobiť v ďalšom hovore.",
        "- Píš po slovensky, vecne a s rešpektom.",
    ]
    return "\n".join(lines)


def by_claude(transcript: str, scenario_label: str) -> Review:
    import anthropic

    client = anthropic.Anthropic()
    response = client.beta.messages.parse(
        model=MODEL,
        max_tokens=4000,
        output_config={"effort": "medium"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=system_prompt(),
        messages=[
            {"role": "user", "content": f"Typ hovoru: {scenario_label}\n\nPrepis:\n{transcript}"}
        ],
        output_format=ReviewOut,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise RuntimeError(f"no review ({response.stop_reason})")
    out = response.parsed_output
    given = {c.key: c for c in out.criteria if c.key in WEIGHTS}
    if len(given) != len(RUBRIC):
        raise RuntimeError("review is missing criteria")
    criteria = [
        {
            "key": c.key,
            "label": c.label,
            "weight": c.weight,
            "score": None
            if given[c.key].score is None
            else max(0, min(5, given[c.key].score or 0)),
            "evidence": _quote(given[c.key].evidence, 200),
            "comment": given[c.key].comment,
        }
        for c in RUBRIC
    ]
    return Review(
        criteria,
        out.strengths[:3],
        out.improvements[:3],
        out.summary,
        out.manager_note,
        "claude",
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
    )


def ai_enabled() -> bool:
    return os.environ.get("CRM_AI_ENABLED") == "1" and bool(os.environ.get("ANTHROPIC_API_KEY"))


def review(transcript: str, scenario_label: str, *, use_ai: bool | None = None) -> Review:
    """Claude when switched on, otherwise (or on any error) the rules."""
    if ai_enabled() if use_ai is None else use_ai:
        try:
            return by_claude(transcript, scenario_label)
        except Exception:  # API down, no credit, refusal: the rules still answer
            pass
    return by_rules(transcript)


# ---- rep score -------------------------------------------------------------------------------
def rep_score(
    reviews: list[tuple[datetime, int]],
    won: int,
    lost: int,
    team_win_rate: float,
    now: datetime,
) -> dict[str, Any]:
    """Quality from the last 90 days of reviews, results from closed deals, blended 70/30."""
    recent = [sc for at, sc in reviews if at >= now - WINDOW]
    quality = round(sum(recent) / len(recent)) if recent else None
    closed = won + lost
    win_rate = (won + PRIOR_DEALS * team_win_rate) / (closed + PRIOR_DEALS)
    results = round(win_rate * 100)
    overall = (
        None if quality is None else round(QUALITY_SHARE * quality + (1 - QUALITY_SHARE) * results)
    )
    return {
        "score": overall,
        "quality": quality,
        "results": results,
        "reviews_90d": len(recent),
        "won": won,
        "lost": lost,
        "raw_win_rate": round(won / closed * 100) if closed else None,
    }


def feedback_text(r: Review, scenario_label: str, company: str) -> str:
    """The ticket body the rep receives."""
    out = [
        f"Spätná väzba k hovoru: {scenario_label}, {company}",
        f"Skóre hovoru: {r.score}/100",
        "",
    ]
    out.append(r.summary)
    if r.strengths:
        out += ["", "Čo sa podarilo:"] + [f"- {x}" for x in r.strengths]
    if r.improvements:
        out += ["", "Na čo sa zamerať v ďalšom hovore:"] + [f"- {x}" for x in r.improvements]
    out += ["", "Hodnotenie po častiach:"]
    for c in r.criteria:
        sc = "nedá sa posúdiť" if c["score"] is None else f"{c['score']}/5"
        out.append(f"- {c['label']} ({c['weight']} %): {sc}. {c['comment']}")
    engine = "Claude" if r.engine == "claude" else "pravidlá bez AI"
    out += ["", f"Hodnotil(i): {engine}. Hodnotí sa priebeh hovoru, nie jeho výsledok."]
    return "\n".join(out)
