"""SQLAlchemy models for the CRM. One SQLite file holds everything."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _email_transport(ctx: Any) -> str:
    """New outgoing sent mail waits for SMTP when a mail server is configured."""
    from crm import mail

    p = ctx.get_current_parameters()
    if mail.should_queue() and p.get("direction") == "out" and p.get("folder") == "sent":
        return "queued"
    return "demo"


class Base(DeclarativeBase):
    type_annotation_map = {  # noqa: RUF012
        dict[str, Any]: JSON,
        list[str]: JSON,
        list[int]: JSON,
        list[dict[str, Any]]: JSON,
    }


class Department(Base):
    __tablename__ = "departments"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(8), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    mailbox: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(32))
    description: Mapped[str] = mapped_column(Text, default="")


class Team(Base):
    __tablename__ = "teams"
    id: Mapped[int] = mapped_column(primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    name: Mapped[str] = mapped_column(String(80))


class Agent(Base):
    """A user of the CRM: agent, supervisor, manager or admin."""

    __tablename__ = "agents"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(32))
    role: Mapped[str] = mapped_column(String(16))  # agent | supervisor | manager | admin
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(16), default="online")  # online | away | offline
    languages: Mapped[list[str]] = mapped_column(default=list)


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    ico: Mapped[str] = mapped_column(String(12))
    city: Mapped[str] = mapped_column(String(60))
    country: Mapped[str] = mapped_column(String(2))
    segment: Mapped[str] = mapped_column(String(40))
    tier: Mapped[str] = mapped_column(String(16))  # standard | business | premium
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id"))
    website: Mapped[str] = mapped_column(String(120))
    address: Mapped[str] = mapped_column(String(160))
    employees: Mapped[int] = mapped_column(Integer)
    tags: Mapped[list[str]] = mapped_column(default=list)
    health: Mapped[int] = mapped_column(Integer, default=70)  # 0-100 score
    created_at: Mapped[datetime] = mapped_column(DateTime)
    # The account the company pays from, learned when accounting confirms a payment by hand.
    iban: Mapped[str | None] = mapped_column(String(34))


class Contact(Base):
    __tablename__ = "contacts"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    name: Mapped[str] = mapped_column(String(80))
    position: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(32))
    preferred_channel: Mapped[str] = mapped_column(String(8))  # email | phone | sms
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    sms_opt_in: Mapped[bool] = mapped_column(Boolean, default=True)
    tags: Mapped[list[str]] = mapped_column(default=list)
    portal_access: Mapped[bool] = mapped_column(Boolean, default=False)  # P12 customer portal
    company: Mapped[Company] = relationship()


class Contract(Base):
    __tablename__ = "contracts"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    number: Mapped[str] = mapped_column(String(20))
    product: Mapped[str] = mapped_column(String(80))
    monthly_value: Mapped[float] = mapped_column(Float)
    start: Mapped[datetime] = mapped_column(DateTime)
    end: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(16))  # active | expiring | ended


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    number: Mapped[str] = mapped_column(String(20))
    summary: Mapped[str] = mapped_column(String(160))
    total: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(
        String(16)
    )  # new | shipped | delivered | invoiced | returned
    created_at: Mapped[datetime] = mapped_column(DateTime)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)  # set when payments cover the total
    reminder_level: Mapped[int] = mapped_column(Integer, default=0)  # payment reminders sent, 0-3
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime)


class Ticket(Base):
    __tablename__ = "tickets"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(16), unique=True)
    subject: Mapped[str] = mapped_column(String(200))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"))
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id"))
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"))
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id"))
    status: Mapped[str] = mapped_column(String(16))
    priority: Mapped[str] = mapped_column(String(8))
    category: Mapped[str] = mapped_column(String(60))
    channel: Mapped[str] = mapped_column(String(8))
    tags: Mapped[list[str]] = mapped_column(default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)
    first_response_due: Mapped[datetime] = mapped_column(DateTime)
    resolution_due: Mapped[datetime] = mapped_column(DateTime)
    first_responded_at: Mapped[datetime | None] = mapped_column(DateTime)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)
    sla_paused_at: Mapped[datetime | None] = mapped_column(DateTime)
    merged_into_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"))
    escalated: Mapped[bool] = mapped_column(Boolean, default=False)
    satisfaction: Mapped[int | None] = mapped_column(Integer)  # 1-5 after resolution
    equipment_id: Mapped[int | None] = mapped_column(ForeignKey("equipment.id"))  # P12
    sla_calendar: Mapped[str] = mapped_column(String(10), default="24x7")  # 24x7 | business


class TicketMessage(Base):
    __tablename__ = "ticket_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"))
    kind: Mapped[str] = mapped_column(String(10))  # customer | reply | note | system
    agent_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id"))
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id"))
    body: Mapped[str] = mapped_column(Text)
    attachments: Mapped[list[str]] = mapped_column(default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Email(Base):
    __tablename__ = "emails"
    id: Mapped[int] = mapped_column(primary_key=True)
    thread_key: Mapped[str] = mapped_column(String(32))
    direction: Mapped[str] = mapped_column(String(3))  # in | out
    folder: Mapped[str] = mapped_column(String(8))  # inbox | sent | draft | archive
    mailbox_department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    from_addr: Mapped[str] = mapped_column(String(160))
    to_addr: Mapped[str] = mapped_column(String(160))
    cc: Mapped[str] = mapped_column(String(200), default="")
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    starred: Mapped[bool] = mapped_column(Boolean, default=False)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"))
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id"))
    agent_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id"))
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"))
    attachments: Mapped[list[str]] = mapped_column(default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    # demo: stored only | queued: waiting for SMTP | smtp: sent | smtp_failed | mailpit: received
    transport: Mapped[str] = mapped_column(String(12), default=_email_transport)
    transport_error: Mapped[str | None] = mapped_column(String(300))
    external_id: Mapped[str | None] = mapped_column(String(80), index=True)


class Sms(Base):
    __tablename__ = "sms"
    id: Mapped[int] = mapped_column(primary_key=True)
    direction: Mapped[str] = mapped_column(String(3))  # in | out
    phone: Mapped[str] = mapped_column(String(32))
    sender_id: Mapped[str] = mapped_column(String(16))
    body: Mapped[str] = mapped_column(Text)
    encoding: Mapped[str] = mapped_column(String(8))  # GSM-7 | UCS-2
    segments: Mapped[int] = mapped_column(Integer)
    cost_eur: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(10))  # queued | sent | delivered | failed | received
    error: Mapped[str | None] = mapped_column(String(120))
    provider_ref: Mapped[str] = mapped_column(String(24))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"))
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id"))
    agent_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id"))
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"))
    campaign: Mapped[str | None] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime)


class Call(Base):
    __tablename__ = "calls"
    id: Mapped[int] = mapped_column(primary_key=True)
    direction: Mapped[str] = mapped_column(String(3))  # in | out
    phone: Mapped[str] = mapped_column(String(32))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"))
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id"))
    agent_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id"))
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"))
    started_at: Mapped[datetime] = mapped_column(DateTime)
    wait_s: Mapped[int] = mapped_column(Integer, default=0)
    duration_s: Mapped[int] = mapped_column(Integer)
    outcome: Mapped[str] = mapped_column(String(16))
    notes: Mapped[str] = mapped_column(Text, default="")
    recording: Mapped[str | None] = mapped_column(String(80))
    transcript: Mapped[str | None] = mapped_column(Text)  # sales calls reviewed in P8


class Deal(Base):
    __tablename__ = "deals"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(160))
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id"))
    owner_id: Mapped[int] = mapped_column(ForeignKey("agents.id"))
    stage: Mapped[str] = mapped_column(String(16))
    value: Mapped[float] = mapped_column(Float)
    probability: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(32))
    expected_close: Mapped[datetime] = mapped_column(DateTime)
    lost_reason: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(12))  # call | email | meeting | todo | follow_up
    due_at: Mapped[datetime] = mapped_column(DateTime)
    duration_min: Mapped[int] = mapped_column(Integer, default=30)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    priority: Mapped[str] = mapped_column(String(8), default="normal")
    assignee_id: Mapped[int] = mapped_column(ForeignKey("agents.id"))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"))
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id"))
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"))
    deal_id: Mapped[int | None] = mapped_column(ForeignKey("deals.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Note(Base):
    __tablename__ = "notes"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id"))
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id"))
    body: Mapped[str] = mapped_column(Text)
    pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Article(Base):
    __tablename__ = "articles"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(60))
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10))  # published | draft
    visibility: Mapped[str] = mapped_column(String(10))  # internal | public
    author_id: Mapped[int] = mapped_column(ForeignKey("agents.id"))
    views: Mapped[int] = mapped_column(Integer, default=0)
    helpful: Mapped[int] = mapped_column(Integer, default=0)
    not_helpful: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class Template(Base):
    __tablename__ = "templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    channel: Mapped[str] = mapped_column(String(8))  # email | sms | reply
    name: Mapped[str] = mapped_column(String(80))
    subject: Mapped[str] = mapped_column(String(200), default="")
    body: Mapped[str] = mapped_column(Text)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    uses: Mapped[int] = mapped_column(Integer, default=0)


class SlaRule(Base):
    __tablename__ = "sla_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    tier: Mapped[str] = mapped_column(String(16))
    priority: Mapped[str] = mapped_column(String(8))
    first_response_min: Mapped[int] = mapped_column(Integer)
    resolution_min: Mapped[int] = mapped_column(Integer)
    calendar: Mapped[str] = mapped_column(String(10), default="24x7")  # 24x7 | business


class RoutingRule(Base):
    """Inbound email/SMS routing: first matching keyword wins."""

    __tablename__ = "routing_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(Integer)
    keyword: Mapped[str] = mapped_column(String(60))
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    category: Mapped[str] = mapped_column(String(60))
    priority: Mapped[str] = mapped_column(String(8))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class SavedView(Base):
    __tablename__ = "saved_views"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id"))  # None = shared
    filters: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id"))
    action: Mapped[str] = mapped_column(String(40))
    entity: Mapped[str] = mapped_column(String(20))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    summary: Mapped[str] = mapped_column(String(300))


class Setting(Base):
    """Small key-value settings, e.g. business hours."""

    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[dict[str, Any]] = mapped_column(default=dict)


class Webhook(Base):
    """An outbound webhook: CRM events are POSTed as signed JSON to the URL."""

    __tablename__ = "webhooks"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    url: Mapped[str] = mapped_column(String(300))
    secret: Mapped[str] = mapped_column(String(80))  # HMAC key, generated per webhook
    events: Mapped[list[str]] = mapped_column(default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class WebhookDelivery(Base):
    """One event for one webhook, with its retry state."""

    __tablename__ = "webhook_deliveries"
    id: Mapped[int] = mapped_column(primary_key=True)
    webhook_id: Mapped[int] = mapped_column(ForeignKey("webhooks.id"))
    event: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict[str, Any]] = mapped_column(default=dict)
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending|delivered|failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    response_code: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(String(300))
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime)


class CallReview(Base):
    """P8: the AI (or rule) review of one sales call, sent to the rep as a ticket."""

    __tablename__ = "call_reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    call_id: Mapped[int] = mapped_column(ForeignKey("calls.id"), unique=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id"), index=True)
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"))
    scenario: Mapped[str] = mapped_column(String(24))
    engine: Mapped[str] = mapped_column(String(8))  # rules | claude
    score: Mapped[int] = mapped_column(Integer)  # 0-100
    criteria: Mapped[list[dict[str, Any]]] = mapped_column(default=list)
    strengths: Mapped[list[str]] = mapped_column(default=list)
    improvements: Mapped[list[str]] = mapped_column(default=list)
    summary: Mapped[str] = mapped_column(Text, default="")
    manager_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime)


# ---- P9 hiring ----------------------------------------------------------------------------
class JobOpening(Base):
    """An open position with the criteria every candidate is measured against."""

    __tablename__ = "job_openings"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(24))  # which criteria set in hiring_data
    title: Mapped[str] = mapped_column(String(120))
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    hiring_manager_id: Mapped[int] = mapped_column(ForeignKey("agents.id"))
    location: Mapped[str] = mapped_column(String(80))
    employment: Mapped[str] = mapped_column(String(40))
    salary: Mapped[str] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(Text)
    criteria: Mapped[list[dict[str, Any]]] = mapped_column(default=list)
    status: Mapped[str] = mapped_column(String(8), default="open")  # open | closed
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Candidate(Base):
    __tablename__ = "candidates"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("job_openings.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(32))
    source: Mapped[str] = mapped_column(String(32))
    cv_text: Mapped[str] = mapped_column(Text)
    stage: Mapped[str] = mapped_column(String(10), default="new")
    # new | screened | interview | offer | hired | rejected
    stage_reason: Mapped[str | None] = mapped_column(
        Text
    )  # why a person moved it, required to reject
    stage_by_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id"))
    screen_engine: Mapped[str] = mapped_column(String(8), default="rules")
    screen_score: Mapped[int] = mapped_column(Integer, default=0)  # 0-100, a suggestion only
    screen_criteria: Mapped[list[dict[str, Any]]] = mapped_column(default=list)
    screen_summary: Mapped[str] = mapped_column(Text, default="")
    missing_musts: Mapped[list[str]] = mapped_column(default=list)
    applied_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class Scorecard(Base):
    """One interviewer's ratings after an interview, per criterion 1-4."""

    __tablename__ = "scorecards"
    id: Mapped[int] = mapped_column(primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id"), index=True)
    interviewer_id: Mapped[int] = mapped_column(ForeignKey("agents.id"))
    ratings: Mapped[dict[str, Any]] = mapped_column(default=dict)
    recommendation: Mapped[str] = mapped_column(String(12))  # strong_no | no | yes | strong_yes
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime)


