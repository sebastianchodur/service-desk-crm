"""P9 hiring: CV screening, fairness, the human decision, e-mails and visibility."""

from __future__ import annotations

import itertools
import random

import pytest
from fastapi.testclient import TestClient

from crm import hiring
from crm import hiring_data as H
from tests.conftest import as_user

ADMIN, MANAGER_TECH, SUPERVISOR_CUST, AGENT_TECH = 1, 2, 3, 4


def _cv(job: H.Job, levels: dict[str, int], woman: bool = False) -> str:
    name = "Jana Nováková" if woman else "Ján Novák"
    return H.build_cv(
        random.Random(1),
        job,
        levels,
        name=name,
        email="x@y.sk",
        phone="+421 900 111 222",
        woman=woman,
    )


@pytest.mark.parametrize("job", H.JOBS, ids=lambda j: j.key)
def test_rules_find_every_level_the_cv_was_built_from(job: H.Job) -> None:
    keys = [c.key for c in job.criteria]
    for combo in itertools.product([0, 1, 2], repeat=len(keys)):
        levels = dict(zip(keys, combo, strict=True))
        got = hiring.screen(job, _cv(job, levels), name="Ján Novák", use_ai=False)
        assert {c["key"]: c["level"] for c in got.criteria} == levels


@pytest.mark.parametrize("job", H.JOBS, ids=lambda j: j.key)
def test_a_womans_cv_with_the_same_content_scores_the_same(job: H.Job) -> None:
    for levels in (
        {c.key: 2 for c in job.criteria},
        {c.key: i % 3 for i, c in enumerate(job.criteria)},
    ):
        man = hiring.screen(job, _cv(job, levels), name="Ján Novák", use_ai=False)
        woman = hiring.screen(job, _cv(job, levels, woman=True), name="Jana Nováková", use_ai=False)
        assert man.score == woman.score


def test_anonymize_removes_personal_data() -> None:
    job = H.JOBS[0]
    cv = _cv(job, {c.key: 2 for c in job.criteria})
    blind = hiring.anonymize(cv, "Ján Novák")
    for word in (
        "Ján",
        "Novák",
        "x@y.sk",
        "+421",
        "Dátum narodenia",
        "Adresa",
        "Štátna príslušnosť",
    ):
        assert word not in blind
    assert "§ 21" in blind  # the job-related facts stay


def test_profile_line_is_not_counted_as_practice() -> None:
    job = H.JOB_BY_KEY["technik"]
    levels = {c.key: 0 for c in job.criteria}
    got = hiring.screen(job, _cv(job, levels), use_ai=False)
    assert next(c for c in got.criteria if c["key"] == "exp")["level"] == 0
    assert got.missing_musts  # flagged for the person, nobody is rejected here


def test_claude_error_falls_back_to_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a: object, **_k: object) -> hiring.Screening:
        raise RuntimeError("no credit")

    monkeypatch.setattr(hiring, "by_claude", boom)
    job = H.JOBS[1]
    got = hiring.screen(job, _cv(job, {c.key: 2 for c in job.criteria}), use_ai=True)
    assert got.engine == "rules" and got.score == 100


def test_prompt_has_criteria_and_fairness_rules() -> None:
    p = hiring.system_prompt(H.JOBS[2])
    assert all(c.key in p for c in H.JOBS[2].criteria)
    assert "Nikoho nezamietaš" in p and "pohlavie" in p


def test_seeded_positions_and_visibility(client: TestClient) -> None:
    allj = client.get("/api/hiring/jobs", headers=as_user(ADMIN)).json()["items"]
    assert len(allj) == 3 and sum(j["total"] for j in allj) == 27
    cust = client.get("/api/hiring/jobs", headers=as_user(SUPERVISOR_CUST)).json()["items"]
    assert [j["title"] for j in cust] == ["Operátor zákazníckeho centra"]
    assert client.get("/api/hiring/jobs", headers=as_user(AGENT_TECH)).json()["items"] == []
    tech = next(j for j in allj if j["title"].startswith("Servisný"))
    assert (
        client.get(f"/api/hiring/jobs/{tech['id']}", headers=as_user(SUPERVISOR_CUST)).status_code
        == 403
    )


