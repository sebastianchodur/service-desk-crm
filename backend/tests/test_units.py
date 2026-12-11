"""Pure functions: SLA clocks, SMS encoding and delivery, templates, seed determinism."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select

from crm import sla, sms
from crm.db import Database
from crm.models import Email, Ticket
from crm.seed import seed
from crm.templating import render

T0 = datetime(2026, 12, 1, 8, 0)


def _status(now: datetime, **kw: datetime | None) -> dict[str, Any]:
    first_due, res_due = sla.deadlines(T0, sla.Target(60, 480))
    args = {
        "created": T0,
        "first_due": first_due,
        "resolution_due": res_due,
        "first_responded_at": None,
        "resolved_at": None,
        "paused_at": None,
        "now": now,
    }
    args.update(kw)
    return sla.status(**args)  # type: ignore[arg-type]


def test_sla_ok_at_risk_breached() -> None:
    assert _status(T0 + timedelta(minutes=10))["overall"] == "ok"
    # Last quarter of the 60 minute window: 46th minute is at risk.
    assert _status(T0 + timedelta(minutes=46))["first_response"]["state"] == "at_risk"
    assert _status(T0 + timedelta(minutes=61))["overall"] == "breached"


def test_sla_met_when_answered_in_time() -> None:
    st = _status(
        T0 + timedelta(hours=3),
        first_responded_at=T0 + timedelta(minutes=30),
        resolved_at=T0 + timedelta(hours=2),
    )
    assert st["first_response"]["state"] == "met"
    assert st["resolution"]["state"] == "met"
    assert st["overall"] == "met"


def test_pending_pauses_and_moves_the_deadline() -> None:
    res_due = T0 + timedelta(minutes=480)
    paused_at, due = sla.on_status_change(
        "open", "pending", paused_at=None, resolution_due=res_due, now=T0 + timedelta(hours=1)
    )
    assert paused_at == T0 + timedelta(hours=1) and due == res_due
    # Customer answers three hours later: the deadline moves by three hours.
    paused_at, due = sla.on_status_change(
        "pending", "open", paused_at=paused_at, resolution_due=due, now=T0 + timedelta(hours=4)
    )
    assert paused_at is None
    assert due == res_due + timedelta(hours=3)


def test_paused_ticket_reports_paused() -> None:
    st = _status(
        T0 + timedelta(hours=7),
        first_responded_at=T0 + timedelta(minutes=5),
        paused_at=T0 + timedelta(hours=1),
    )
    assert st["resolution"]["state"] == "paused"
    assert st["overall"] == "paused"


def test_sms_encoding_and_segments() -> None:
    assert sms.encoding("Dobry den") == "GSM-7"
    assert sms.encoding("Dobrý deň") == "UCS-2"
    assert sms.segments("a" * 160) == 1
    assert sms.segments("a" * 161) == 2  # 153 per part once split
    assert sms.segments("ž" * 70) == 1
    assert sms.segments("ž" * 71) == 2  # 67 per part
    assert sms.price("a" * 161) == round(2 * sms.PRICE_PER_SEGMENT_EUR, 3)


def test_sms_phone_rules() -> None:
    assert sms.normalize_phone("0905 123 456") == "+421905123456"
    assert sms.validate_phone("+421905123456") is None
    assert sms.validate_phone("+4219051234") is not None


def test_sms_delivery_progress() -> None:
    created = T0
    assert sms.progress("queued", "+421905123456", created, created)[0] == "queued"
    assert (
        sms.progress("queued", "+421905123456", created, created + timedelta(seconds=3))[0]
        == "sent"
    )
    assert (
        sms.progress("queued", "+421905123456", created, created + timedelta(seconds=7))[0]
        == "delivered"
    )
    failed = sms.progress("queued", "+421905123499", created, created + timedelta(seconds=7))
    assert failed[0] == "failed" and failed[3]


def test_template_keeps_unknown_placeholders_visible() -> None:
    out = render("Dobrý deň {{contact.first_name}}, {{nope}}", {"contact.first_name": "Eva"})
    assert out == "Dobrý deň Eva, {{nope}}"


def test_seed_is_deterministic() -> None:
    counts = []
    subjects = []
    for _ in range(2):
        db = Database("sqlite://")
        db.create_all()
        with db.sessions() as s:
            seed(s, seed=7, now=T0)
            counts.append(
                (
                    s.scalar(select(func.count()).select_from(Ticket)),
                    s.scalar(select(func.count()).select_from(Email)),
                )
            )
            subjects.append(list(s.scalars(select(Ticket.subject).order_by(Ticket.id).limit(20))))
    assert counts[0] == counts[1]
    assert counts[0][0] and counts[0][0] > 300
    assert subjects[0] == subjects[1]