# ---- P10 learning -------------------------------------------------------------------------
class QuizQuestion(Base):
    """A multiple-choice question about one knowledge base article."""

    __tablename__ = "quiz_questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("articles.id"), index=True)
    question: Mapped[str] = mapped_column(Text)
    options: Mapped[list[str]] = mapped_column(default=list)
    correct: Mapped[int] = mapped_column(Integer)  # index into options
    source: Mapped[str] = mapped_column(String(8), default="manual")  # manual | claude
    created_at: Mapped[datetime] = mapped_column(DateTime)


class LearningAssignment(Base):
    """A learning path given to one person, e.g. the TECH path for a new technician."""

    __tablename__ = "learning_assignments"
    id: Mapped[int] = mapped_column(primary_key=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id"), index=True)
    path_key: Mapped[str] = mapped_column(String(12))
    assigned_by_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id"))
    assigned_at: Mapped[datetime] = mapped_column(DateTime)
    due_at: Mapped[datetime] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)


class CardState(Base):
    """Where one person stands with one question: Leitner box 1-4 and when it is due again."""

    __tablename__ = "card_states"
    id: Mapped[int] = mapped_column(primary_key=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("quiz_questions.id"), index=True)
    box: Mapped[int] = mapped_column(Integer, default=1)  # 4 = learned
    due_at: Mapped[datetime] = mapped_column(DateTime)
    right: Mapped[int] = mapped_column(Integer, default=0)
    wrong: Mapped[int] = mapped_column(Integer, default=0)
    last_at: Mapped[datetime] = mapped_column(DateTime)


