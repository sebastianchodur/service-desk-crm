# Service Desk CRM

**Zhrnutie po slovensky:** Ukážkové CRM a servisný desk pre vymyslenú firmu Vektra Servis, ktorá predáva a servisuje gastro techniku. Má šesť oddelení (Technické centrum, Zákaznícke centrum, IT podpora, Obchodné centrum, Fakturácia, Logistika) a 45 vymyslených používateľov, medzi ktorými sa dá prepínať a vidieť, čo kto smie. Tikety majú SLA termíny, internú poznámku aj odpoveď zákazníkovi, zlúčenie a eskaláciu. K tomu e-mailové schránky so šablónami, simulovaná SMS brána s doručenkami, záznam hovorov s telefónom v prehliadači, firmy a kontakty s celou históriou, obchodné príležitosti, úlohy, znalostná báza, reporty a audit. Nič sa skutočne neodosiela a všetky dáta sú vymyslené. Spustí sa jedným príkazom `docker compose up`.

A service desk and CRM for a made-up company that sells and services kitchen equipment for restaurants and hotels. Six departments, 45 fictional users with roles, and a few months of generated history: 460 tickets, 478 emails, 294 text messages, 420 calls, 58 companies and 141 contacts. Everything you create (a ticket, a reply, an email, an SMS, a call) shows up in the ticket, in the customer timeline, in the reports and in the audit log. Nothing leaves the app: email, SMS and phone are simulated.

![Ticket list with saved views, status counts and filters](docs/screenshots/tickets.png)

```bash
docker compose up --build      # then open http://localhost:8020
```

The first start fills `data/crm.sqlite` (in a Docker volume) with the demo data. **Settings, Ukážkové dáta** resets it at any time.

Decisions and their reasons are in [docs/DECISIONS.md](docs/DECISIONS.md).

## What you can click through

| Area | What it does |
|---|---|
| Dashboard | Own open tickets, unassigned, breached and at-risk SLA, unread mail, today's tasks, open tickets per department, recent activity |
| Tickets | Scope tabs (mine, my team, all departments), status, priority, department, assignee, SLA, channel, tag, company tier and date filters, sorting, saved views, bulk changes |
| Ticket detail | Conversation with customer replies, agent replies, internal notes and system events; templates with placeholders; links to knowledge base articles; send by email and SMS; SLA timers; merge, escalate, reassign; related emails, SMS and calls; history |
| Email | Shared mailboxes per department, folders, unread and starred, threads, compose with templates, turn an email into a ticket, simulate an inbound email that routing rules turn into a ticket |
| SMS gateway | Send to contacts or numbers, live segment and price counter (GSM-7 vs UCS-2), opt-in check, delivery states that move from queued to sent to delivered or failed, campaigns, inbound replies |
| Calls | Browser dialer with a timer, outcome and notes, follow-up task, create a ticket from the call, call log with filters and stats |
| Companies and contacts | Company 360 view: contacts, tickets, contracts, orders, emails, SMS, calls, notes and one merged timeline; contract tier drives SLA |
| Sales | Pipeline kanban with drag and drop, weighted value, lost reasons |
| Tasks | List and week calendar, overdue tasks, linked to companies and tickets |
| Knowledge base | Articles per department, views and helpful votes, used from the ticket composer |
| Reports | Volume per day, SLA % per department, backlog age, categories, channels, CSAT, agent leaderboard, call, SMS and email stats, pipeline |
| Audit | Every change with who, when and what, filterable |
| Settings | SLA targets per tier and priority, email routing rules, templates, users and roles, departments and teams, data reset |

The user switcher in the top bar changes who you are. Agents and supervisors see their own department; managers and admins see all of them. Changing SLA targets needs a manager, routing rules a supervisor, roles an admin.

| | |
|---|---|
| ![Ticket detail with conversation, composer and SLA panel](docs/screenshots/ticket-detail.png) | ![Company 360 view with the merged timeline](docs/screenshots/company-360.png) |
| ![Shared mailboxes](docs/screenshots/inbox.png) | ![SMS gateway with delivery log](docs/screenshots/sms-gateway.png) |
| ![Call log](docs/screenshots/calls.png) | ![Reports](docs/screenshots/reports.png) |

On a phone the tables collapse to the columns that matter and the menu moves behind a button:

<img src="docs/screenshots/mobile-tickets.png" width="260" alt="Ticket list on a phone"> <img src="docs/screenshots/mobile-ticket.png" width="260" alt="Ticket detail on a phone">

## How it works

```mermaid
flowchart LR
  UI["React UI<br/>hash routes, one global refresh"] -- "JSON, header X-Agent-Id" --> API["FastAPI<br/>tickets, comms, customers, work, admin"]
  API --> DB[("SQLite<br/>one file")]
  API --> SLA["SLA clocks<br/>pause on pending"]
  API --> SMS["Simulated SMS gateway<br/>segments, price, delivery"]
  API -. "optional, off by default" .-> AI["Claude assistant<br/>summary and reply draft"]
```

- **SLA.** Each ticket gets a first response and a resolution deadline from the rule for its company tier (Premium, Business, Standard) and priority. Time counts 24/7. The last quarter of a window is "at risk". While a ticket waits for the customer the resolution clock stops, and the deadline moves by the time it waited. Changing priority recomputes the deadlines.
- **Routing and assignment.** Inbound email is matched against keyword rules in order; the first match picks department, category and priority. New tickets go to the least loaded active agent in the team or department. Escalation moves the ticket to the supervisor of the target department.
- **SMS gateway.** Messages are checked for a valid +421 or +420 number and for the contact's SMS consent. Delivery is computed lazily from the creation time: queued, sent after 2 s, delivered after 6 s. Numbers ending in 99 fail at the operator, so the failure path is visible too.
- **Demo data.** One seeded generator (`random.Random(7)`) builds everything relative to the current time, so the dashboard always looks like today. The same seed gives the same companies, people and tickets.
- **AI assistant (optional).** The ticket page can summarize a ticket or draft a reply. Without a key it uses simple rules. With `CRM_AI_ENABLED=1` and `ANTHROPIC_API_KEY` in `.env` it calls Claude (`claude-opus-5-5`, `effort: low`) and falls back to the rules on any error. See [.env.example](.env.example).

## Run without Docker

```bash
cd backend && uv sync && uv run crm serve          # API and built UI on :8020
cd frontend && npm install && npm run dev          # dev server on :5180, proxies /api
```

`uv run crm seed` rebuilds the demo database.

## Tests

```bash
cd backend && uv run pytest -q && uv run ruff check src tests && uv run mypy src tests
cd frontend && npm test && npx oxlint src && npm run build
```

28 backend tests cover the SLA clocks and pausing, SMS encoding, segments and delivery, seed determinism, routing, auto-assignment, department visibility, role checks, merge, escalation, bulk changes, calls with follow-ups, report counts after a new ticket, the assistant without a key, and reset. CI runs both suites and checks that the Docker image starts and seeds.

## Stack

Python 3.12, FastAPI, SQLAlchemy 2, SQLite, uv, ruff, mypy, pytest. React 19, TypeScript, Vite, Tailwind CSS 4, IBM Plex Sans, vitest, oxlint. Docker and GitHub Actions.

All companies, people, phone numbers and emails are invented. Domains end in `.demo`.
