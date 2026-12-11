"""Optional ticket assistant: summary and reply draft.

Works without any API key: the default engine is a rule-based summary and a template
draft built from the ticket itself. Claude is used only when both CRM_AI_ENABLED=1 and
an Anthropic credential are set, so the demo never makes a paid call by accident.
"""

from __future__ import annotations

import os
from typing import Any

MODEL = os.environ.get("CRM_AI_MODEL", "claude-opus-5-5")

STATUS_SK = {
    "new": "nový",
    "open": "otvorený",
    "pending": "čaká na zákazníka",
    "on_hold": "pozastavený",
    "resolved": "vyriešený",
    "closed": "uzavretý",
}
PRIO_SK = {"low": "nízka", "normal": "normálna", "high": "vysoká", "urgent": "urgentná"}
SLA_SK = {
    "ok": "v termíne",
    "at_risk": "blíži sa termín",
    "breached": "porušené",
    "paused": "pozastavené",
    "met": "splnené",
}


def ai_enabled() -> bool:
    return os.environ.get("CRM_AI_ENABLED") == "1" and bool(os.environ.get("ANTHROPIC_API_KEY"))


def _rule_summary(t: dict[str, Any]) -> str:
    msgs = [m for m in t["messages"] if m["kind"] in {"customer", "reply"}]
    first = msgs[0]["body"] if msgs else ""
    last = msgs[-1] if msgs else None
    lines = [
        f"{t['company']['name'] if t['company'] else 'Bez firmy'} hlási: {t['subject'].lower()}.",
        f"Priorita {PRIO_SK[t['priority']]}, stav {STATUS_SK[t['status']]}, SLA {SLA_SK[t['sla']['overall']]}.",
        f"Prvá správa zákazníka: {first[:220]}{'…' if len(first) > 220 else ''}",
    ]
    if last and last is not msgs[0]:
        who = "zákazník" if last["kind"] == "customer" else last["author"] or "agent"
        lines.append(f"Posledná správa ({who}): {last['body'][:160]}")
    notes = [m for m in t["messages"] if m["kind"] == "note"]
    if notes:
        lines.append(f"Interných poznámok {len(notes)}, posledná: {notes[-1]['body'][:120]}")
    return "\n".join(lines)


def _rule_draft(t: dict[str, Any], agent_name: str) -> str:
    first = t["contact"]["name"].split(" ")[0] if t["contact"] else ""
    greeting = f"Dobrý deň {first}," if first else "Dobrý deň,"
    if t["status"] in {"resolved", "closed"}:
        middle = (
            f"tiket {t['number']} považujeme za vyriešený. Ak problém pretrváva, stačí odpovedať."
        )
    elif t["priority"] in {"urgent", "high"}:
        middle = (
            f"ďakujeme za nahlásenie ({t['subject'].lower()}). Riešime to prednostne a ozveme sa "
            "do hodiny s ďalším postupom."
        )
    else:
        middle = (
            f"ďakujeme za správu ({t['subject'].lower()}). Prípad sme zaevidovali pod číslom "
            f"{t['number']} a ozveme sa s riešením."
        )
    return f"{greeting}\n\n{middle}\n\nS pozdravom\n{agent_name}"


def _claude(prompt: str) -> str:
    import anthropic

    client = anthropic.Anthropic()
    response = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        output_config={"effort": "low"},
        system=(
            "Si asistent agenta zákazníckej podpory firmy Vektra Servis. Píšeš stručne, "
            "po slovensky, bez vymýšľania faktov, ktoré nie sú v tikete."
        ),
        messages=[{"role": "user", "content": prompt}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("refusal")
    return "".join(b.text for b in response.content if b.type == "text").strip()


def assist(mode: str, ticket: dict[str, Any], agent_name: str) -> dict[str, str]:
    """mode is 'summary' or 'draft'. Returns text and which engine produced it."""
    if ai_enabled():
        convo = "\n".join(f"[{m['kind']}] {m['body']}" for m in ticket["messages"])
        task = (
            "Zhrň tiket v 3 až 5 vetách pre kolegu, ktorý ho preberá."
            if mode == "summary"
            else f"Napíš návrh odpovede zákazníkovi, podpíš sa ako {agent_name}."
        )
        try:
            text = _claude(f"Tiket {ticket['number']}: {ticket['subject']}\n{convo}\n\n{task}")
            return {"text": text, "engine": f"Claude ({MODEL})"}
        except Exception:  # any API problem falls back to the rule engine
            pass
    text = _rule_summary(ticket) if mode == "summary" else _rule_draft(ticket, agent_name)
    return {"text": text, "engine": "pravidlá (bez AI)"}