class AskLog(Base):
    """A question asked to the learning bot and what it answered."""

    __tablename__ = "ask_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id"), index=True)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text, default="")
    article_ids: Mapped[list[int]] = mapped_column(default=list)
    answered: Mapped[bool] = mapped_column(Boolean, default=False)  # False = knowledge gap
    engine: Mapped[str] = mapped_column(String(8), default="rules")
    helpful: Mapped[bool | None] = mapped_column(Boolean)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)  # gap closed by a new article
    created_at: Mapped[datetime] = mapped_column(DateTime)


class VoiceCall(Base):
    """P11: one call to the virtual agent, from the line menu to the end or the hand-over."""

    __tablename__ = "voice_calls"
    id: Mapped[int] = mapped_column(primary_key=True)
    line: Mapped[str] = mapped_column(String(12))  # customer | sales | tech
    phone: Mapped[str] = mapped_column(String(32))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"))
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id"))
    status: Mapped[str] = mapped_column(String(12), default="active")
    # active | resolved | ordered | transferred | ended
    engine: Mapped[str] = mapped_column(String(8), default="rules")
    state: Mapped[dict[str, Any]] = mapped_column(default=dict)  # the rules' memory between turns
    transferred_to_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id"))
    call_id: Mapped[int | None] = mapped_column(
        ForeignKey("calls.id")
    )  # the hand-over in the call log
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"))
    reason: Mapped[str] = mapped_column(String(160), default="")
    started_at: Mapped[datetime] = mapped_column(DateTime)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime)


