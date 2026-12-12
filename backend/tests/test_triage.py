"""E-mail triage: rules, the Claude path with a fake model, fallbacks and the eval script."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from crm import seeddata as D
from crm import triage
from crm.api.comms import receive_email
from crm.db import Database
from crm.models import Department, Ticket, TicketMessage
from tests.conftest import as_user

RULES = list(D.ROUTING_RULES)


def _db(client: TestClient) -> Session:
    db: Database = client.app.state.db  # type: ignore[attr-defined]
    return db.sessions()


def test_rules_first_keyword_wins_and_fallback() -> None:
    r = triage.by_rules("Vitrína nechladí", "Ukazuje 14 °C.", RULES)
    assert (r.department, r.category, r.priority, r.engine) == (
        "TECH",
        "Porucha chladenia",
        "urgent",
        "rules",
    )
    none = triage.by_rules("Body na kartičke", "Koľko bodov máme?", RULES)
    assert (none.department, none.category) == triage.FALLBACK[:2]


def test_every_category_in_prompt() -> None:
    prompt = triage.system_prompt()
    for code, cats in triage.CATEGORIES.items():
        assert code in prompt and all(c in prompt for c in cats)


def test_claude_errors_fall_back_to_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(triage, "ai_enabled", lambda: True)

    def broken(_s: str, _b: str) -> triage.Result:
        raise RuntimeError("no credit")

    monkeypatch.setattr(triage, "by_claude", broken)
    assert triage.triage("eKasa nejde", "chyba", RULES).engine == "rules"


def test_ai_triage_creates_ticket_with_reason(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake(subject: str, body: str) -> triage.Result:
        return triage.Result(
            "IT", "Tlačiarne", "high", "Netlačia bony v kuchyni.", "claude", 900, 120
        )

    monkeypatch.setattr(triage, "ai_enabled", lambda: True)
    monkeypatch.setattr(triage, "by_claude", fake)
    with _db(client) as s:
        cust = s.scalars(select(Department).where(Department.code == "CUST")).one()
        res = receive_email(
            s,
            from_name="Kuchyňa",
            from_addr="kuchyna@nikto.demo",
            dept=cust,
            subject="Bonovačka netlačí",  # no routing keyword: rules alone would leave it in the inbox
            body="Tlačiareň objednávok prestala tlačiť bony.",
        )
        s.commit()
        assert res["engine"] == "claude" and res["ticket_id"]
        t = s.get(Ticket, res["ticket_id"])
        assert t is not None and (t.category, t.priority) == ("Tlačiarne", "high")
        notes = s.scalars(
            select(TicketMessage.body).where(
                TicketMessage.ticket_id == t.id, TicketMessage.kind == "note"
            )
        ).all()
        assert any(n.startswith("Zatriedil Claude") and "Netlačia bony" in n for n in notes)


def test_triage_endpoint_uses_rules_without_key(client: TestClient) -> None:
    eid = client.get("/api/emails?folder=inbox&page_size=1").json()["items"][0]["id"]
    r = client.post(f"/api/emails/{eid}/triage", headers=as_user(1)).json()
    assert r["engine"] == "rules" and r["department_id"] > 0


def _eval_module() -> Any:
    path = Path(__file__).resolve().parents[1] / "evals" / "run_triage_eval.py"
    spec = importlib.util.spec_from_file_location("run_triage_eval", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["run_triage_eval"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_eval_cases_are_valid_and_rules_score_is_stable() -> None:
    ev = _eval_module()
    cases = ev.load_cases()
    assert len(cases) == 48
    for c in cases:
        assert c["category"] in triage.CATEGORIES[c["department"]]
    res = ev.run("rules", cases)
    assert res["department_by_kind"]["keyword"] == "9/9"  # rules handle what they were made for
    assert res["department_accuracy"] < 0.5
    tin, tout, usd = ev.estimate(cases)
    assert tin > 0 and tout > 0 and usd < 2