def test_apply_screens_and_sends_confirmation(client: TestClient) -> None:
    job = next(
        j
        for j in client.get("/api/hiring/jobs", headers=as_user(ADMIN)).json()["items"]
        if j["title"].startswith("Operátor")
    )
    jd = H.JOB_BY_KEY["operator"]
    cv = H.build_cv(
        random.Random(5),
        jd,
        {c.key: 2 for c in jd.criteria},
        name="Peter Malý",
        email="peter@maly.sk",
        phone="+421 905 123 456",
    )
    out = client.post(
        f"/api/hiring/jobs/{job['id']}/candidates",
        json={
            "name": "Peter Malý",
            "email": "peter@maly.sk",
            "phone": "+421 905 123 456",
            "cv_text": cv,
        },
        headers=as_user(ADMIN),
    ).json()
    assert out["score"] == 100 and out["engine"] == "rules"
    d = client.get(f"/api/hiring/candidates/{out['id']}", headers=as_user(ADMIN)).json()
    assert d["stage"] == "new" and "Peter" not in d["cv_blind"]
    assert len(d["emails"]) == 1 and "Prijali sme" in d["emails"][0]["subject"]
    assert len(d["kit"]) == len(jd.criteria) and all(k["check"] is None for k in d["kit"])


def test_rejecting_needs_a_reason_from_a_person(client: TestClient) -> None:
    job = client.get("/api/hiring/jobs", headers=as_user(ADMIN)).json()["items"][0]
    cand = next(
        c
        for c in client.get(f"/api/hiring/jobs/{job['id']}", headers=as_user(ADMIN)).json()[
            "candidates"
        ]
        if c["stage"] == "new"
    )
    url = f"/api/hiring/candidates/{cand['id']}/stage"
    assert client.post(url, json={"stage": "rejected"}, headers=as_user(ADMIN)).status_code == 422
    ok = client.post(
        url,
        json={"stage": "rejected", "reason": "Chýba elektrotechnické osvedčenie."},
        headers=as_user(ADMIN),
    )
    assert ok.status_code == 200
    d = client.get(f"/api/hiring/candidates/{cand['id']}", headers=as_user(ADMIN)).json()
    assert d["stage_by"] and "osvedčenie" in d["stage_reason"]
    assert any("Vaša prihláška" in e["subject"] for e in d["emails"])


def test_interview_invite_scorecard_and_hire(client: TestClient) -> None:
    job = client.get("/api/hiring/jobs", headers=as_user(ADMIN)).json()["items"][1]
    cid = client.post(
        f"/api/hiring/jobs/{job['id']}/demo-candidate", headers=as_user(ADMIN)
    ).json()["id"]
    url = f"/api/hiring/candidates/{cid}"
    early = client.post(
        f"{url}/scorecards", json={"ratings": {}, "recommendation": "yes"}, headers=as_user(ADMIN)
    )
    assert early.status_code == 422  # only after an interview
    client.post(f"{url}/stage", json={"stage": "interview"}, headers=as_user(ADMIN))
    keys = [c.key for c in H.JOB_BY_KEY["obchodnik"].criteria]
    res = client.post(
        f"{url}/scorecards",
        json={"ratings": dict.fromkeys(keys, 3), "recommendation": "yes", "notes": "OK"},
        headers=as_user(ADMIN),
    )
    assert res.status_code == 200
    client.post(f"{url}/stage", json={"stage": "hired", "reason": ""}, headers=as_user(ADMIN))
    d = client.get(url, headers=as_user(ADMIN)).json()
    assert d["stage"] == "hired" and d["scorecard_summary"]["average"] == 3.0
    assert any("Pozvánka" in e["subject"] for e in d["emails"])
    tasks = client.get("/api/tasks", headers=as_user(job["hiring_manager"]["id"])).json()
    items = tasks["items"] if isinstance(tasks, dict) else tasks
    assert any(t["title"].startswith("Nástup") for t in items)
