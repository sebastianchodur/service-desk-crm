"""P10 learning bot: answers from the knowledge base with a source, quizzes, spaced repetition.

The bot only answers from published knowledge base articles and always names the article.
When no article fits, it says so instead of guessing, and the question becomes a knowledge
gap the supervisor sees: that is how the knowledge base learns what it is missing.

Two engines with the same output: rules (BM25 search + the best sentences of the best
article, free) and Claude (writes the answer only from the articles the search found, only
with CRM_AI_ENABLED=1 and a key; any error falls back to the rules).
"""

from __future__ import annotations

import math
import os
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field

MODEL = os.environ.get("CRM_AI_MODEL", "claude-opus-5-5")
# Leitner boxes: after a right answer a question comes back later and later; a wrong one goes back to box 1.
BOX_DAYS = {1: 1, 2: 3, 3: 7, 4: 30}
LEARNED_BOX = 4
STOP = set(
    [
        "a",
        "aj",
        "ako",
        "ale",
        "alebo",
        "ani",
        "ak",
        "aby",
        "by",
        "co",
        "čo",
        "do",
        "ho",
        "i",
        "je",
        "ju",
        "k",
        "ked",
        "keď",
        "kde",
        "kedy",
        "kto",
        "ktory",
        "ktorý",
        "ktora",
        "ktorá",
        "ma",
        "má",
        "mam",
        "mám",
        "mi",
        "mne",
        "na",
        "nad",
        "nie",
        "o",
        "od",
        "po",
        "pod",
        "pre",
        "pri",
        "s",
        "sa",
        "si",
        "so",
        "su",
        "sú",
        "ta",
        "tak",
        "to",
        "tu",
        "u",
        "v",
        "vo",
        "z",
        "za",
        "ze",
        "že",
        "treba",
        "musi",
        "musí",
        "mozem",
        "môžem",
        "mozeme",
        "môžeme",
        "moze",
        "môže",
        "ake",
        "aké",
        "aky",
        "aký",
        "aka",
        "aká",
        "kolko",
        "koľko",
        "dlho",
        "preco",
        "prečo",
        "zakaznik",
        "zákazník",
        "zakaznika",
        "zákazníka",
        "zákazníkovi",
        "robit",
        "robiť",
        "urobit",
        "urobiť",
        "mam",
    ]
)


def fold(text: str) -> str:
    """Lower case without diacritics, so 'Údržba' and 'udrzba' match."""
    return "".join(
        c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c)
    )


STOP_F = {fold(w) for w in STOP}


def terms(text: str) -> list[str]:
    """Words cut to a 5-letter stem: 'reklamácia', 'reklamáciu', 'reklamácie' -> 'rekla'."""
    out = []
    for w in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", fold(text)):
        if w in STOP_F or (len(w) < 3 and not any(ch.isdigit() for ch in w)):
            continue
        out.append(w if any(ch.isdigit() for ch in w) else w[:5])
    return out


@dataclass
class Doc:
    id: int
    title: str
    body: str
    department: str = ""
    words: list[str] = field(default_factory=list)


@dataclass
class Hit:
    doc: Doc
    score: float
    coverage: float  # share of the question's words found in the article


class Index:
    """BM25 over title (counted twice) and body."""

    K1, B = 1.4, 0.75

    def __init__(self, docs: list[Doc]) -> None:
        for d in docs:
            d.words = terms(d.title) * 2 + terms(d.body)
        self.docs = docs
        self.avg = sum(len(d.words) for d in docs) / len(docs) if docs else 1.0
        df: dict[str, int] = {}
        for d in docs:
            for w in set(d.words):
                df[w] = df.get(w, 0) + 1
        n = len(docs)
        self.idf = {w: math.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in df.items()}

    def weight(self, w: str) -> float:
        n = len(self.docs)
        return self.idf.get(w, math.log(1 + (n + 0.5) / 0.5))

    def search(self, question: str, k: int = 3) -> list[Hit]:
        q = list(dict.fromkeys(terms(question)))
        hits = []
        for d in self.docs:
            score, found = 0.0, 0
            for w in q:
                tf = d.words.count(w)
                if not tf:
                    continue
                found += 1
                norm = (
                    tf
                    * (self.K1 + 1)
                    / (tf + self.K1 * (1 - self.B + self.B * len(d.words) / self.avg))
                )
                score += self.idf.get(w, 0.0) * norm
            if score > 0:
                # coverage weighted by rarity: a word no article contains ("úraz", "fritéza") weighs most
                cov = sum(self.weight(w) for w in q if w in d.words) / sum(
                    self.weight(w) for w in q
                )
                hits.append(Hit(d, round(score, 2), round(cov, 2)))
        return sorted(hits, key=lambda h: -h.score)[:k]


# The best article must match the question (BM25 score) and cover most of its important
# words (coverage weighted by rarity). Below either, the bot says "I don't know".
# Set on the eval questions (see evals/run_learning_eval.py).
MIN_SCORE, MIN_COVERAGE = 4.0, 0.15


