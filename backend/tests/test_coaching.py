"""P8 sales call coaching: scoring rules, fairness, the feedback ticket and who sees what."""

from __future__ import annotations

import random
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from crm import clock, coaching
from crm import coaching_data as CD
from crm.api.coaching import record_review, sales_people
from crm.db import Database
from crm.models import Agent, Call, Task, Ticket
from tests.conftest import as_user

PARTS = ["opening", "discovery", "value", "objection", "next"]


def _db(client: TestClient) -> Session:
    db: Database = client.app.state.db  # type: ignore[attr-defined]
    return db.sessions()


def _transcript(sc: CD.Scenario, level: int, objection: bool = True) -> str:
    p = {2: (1.0, 0.0, 0.0), 1: (0.0, 1.0, 0.0), 0: (0.0, 0.0, 1.0)}[level]
    text, _ = CD.build_transcript(
        random.Random(1),
        sc,
        dict.fromkeys(PARTS, p),
        rep_name="Eva Mrázová",
        contact_name="Ján Novák",
        objection=objection,
    )
    return text


@pytest.mark.parametrize("sc", CD.SCENARIOS, ids=lambda s: s.key)
def test_rules_rank_good_over_partial_over_poor(sc: CD.Scenario) -> None:
    good, part, poor = (coaching.by_rules(_transcript(sc, lv)).score for lv in (2, 1, 0))
    assert good >= 85 > part >= 35 > poor


def test_no_objection_is_not_judged_and_costs_nothing() -> None:
    sc = CD.SCENARIOS[0]
    with_obj = coaching.by_rules(_transcript(sc, 2, objection=True))
    without = coaching.by_rules(_transcript(sc, 2, objection=False))
    crit = {c["key"]: c for c in without.criteria}
    assert crit["objection"]["score"] is None
    assert abs(with_obj.score - without.score) <= 3


def test_call_score_gives_unjudged_weight_away() -> None:
    crit = [{"key": c.key, "score": 5} for c in coaching.RUBRIC]
    assert coaching.call_score(crit) == 100
    crit[3]["score"] = None
    assert coaching.call_score(crit) == 100
    crit[1]["score"] = 0  # discovery, weight 25 of the 85 judged
    assert coaching.call_score(crit) == round((85 - 25) / 85 * 100)


def test_win_rate_is_shrunk_toward_team_with_few_deals() -> None:
    now = datetime(2026, 12, 12, 10)
    lucky = coaching.rep_score([(now, 70)], won=1, lost=0, team_win_rate=0.5, now=now)
    steady = coaching.rep_score([(now, 70)], won=20, lost=0, team_win_rate=0.5, now=now)
    assert lucky["raw_win_rate"] == 100 and lucky["results"] == 60  # (1 + 4*0.5) / 5
    assert steady["results"] > lucky["results"]
    assert lucky["score"] == round(0.7 * 70 + 0.3 * 60)


def test_claude_error_falls_back_to_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(_t: str, _l: str) -> coaching.Review:
        raise RuntimeError("no credit")

    monkeypatch.setattr(coaching, "by_claude", broken)
    r = coaching.review(_transcript(CD.SCENARIOS[1], 2), "x", use_ai=True)
    assert r.engine == "rules" and r.score >= 85


def test_prompt_has_rubric_and_fairness_rules() -> None:
    p = coaching.system_prompt()
    assert all(c.key in p and c.good in p for c in coaching.RUBRIC)
    assert "nie výsledok" in p.lower() or "Nie výsledok" in p


def test_seeded_reps_have_reviews_and_tickets(client: TestClient) -> None:
    lead = _sales(client, "supervisor")
    r = client.get("/api/coaching/reps", headers=as_user(lead.id)).json()
    assert r["lead"] and len(r["items"]) == 5
    assert all(0 <= x["score"] <= 100 and x["reviews_total"] == 8 for x in r["items"])
    with _db(client) as s:
        n = s.scalars(select(Ticket).where(Ticket.category == "Spätná väzba k hovoru")).all()
        assert len(n) == 40


def _sales(client: TestClient, role: str) -> Agent:
    with _db(client) as s:
        return next(a for a in sales_people(s) if a.role == role)


def test_simulated_call_sends_feedback_ticket_to_rep(client: TestClient) -> None:
    rep = _sales(client, "agent")
    res = client.post("/api/coaching/simulate", json={}, headers=as_user(rep.id))
    assert res.status_code == 200, res.text
    out = res.json()
    t = client.get(f"/api/tickets/{out['ticket_id']}", headers=as_user(rep.id)).json()
    assert t["assignee"]["id"] == rep.id and t["category"] == "Spätná väzba k hovoru"
    assert f"{out['score']}/100" in t["subject"]
    detail = client.get(f"/api/coaching/reviews/{out['review_id']}", headers=as_user(rep.id)).json()
    assert detail["transcript"] and len(detail["criteria"]) == 6
    assert detail["manager_note"] is None  # the rep does not see the note for the lead


def test_rep_sees_only_own_profile_lead_sees_all(client: TestClient) -> None:
    reps = [a for a in _reps(client) if a.role == "agent"]
    me, other = reps[0], reps[1]
    mine = client.get("/api/coaching/reps", headers=as_user(me.id)).json()
    assert [x["id"] for x in mine["items"]] == [me.id] and not mine["lead"]
    assert client.get(f"/api/coaching/reps/{other.id}", headers=as_user(me.id)).status_code == 403
    lead = _sales(client, "supervisor")
    prof = client.get(f"/api/coaching/reps/{other.id}", headers=as_user(lead.id)).json()
    assert prof["reviews"][0]["manager_note"] is not None
    # a TECH agent is not in sales and cannot simulate a sales call
    assert client.post("/api/coaching/simulate", json={}, headers=as_user(4)).status_code == 422


def _reps(client: TestClient) -> list[Agent]:
    with _db(client) as s:
        return sales_people(s)


def test_low_score_creates_coaching_task_for_lead(client: TestClient) -> None:
    rep = _sales(client, "agent")
    lead = _sales(client, "supervisor")
    with _db(client) as s:
        call = Call(
            direction="out",
            phone="+421 900 111 222",
            agent_id=rep.id,
            department_id=rep.department_id,
            started_at=clock.now(),
            duration_s=200,
            outcome="answered",
            transcript=_transcript(CD.SCENARIOS[2], 0),
        )
        s.add(call)
        s.flush()
        v = record_review(s, call, CD.SCENARIOS[2], at=clock.now(), use_ai=False)
        s.commit()
        assert v.score < 60
        task = s.scalars(select(Task).where(Task.ticket_id == v.ticket_id)).one()
        assert task.assignee_id == lead.id and task.title.startswith("Koučing")
