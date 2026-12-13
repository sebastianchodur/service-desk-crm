"""P11 voice agent: answers what it can, places orders, hands over to a person when it cannot."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from crm import voice as V
from tests.conftest import as_user

ADMIN, AGENT_TECH = 1, 4


class FakeTools:
    """voice.Tools without a database."""

    def __init__(self, known: bool = True, kb: dict[str, str] | None = None) -> None:
        self.known = known
        self.kb = kb or {}
        self.transfers: list[str] = []
        self.created: list[list[dict[str, Any]]] = []

    def caller(self) -> dict[str, Any] | None:
        return (
            {"company": "Bistro Lipa s.r.o.", "contact": "Jana Malá", "tier": "business"}
            if self.known
            else None
        )

    def find_company(self, text: str) -> dict[str, Any] | None:
        if "lipa" in text.lower():
            self.known = True
            return {"company": "Bistro Lipa s.r.o.", "tier": "business"}
        return None

    def orders(self, number: str | None) -> list[dict[str, Any]]:
        if number not in (None, "OBJ-2600123"):
            return []
        return [
            {
                "number": "OBJ-2600123",
                "date": "1. 12. 2026",
                "summary": "Filter",
                "total": 132.0,
                "status": "invoiced",
                "due": "15. 12. 2026",
            }
        ]

    def knowledge(self, question: str) -> dict[str, Any]:
        for key, text in self.kb.items():
            if key in question:
                return {"answered": True, "text": text, "source": "Článok"}
        return {"answered": False, "text": "", "source": None}

    def catalog(self) -> list[dict[str, Any]]:
        return [
            {"name": "Filter na vodu AquaClean, 6 ks", "price": 132.0},
            {"name": "Mlynček na kávu Gran 64", "price": 1190.0},
        ]

    def create_order(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        self.created.append(items)
        return {"number": "OBJ-2600999", "total": sum(i["qty"] * i["price"] for i in items)}

    def transfer(self, reason: str, summary: str) -> dict[str, Any]:
        self.transfers.append(reason)
        return {"agent": "Tomáš Rusnák", "department": "Technické centrum"}


def talk(line: str, tools: FakeTools, *said: str) -> list[V.Reply]:
    state: dict[str, Any] = {}
    history: list[tuple[str, str]] = []
    out = []
    for text in said:
        history.append(("caller", text))
        r = V.respond(V.BY_KEY[line], text, state, history, tools, use_ai=False)
        history.append(("agent", r.text))
        out.append(r)
    return out


def test_tech_line_answers_from_the_knowledge_base_and_asks_if_it_helped() -> None:
    tools = FakeTools(kb={"E12": "E12 nízky tlak vody, skontrolovať ventil a filter."})
    r = talk("tech", tools, "Kávovar hlási E12", "Áno, pomohlo", "Nie, dovidenia")
    assert "E12 nízky tlak vody" in r[0].text and r[0].status == "active"
    assert r[2].status == "resolved" and not tools.transfers


def test_tech_line_hands_over_when_it_has_no_advice_or_the_advice_did_not_help() -> None:
    tools = FakeTools()
    r = talk("tech", tools, "Z konvektomatu ide dym")
    assert r[0].status == "transferred" and r[0].text.startswith("Zariadenie prosím hneď vypnite")
    r = talk("tech", FakeTools(), "Fritéza píska", "Fritéza Frita 20, kód F3")
    assert "typ zariadenia a kód chyby" in r[0].text and r[1].status == "transferred"
    tools = FakeTools(kb={"box": "Skontrolujte mriežku kondenzátora."})
    r = talk("tech", tools, "Chladiaci box nechladí", "Nie, stále nechladí")
    assert r[1].status == "transferred" and tools.transfers == ["Rada asistenta nepomohla"]


def test_asking_for_a_person_works_on_every_line() -> None:
    for line in ("customer", "sales", "tech"):
        tools = FakeTools()
        r = talk(line, tools, "Chcem hovoriť s človekom")
        assert r[0].status == "transferred" and "Tomáš Rusnák" in r[0].text


def test_customer_line_reads_invoices_and_gives_up_after_two_misses() -> None:
    tools = FakeTools(known=False)
    r = talk("customer", tools, "Mám otázku k faktúre", "2600123")
    assert "OBJ-2600123" in r[1].text and "splatná 15. 12. 2026" in r[1].text
    tools = FakeTools()
    r = talk("customer", tools, "Kedy príde nový cenník?", "Na budúci rok")
    assert r[0].status == "active" and r[1].status == "transferred"


def test_sales_line_takes_an_order_only_after_a_yes() -> None:
    tools = FakeTools(known=False)
    r = talk(
        "sales",
        tools,
        "Chcem objednať 2 filtre AquaClean",
        "Bistro Lipa",
        "a jeden mlynček Gran",
        "To je všetko",
        "Áno",
    )
    assert "Pre ktorú firmu" in r[0].text and "Bistro Lipa" in r[1].text
    assert "2 krát Filter" in r[1].text or "2 krát Filter" in r[2].text or tools.created
    assert "Mám objednávku potvrdiť" in r[3].text and r[4].status == "ordered"
    assert tools.created == [
        [
            {"name": "Filter na vodu AquaClean, 6 ks", "qty": 2, "price": 132.0},
            {"name": "Mlynček na kávu Gran 64", "qty": 1, "price": 1190.0},
        ]
    ]


def test_sales_line_cancels_on_no_and_sends_discounts_to_a_person() -> None:
    tools = FakeTools()
    r = talk("sales", tools, "Objednám mlynček Gran", "To je všetko", "Nie")
    assert r[2].status == "active" and not tools.created
    assert talk("sales", FakeTools(), "Chceme zľavu na tri mlynčeky")[0].status == "transferred"


def block(kind: str, **kw: Any) -> SimpleNamespace:
    return SimpleNamespace(type=kind, **kw)


class FakeClaude:
    """Answers with the given responses in order, like client.beta.messages.create."""

    def __init__(self, *responses: SimpleNamespace) -> None:
        self.responses = list(responses)
        self.requests: list[dict[str, Any]] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kw: Any) -> SimpleNamespace:
        self.requests.append(kw)
        return self.responses.pop(0)


def test_claude_uses_the_tools_and_hands_over() -> None:
    tools = FakeTools(kb={"E12": "E12 nízky tlak vody."})
    client = FakeClaude(
        SimpleNamespace(
            stop_reason="tool_use",
            content=[block("tool_use", id="t1", name="knowledge", input={"question": "E12"})],
        ),
        SimpleNamespace(
            stop_reason="tool_use",
            content=[
                block("text", text="Skúsim kolegu."),
                block(
                    "tool_use",
                    id="t2",
                    name="transfer",
                    input={"reason": "nepomohlo", "summary": "E12"},
                ),
            ],
        ),
        SimpleNamespace(
            stop_reason="end_turn", content=[block("text", text="Prepájam vás na technika.")]
        ),
    )
    r = V.respond(
        V.BY_KEY["tech"],
        "E12",
        {},
        [("agent", "Dobrý deň"), ("caller", "E12")],
        tools,
        use_ai=True,
        client=client,
    )
    assert r.engine == "claude" and r.status == "transferred" and tools.transfers == ["nepomohlo"]
    assert [a["tool"] for a in r.actions] == ["knowledge", "transfer"]
    first = client.requests[0]
    assert first["output_config"] == {"effort": "low"} and {t["name"] for t in first["tools"]} == {
        "knowledge",
        "transfer",
        "end_call",
    }
    assert first["messages"][0]["role"] == "user"  # the transcript starts with the caller
    sent = client.requests[1]["messages"]  # the same list grows during the loop
    results = [
        m["content"][0] for m in sent if m["role"] == "user" and isinstance(m["content"], list)
    ]
    assert results[0]["type"] == "tool_result" and results[0]["tool_use_id"] == "t1"


def test_claude_cannot_order_without_confirmation_and_errors_fall_back_to_rules() -> None:
    tools = FakeTools()
    out = V.run_tool(
        "create_order",
        {"items": [{"name": "Mlynček na kávu Gran 64", "qty": 1}], "confirmed_by_caller": False},
        tools,
        {"Mlynček na kávu Gran 64": 1190.0},
    )
    assert "error" in out and not tools.created
    refusing = FakeClaude(SimpleNamespace(stop_reason="refusal", content=[]))
    r = V.respond(
        V.BY_KEY["tech"],
        "Chcem človeka",
        {},
        [("caller", "Chcem človeka")],
        tools,
        use_ai=True,
        client=refusing,
    )
    assert r.engine == "rules" and r.status == "transferred"


def test_api_call_flow_creates_the_order_and_the_hand_over(client: TestClient) -> None:
    cfg = client.get("/api/voice/config", headers=as_user(ADMIN)).json()
    assert cfg["phone"] == V.PHONE and [ln["digit"] for ln in cfg["lines"]] == ["1", "2", "3"]
    phone = cfg["callers"][0]["phone"]
    call = client.post(
        "/api/voice/calls", json={"line": "sales", "phone": phone}, headers=as_user(AGENT_TECH)
    ).json()
    assert cfg["callers"][0]["company"].rstrip(".") in call["turns"][0]["text"]
    for text in ("Objednám jeden mlynček Gran", "a dva filtre AquaClean", "To je všetko", "Áno"):
        call = client.post(
            f"/api/voice/calls/{call['id']}/say", json={"text": text}, headers=as_user(AGENT_TECH)
        ).json()
    assert call["status"] == "ordered" and call["order"].startswith("OBJ-")
    summary = next(t["text"] for t in call["turns"] if t["text"].startswith("Zhrniem"))
    assert "Mlynček" in summary and "2 krát Filter" in summary  # the cart survives between requests
    assert (
        client.post(
            f"/api/voice/calls/{call['id']}/say", json={"text": "haló"}, headers=as_user(AGENT_TECH)
        ).status_code
        == 409
    )

    call = client.post(
        "/api/voice/calls",
        json={"line": "tech", "phone": "+421 900 000 000"},
        headers=as_user(ADMIN),
    ).json()
    call = client.post(
        f"/api/voice/calls/{call['id']}/say",
        json={"text": "Prepojte ma na technika"},
        headers=as_user(ADMIN),
    ).json()
    assert call["status"] == "transferred" and call["transferred_to"] and call["call_id"]
    logged = client.get("/api/calls", headers=as_user(ADMIN)).json()
    rows = logged["items"] if isinstance(logged, dict) else logged
    assert any(c["id"] == call["call_id"] for c in rows)


def test_call_log_follows_departments(client: TestClient) -> None:
    tech = client.get("/api/voice/calls", headers=as_user(AGENT_TECH)).json()
    assert tech["items"] and {c["line"] for c in tech["items"]} == {"tech"}
    everyone = client.get("/api/voice/calls", headers=as_user(ADMIN)).json()
    assert {c["line"] for c in everyone["items"]} == {"customer", "sales", "tech"}
    assert everyone["stats"]["total"] >= 12
    other = next(c for c in everyone["items"] if c["line"] == "sales")
    assert (
        client.get(f"/api/voice/calls/{other['id']}", headers=as_user(AGENT_TECH)).status_code
        == 404
    )