def sentences(body: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", body.strip())
    return [p.strip() for p in parts if len(p.strip()) > 2]


@dataclass
class Answer:
    answered: bool
    text: str
    sources: list[dict[str, Any]]  # id, title, quote
    engine: str
    input_tokens: int = 0
    output_tokens: int = 0


NO_ANSWER = (
    "Toto v znalostnej báze nie je, preto nehádam. Otázku som zapísal ako medzeru v znalostiach, "
    "vedúci oddelenia ju uvidí. Zatiaľ sa opýtajte skúsenejšieho kolegu."
)


def by_rules(index: Index, question: str) -> Answer:
    hits = index.search(question)
    if not hits or hits[0].score < MIN_SCORE or hits[0].coverage < MIN_COVERAGE:
        return Answer(False, NO_ANSWER, [], "rules")
    best = hits[0].doc
    q = set(terms(question))
    ranked = sorted(sentences(best.body), key=lambda s: -len(q & set(terms(s))))
    best_overlap = len(q & set(terms(ranked[0]))) if ranked else 0
    picked = ranked[:1] + [
        s for s in ranked[1:2] if best_overlap >= 2 and len(q & set(terms(s))) >= best_overlap
    ]
    picked.sort(key=lambda s: best.body.find(s))  # keep the article's order
    text = " ".join(picked)
    return Answer(True, text, [{"id": best.id, "title": best.title, "quote": text}], "rules")


class AnswerOut(BaseModel):
    answered: bool = Field(description="False when the articles do not contain the answer")
    answer: str = Field(description="Two or three sentences in Slovak, only from the articles")
    article_ids: list[int] = Field(description="Ids of the articles the answer comes from")
    quote: str = Field(description="The sentence from the main article that supports the answer")


SYSTEM = """Si učiaci bot servisnej firmy Vektra Servis (predaj a servis gastro zariadení).
Odpovedáš zamestnancom na otázky výhradne z článkov znalostnej bázy, ktoré dostaneš.

Pravidlá:
- Použi len informácie z článkov. Nič nedopĺňaj z vlastných vedomostí.
- Keď články odpoveď neobsahujú, nastav answered=false a answer nechaj prázdne.
- Odpovedz po slovensky, dvomi až tromi vetami, vecne, s číslami presne ako v článku.
- Uveď id článkov, z ktorých odpoveď pochádza, a jednu podpornú vetu z hlavného článku."""


def by_claude(index: Index, question: str) -> Answer:
    import anthropic

    hits = index.search(question, k=4)
    if not hits:
        return Answer(False, NO_ANSWER, [], "claude")
    context = "\n\n".join(f"[{h.doc.id}] {h.doc.title}\n{h.doc.body}" for h in hits)
    client = anthropic.Anthropic()
    r = client.beta.messages.parse(
        model=MODEL,
        max_tokens=1500,
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=SYSTEM,
        messages=[{"role": "user", "content": f"Články:\n{context}\n\nOtázka: {question}"}],
        output_format=AnswerOut,
    )
    if r.stop_reason == "refusal" or r.parsed_output is None:
        raise RuntimeError(f"no answer ({r.stop_reason})")
    out = r.parsed_output
    known = {h.doc.id: h.doc for h in hits}
    ids = [i for i in out.article_ids if i in known]
    if not out.answered or not ids:
        a = Answer(False, NO_ANSWER, [], "claude")
    else:
        sources = [
            {"id": i, "title": known[i].title, "quote": out.quote if n == 0 else ""}
            for n, i in enumerate(ids)
        ]
        a = Answer(True, out.answer, sources, "claude")
    a.input_tokens, a.output_tokens = r.usage.input_tokens, r.usage.output_tokens
    return a


def ai_enabled() -> bool:
    return os.environ.get("CRM_AI_ENABLED") == "1" and bool(os.environ.get("ANTHROPIC_API_KEY"))


def answer(index: Index, question: str, *, use_ai: bool | None = None) -> Answer:
    if ai_enabled() if use_ai is None else use_ai:
        try:
            return by_claude(index, question)
        except Exception:  # API down, no credit, refusal: the search still answers
            pass
    return by_rules(index, question)


# ---- quiz drafting with Claude (optional) ---------------------------------------------------
class DraftQ(BaseModel):
    question: str
    right: str
    wrong: list[str] = Field(description="Exactly three plausible wrong answers")


class DraftOut(BaseModel):
    questions: list[DraftQ]


def draft_questions(title: str, body: str, n: int = 2) -> list[DraftQ]:
    """Claude drafts quiz questions; a person sees them marked 'Claude' and can delete them."""
    import anthropic

    client = anthropic.Anthropic()
    r = client.beta.messages.parse(
        model=MODEL,
        max_tokens=1500,
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=(
            "Píšeš kvízové otázky pre zaškolenie zamestnancov. Každá otázka sa musí dať zodpovedať "
            "z článku, správna odpoveď je v článku doslova alebo takmer doslova. Tri nesprávne "
            "odpovede znejú vierohodne, ale článok ich vyvracia alebo neobsahuje. Po slovensky, krátko."
        ),
        messages=[{"role": "user", "content": f"Napíš {n} otázky k článku.\n\n{title}\n{body}"}],
        output_format=DraftOut,
    )
    if r.stop_reason == "refusal" or r.parsed_output is None:
        raise RuntimeError(f"no questions ({r.stop_reason})")
    return [q for q in r.parsed_output.questions if len(q.wrong) == 3][:n]


# ---- spaced repetition ----------------------------------------------------------------------
def next_review(box: int, right: bool, now: datetime) -> tuple[int, datetime]:
    """Leitner: right moves one box up (1, 3, 7, 30 days), wrong goes back to box 1 for tomorrow."""
    box = min(LEARNED_BOX, box + 1) if right else 1
    return box, now + timedelta(days=BOX_DAYS[box])
