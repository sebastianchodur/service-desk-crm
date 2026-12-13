"""P10 learning bot: answers with a source or "I don't know", quizzes, review, the team view."""

from __future__ import annotations

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from crm import learning as L
from crm import learning_data as LD
from crm import seeddata as D
from tests.conftest import as_user

ADMIN, MANAGER_TECH, SUPERVISOR_CUST, AGENT_TECH, AGENT_IT = 1, 2, 3, 4, 5


@pytest.fixture(scope="module")
def idx() -> L.Index:
    return L.Index([L.Doc(i, t, b) for i, (_c, _k, t, b) in enumerate(D.KB_ARTICLES, 1)])


def test_stems_ignore_case_diacritics_and_endings() -> None:
    assert L.terms("Reklamácia") == L.terms("reklamaciu") == ["rekla"]
    assert L.terms("chyba E12") == ["chyba", "e12"]


def test_answer_names_the_article_and_quotes_it(idx: L.Index) -> None:
    a = L.by_rules(idx, "Barista Pro hlási E21, čo to je?")
    assert a.answered and a.sources[0]["title"] == "Kódy chýb kávovaru Barista Pro"
    assert "E21 chyba mlynčeka" in a.text and a.text in D.KB_ARTICLES[1][3]


@pytest.mark.parametrize(
    "q", ["Koľko dní dovolenky mám nárok?", "Aké je heslo na firemnú wifinu pre hostí?"]
)
def test_says_it_does_not_know_instead_of_guessing(idx: L.Index, q: str) -> None:
    a = L.by_rules(idx, q)
    assert not a.answered and a.sources == [] and "nehádam" in a.text


def test_every_quiz_answer_is_in_its_article() -> None:
    bodies = {t: b for _c, _k, t, b in D.KB_ARTICLES}
    for q in LD.QUESTIONS:
        assert q.article in bodies
        assert len(set(q.wrong) | {q.right}) == 4
    # the right answers are facts the article states, checked by their words
    # (yes/no answers and "what is not in the template" have no word to find)
    judged = [
        q for q in LD.QUESTIONS if q.right not in ("áno", "nie", "referencie iných zákazníkov")
    ]
    for q in judged:
        words = set(L.terms(bodies[q.article])) | set(L.terms(q.article))
        key = [w for w in L.terms(q.right) if w not in L.STOP_F]
        assert not key or any(w in words for w in key), q.question


def test_leitner_boxes() -> None:
    now = datetime(2026, 12, 13, 9)
    assert L.next_review(0, True, now) == (1, datetime(2026, 12, 14, 9))
    assert L.next_review(2, True, now)[0] == 3
    assert L.next_review(3, True, now) == (4, datetime(2027, 1, 12, 9))
    assert L.next_review(4, False, now)[0] == 1


def test_claude_error_falls_back_to_rules(idx: L.Index, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a: object, **_k: object) -> L.Answer:
        raise RuntimeError("no credit")

    monkeypatch.setattr(L, "by_claude", boom)
    a = L.answer(idx, "Do kedy si kuriér vyzdvihne vrátený diel?", use_ai=True)
    assert a.engine == "rules" and a.answered