class VoiceTurn(Base):
    """What the caller said, what the agent said, and the CRM lookups in between."""

    __tablename__ = "voice_turns"
    id: Mapped[int] = mapped_column(primary_key=True)
    voice_call_id: Mapped[int] = mapped_column(ForeignKey("voice_calls.id"), index=True)
    role: Mapped[str] = mapped_column(String(8))  # caller | agent | tool
    text: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(default=dict)
    at: Mapped[datetime] = mapped_column(DateTime)


class Equipment(Base):
    """P12: a machine the company has from us: what, where, warranty and service dates."""

    __tablename__ = "equipment"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))  # kávovar, konvektomat, ...
    model: Mapped[str] = mapped_column(String(80))
    serial: Mapped[str] = mapped_column(String(24))
    location: Mapped[str] = mapped_column(String(60))
    installed_at: Mapped[datetime] = mapped_column(DateTime)
    warranty_until: Mapped[datetime] = mapped_column(DateTime)
    last_service_at: Mapped[datetime | None] = mapped_column(DateTime)
    next_service_at: Mapped[datetime] = mapped_column(DateTime)


class PortalLink(Base):
    """A one-time sign-in link e-mailed to a contact. Only the hash of the token is stored."""

    __tablename__ = "portal_links"
    id: Mapped[int] = mapped_column(primary_key=True)
    contact_id: Mapped[int] = mapped_column(ForeignKey("contacts.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime)


class PortalSession(Base):
    """A signed-in customer. The cookie holds the token, the database only its hash."""

    __tablename__ = "portal_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    contact_id: Mapped[int] = mapped_column(ForeignKey("contacts.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime)


class BankStatement(Base):
    """One imported bank statement file."""

    __tablename__ = "bank_statements"
    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(120))
    imported_at: Mapped[datetime] = mapped_column(DateTime)
    imported_by_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id"))
    lines: Mapped[int] = mapped_column(Integer)
    new: Mapped[int] = mapped_column(Integer)
    duplicates: Mapped[int] = mapped_column(Integer)


