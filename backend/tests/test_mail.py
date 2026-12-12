"""Real mail path with a fake SMTP server and a fake Mailpit inbox."""

from __future__ import annotations

from email.message import EmailMessage
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from crm import mail
from crm.db import Database
from crm.models import Contact, Department, Email, Ticket
from tests.conftest import as_user

ADMIN = 1


class FakeInbox(mail.MailpitInbox):
    def __init__(self, messages: list[dict[str, Any]]) -> None:
        self.messages = messages

    def latest(self, limit: int = 100) -> list[dict[str, Any]]:
        return [{k: v for k, v in m.items() if k != "Text"} for m in self.messages]

    def text(self, mailpit_id: str) -> str:
        return str(next(m["Text"] for m in self.messages if m["ID"] == mailpit_id))


def _db(client: TestClient) -> Session:
    db: Database = client.app.state.db  # type: ignore[attr-defined]
    return db.sessions()


def _msg(mid: str, frm: str, to: str, subject: str, text: str) -> dict[str, Any]:
    return {
        "ID": mid,
        "From": {"Name": "Zákazník", "Address": frm},
        "To": [{"Name": "", "Address": to}],
        "Subject": subject,
        "Text": text,
    }


@pytest.fixture
def smtp(monkeypatch: pytest.MonkeyPatch) -> list[EmailMessage]:
    sent: list[EmailMessage] = []
    monkeypatch.setenv("CRM_SMTP_HOST", "mailpit.test")
    monkeypatch.setattr(mail, "smtp_send", sent.append)
    return sent


def test_without_mail_server_nothing_is_queued(client: TestClient) -> None:
    assert not mail.enabled()
    r = client.post(
        "/api/emails",
        json={"mailbox_department_id": 2, "to": "a@b.demo", "subject": "Ahoj", "body": "Text"},
        headers=as_user(ADMIN),
    )
    assert r.json()["transport"] == "demo"


def test_outgoing_mail_is_queued_then_sent_over_smtp(
    client: TestClient, smtp: list[EmailMessage]
) -> None:
    r = client.post(
        "/api/emails",
        json={
            "mailbox_department_id": 2,
            "to": "zakaznik@firma.demo",
            "subject": "Ponuka",
            "body": "Dobrý deň",
        },
        headers=as_user(ADMIN),
    )
    assert r.json()["transport"] == "queued"
    with _db(client) as s:
        assert mail.send_queued(s) >= 1
        e = s.get(Email, r.json()["id"])
        assert e is not None and e.transport == "smtp" and e.external_id
    m = next(m for m in smtp if m["Subject"] == "Ponuka")
    assert m["To"] == "zakaznik@firma.demo" and "@" in m["From"]


def test_smtp_failure_is_recorded(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CRM_SMTP_HOST", "mailpit.test")

    def refuse(_m: EmailMessage) -> None:
        raise ConnectionRefusedError("Connection refused")

    monkeypatch.setattr(mail, "smtp_send", refuse)
    r = client.post(
        "/api/emails",
        json={"mailbox_department_id": 2, "to": "x@y.demo", "subject": "Neodíde", "body": "…"},
        headers=as_user(ADMIN),
    )
    with _db(client) as s:
        mail.send_queued(s)
        e = s.get(Email, r.json()["id"])
        assert (
            e is not None
            and e.transport == "smtp_failed"
            and "refused" in (e.transport_error or "")
        )
    assert (
        client.post("/api/integrations/mail/retry-failed", headers=as_user(ADMIN)).json()["queued"]
        >= 1
    )


def test_inbound_mail_creates_ticket_and_reply_reopens_it(
    client: TestClient, smtp: list[EmailMessage]
) -> None:
    with _db(client) as s:
        contact = s.scalars(select(Contact)).first()
        assert contact is not None
        tech = s.scalars(select(Department).where(Department.code == "TECH")).one()
        cust = s.scalars(select(Department).where(Department.code == "CUST")).one()
        inbox = FakeInbox(
            [
                _msg("a1", contact.email, cust.mailbox, "Nefunguje vypínač", "Po búrke nejde nič."),
                _msg("own", tech.mailbox, contact.email, "Re: niečo", "naša odchádzajúca"),
                _msg(
                    "n8n",
                    "n8n@vektra-servis.demo",
                    "veduci-smeny@vektra-servis.demo",
                    "Eskalácia",
                    "pre človeka",
                ),
            ]
        )
        assert mail.poll_inbound(s, inbox) == 1
        assert mail.poll_inbound(s, inbox) == 0  # same message is not taken twice
        e = s.scalars(select(Email).where(Email.external_id == "mailpit:a1")).one()
        assert e.transport == "mailpit" and e.contact_id == contact.id

        # Take an existing resolved ticket and reply to it with its tag in the subject.
        t = s.scalars(select(Ticket).where(Ticket.status == "resolved")).first()
        assert t is not None
        inbox.messages.append(
            _msg(
                "a2",
                contact.email,
                cust.mailbox,
                f"Re: {t.subject} [{t.number}]",
                "Stále to nejde.",
            )
        )
        assert mail.poll_inbound(s, inbox) == 1
        s.refresh(t)
        assert t.status == "open" and t.resolved_at is None
        reply = s.scalars(select(Email).where(Email.external_id == "mailpit:a2")).one()
        assert reply.ticket_id == t.id


def test_simulated_customer_mail_goes_through_smtp(
    client: TestClient, smtp: list[EmailMessage]
) -> None:
    r = client.post("/api/simulate/inbound-email", headers=as_user(ADMIN)).json()
    assert r["via"] == "smtp" and smtp[-1]["To"] == r["to"]


def test_mail_status(client: TestClient) -> None:
    st = client.get("/api/integrations/mail").json()
    assert st["enabled"] is False and st["sent"] >= 1


def test_mails_in_the_same_second_get_separate_threads(client: TestClient) -> None:
    with _db(client) as s:
        cust = s.scalars(select(Department).where(Department.code == "CUST")).one()
        inbox = FakeInbox(
            [
                _msg("s1", "a@prva.demo", cust.mailbox, "Prvá otázka", "Text 1"),
                _msg("s2", "b@druha.demo", cust.mailbox, "Druhá otázka", "Text 2"),
            ]
        )
        assert mail.poll_inbound(s, inbox) == 2
        keys = s.scalars(
            select(Email.thread_key).where(Email.external_id.in_(["mailpit:s1", "mailpit:s2"]))
        ).all()
        assert len(set(keys)) == 2