def test_lesson_quiz_moves_cards_and_review(client: TestClient) -> None:
    path = client.get("/api/learning/paths/TECH", headers=as_user(AGENT_TECH)).json()
    first = path["lessons"][0]
    lesson = client.get(
        f"/api/learning/lessons/{first['article_id']}", headers=as_user(AGENT_TECH)
    ).json()
    q = lesson["questions"][0]
    assert "correct" not in q  # the right answer is not sent before answering
    wrong = client.post(
        "/api/learning/answer",
        json={"question_id": q["id"], "choice": 0},
        headers=as_user(AGENT_TECH),
    ).json()
    choice = wrong["correct"] if not wrong["right"] else (wrong["correct"] + 1) % len(q["options"])
    second = client.post(
        "/api/learning/answer",
        json={"question_id": q["id"], "choice": choice},
        headers=as_user(AGENT_TECH),
    ).json()
    assert second["why"] and second["correct_text"] == q["options"][second["correct"]]
    for item in lesson["questions"]:
        r = client.post(
            "/api/learning/answer",
            json={"question_id": item["id"], "choice": 0},
            headers=as_user(AGENT_TECH),
        ).json()
        if not r["right"]:
            client.post(
                "/api/learning/answer",
                json={"question_id": item["id"], "choice": r["correct"]},
                headers=as_user(AGENT_TECH),
            )
    after = client.get("/api/learning/paths/TECH", headers=as_user(AGENT_TECH)).json()
    assert after["lessons"][0]["done"]


def publish(client: TestClient, title: str) -> None:
    """The seed leaves about one article in ten as a draft, which one depends on the day."""
    a = next(
        x
        for x in client.get("/api/articles", headers=as_user(ADMIN)).json()["items"]
        if x["title"] == title
    )
    full = client.get(f"/api/articles/{a['id']}", headers=as_user(ADMIN)).json()
    keys = ("title", "category", "department_id", "body", "visibility")
    body = {k: full[k] for k in keys} | {"status": "published"}
    assert (
        client.put(f"/api/articles/{a['id']}", json=body, headers=as_user(ADMIN)).status_code == 200
    )


def test_ask_logs_gap_for_the_supervisor(client: TestClient) -> None:
    publish(client, "Pravidlá vernostného programu")
    ok = client.post(
        "/api/learning/ask",
        json={"question": "Ako dlho platia vernostné body?"},
        headers=as_user(SUPERVISOR_CUST),
    ).json()
    assert ok["answered"] and ok["sources"][0]["title"] == "Pravidlá vernostného programu"
    gap = client.post(
        "/api/learning/ask",
        json={"question": "Koľko dní dovolenky mám nárok?"},
        headers=as_user(SUPERVISOR_CUST),
    ).json()
    assert not gap["answered"]
    team = client.get("/api/learning/team", headers=as_user(SUPERVISOR_CUST)).json()
    assert any(g["id"] == gap["id"] for g in team["gaps"])
    assert (
        client.post(
            f"/api/learning/asks/{gap['id']}/resolve", headers=as_user(SUPERVISOR_CUST)
        ).status_code
        == 200
    )
    team = client.get("/api/learning/team", headers=as_user(SUPERVISOR_CUST)).json()
    assert all(g["id"] != gap["id"] for g in team["gaps"])


def test_team_view_and_assigning(client: TestClient) -> None:
    assert client.get("/api/learning/team", headers=as_user(AGENT_TECH)).status_code == 403
    cust = client.get("/api/learning/team", headers=as_user(SUPERVISOR_CUST)).json()
    assert cust["assignments"] and all(a["key"] == "CUST" for a in cust["assignments"])
    assert (
        client.post(
            "/api/learning/assign",
            json={"agent_id": AGENT_TECH, "path_key": "TECH"},
            headers=as_user(SUPERVISOR_CUST),
        ).status_code
        == 403
    )
    first = client.post(
        "/api/learning/assign",
        json={"agent_id": AGENT_IT, "path_key": "IT"},
        headers=as_user(ADMIN),
    )
    assert first.status_code == 200
    again = client.post(
        "/api/learning/assign",
        json={"agent_id": AGENT_IT, "path_key": "IT"},
        headers=as_user(ADMIN),
    )
    assert again.status_code == 409
    me = client.get("/api/learning/me", headers=as_user(AGENT_IT)).json()
    assert any(a["key"] == "IT" for a in me["assignments"])


def test_drafting_questions_needs_claude(client: TestClient) -> None:
    assert client.post("/api/learning/lessons/1/draft", headers=as_user(ADMIN)).status_code == 422