class BankPayment(Base):
    """One line of a bank statement and what it was matched to.

    status: matched | partial | overpaid | suggested | unmatched | ignored | outgoing
    """

    __tablename__ = "bank_payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    statement_id: Mapped[int | None] = mapped_column(ForeignKey("bank_statements.id"))
    line_hash: Mapped[str] = mapped_column(String(64), unique=True)  # the same line twice = one
    booked_at: Mapped[datetime] = mapped_column(DateTime)
    amount: Mapped[float] = mapped_column(Float)  # negative = money going out
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    vs: Mapped[str] = mapped_column(String(10), default="")
    counter_iban: Mapped[str] = mapped_column(String(34), default="")
    counter_name: Mapped[str] = mapped_column(String(120), default="")
    message: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(10), index=True)
    rule: Mapped[str] = mapped_column(String(16), default="")  # how it was matched
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), index=True)
    suggested_order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"))
    approval_id: Mapped[int | None] = mapped_column(ForeignKey("approvals.id"))
    note: Mapped[str] = mapped_column(String(200), default="")
    resolved_by_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)


class Approval(Base):
    """A supplier invoice, an expense or a credit note going through approval steps.

    status: pending | approved | rejected | paid
    steps: [{"label", "approver_id", "decision": None|"approved"|"rejected", "at", "comment"}]
    """

    __tablename__ = "approvals"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(16), unique=True)
    kind: Mapped[str] = mapped_column(String(16))  # supplier_invoice | expense | credit_note
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    supplier: Mapped[str] = mapped_column(String(120), default="")
    supplier_vs: Mapped[str] = mapped_column(String(10), default="")
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"))
    amount: Mapped[float] = mapped_column(Float)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    requested_by_id: Mapped[int] = mapped_column(ForeignKey("agents.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    due_at: Mapped[datetime | None] = mapped_column(DateTime)  # supplier invoice due date
    status: Mapped[str] = mapped_column(String(10), index=True)
    steps: Mapped[list[dict[str, Any]]] = mapped_column(default=list)
    step: Mapped[int] = mapped_column(Integer, default=0)  # index of the step waiting now
    step_since: Mapped[datetime] = mapped_column(DateTime)  # when the current step started
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)
