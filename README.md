# Service Desk CRM

**Zhrnutie po slovensky:** Živé demo: https://vektra-crm-demo.onrender.com. Ukážkové CRM a servisný desk pre vymyslenú firmu Vektra Servis, ktorá predáva a servisuje gastro techniku. Má šesť oddelení (Technické centrum, Zákaznícke centrum, IT podpora, Obchodné centrum, Fakturácia, Logistika) a 45 vymyslených používateľov, medzi ktorými sa dá prepínať a vidieť, čo kto smie. Tikety majú SLA termíny, internú poznámku aj odpoveď zákazníkovi, zlúčenie a eskaláciu. K tomu e-mailové schránky so šablónami, simulovaná SMS brána s doručenkami, záznam hovorov s telefónom v prehliadači, firmy a kontakty s celou históriou, obchodné príležitosti, úlohy, znalostná báza, reporty a audit. Druhé kolo pridalo štyri veci: SLA, ktoré beží len v pracovnom čase a pozná slovenské sviatky; webhooky s HMAC podpisom, ktoré prijíma workflow v n8n a posiela e-mail vedúcemu zmeny; skutočný e-mail cez lokálny server Mailpit (SMTP von, prichádzajúca pošta sa sťahuje späť); a návrh zatriedenia e-mailov cez Claude s evalom proti pravidlám (Claude 100 % oddelení, pravidlá 35 %). Všetka pošta zostáva v Mailpite, nikam von neodchádza, a dáta sú vymyslené. Tretie kolo pridalo hodnotenie obchodných hovorov. Po každom hovore AI (alebo pravidlá bez AI) ohodnotí šesť častí hovoru, obchodník dostane spätnú väzbu ako tiket a vedúci obchodu vidí v profile každého obchodníka skóre 0 až 100 z kvality hovorov a uzavretých obchodov. Štvrté kolo pridalo nábor: tri otvorené pozície, uchádzači vo fázach od prihlášky po nástup, porovnanie životopisu s kritériami pozície (bez mena a osobných údajov, s citátom zo životopisu pri každom kritériu), rovnaké otázky na pohovor pre každého a hodnotiace hárky. Program uchádzačov len zoradí, zamietnuť môže iba človek s napísaným dôvodom. Piate kolo pridalo zaškolenie: kurz pre každé oddelenie z článkov znalostnej bázy, krátke testy s vetou z článku ako vysvetlením, opakovanie v intervaloch (zajtra, o 3 dni, o týždeň, o mesiac) a bot, ktorý odpovedá len z článkov, vždy povie zdroj a keď odpoveď nepozná, povie to a otázku zapíše vedúcemu ako medzeru v znalostiach. Šieste kolo pridalo hlasového asistenta na jednom telefónnom čísle s tromi linkami (zákaznícka, predaj, technická podpora): vybaví faktúry, stav objednávky, technické rady zo znalostnej bázy a objednávku tovaru, a keď sa nepohne ďalej, prepojí na človeka so zhrnutím. Telefonát je simulovaný v prehliadači. Siedme kolo pridalo zákaznícky portál na adrese `/portal`: zákazník sa prihlási odkazom z e-mailu, vidí svoje hlásenia, zariadenia so zárukou a prehliadkami, objednávky, faktúry a zmluvu, nahlási poruchu (portál mu medzitým ponúkne návod), odpovie, ohodnotí a objedná tovar. Nikdy nevidí cudzie firmy ani interné poznámky. Ôsme kolo pridalo sekciu Financie: schvaľovanie faktúr dodávateľov, výdavkov a dobropisov v krokoch podľa sumy (nikto neschvaľuje vlastnú žiadosť), výpis z banky spárovaný s vydanými faktúrami podľa variabilného symbolu, známeho účtu alebo mena a sumy (pri mene a sume len návrh pre človeka) a upomienky neplatičom. Deviate kolo pridalo MCP server, cez ktorý môže AI asistent (Claude Code alebo Claude Desktop) pracovať v CRM ako jeden používateľ: s jeho právami, predvolene len na čítanie, odpoveď zákazníkovi a schválenie faktúry až po potvrdení človekom a s označením v audit logu. Spustí sa jedným príkazom `docker compose up`.

A service desk and CRM for a made-up company that sells and services kitchen equipment for restaurants and hotels. Six departments, 45 fictional users with roles, and a few months of generated history: 500 tickets (40 of them feedback on sales calls), 478 emails, 294 text messages, 460 calls, 58 companies and 141 contacts. Everything you create (a ticket, a reply, an email, an SMS, a call) shows up in the ticket, in the customer timeline, in the reports and in the audit log. Email goes through a real SMTP server (Mailpit, running locally), and webhooks reach a real n8n workflow; nothing leaves your machine. SMS and phone are simulated.

**Live demo:** [vektra-crm-demo.onrender.com](https://vektra-crm-demo.onrender.com) (customer portal at [/portal](https://vektra-crm-demo.onrender.com/portal)). Made-up data and nothing leaves the server. A Cloudflare Worker ([`deploy/keep-awake`](deploy/keep-awake)) opens it every 10 minutes so the free server does not fall asleep; if it did, the first visit takes about a minute.

![Ticket list with saved views, status counts and filters](docs/screenshots/tickets.png)

```bash
docker compose up --build
```

| Port | What |
|---|---|
| http://localhost:8020 | the CRM |
| http://localhost:8025 | Mailpit: every email the CRM and n8n send, and the place to send mail *to* the CRM (SMTP on port 1025) |
| http://localhost:5678 | n8n with the `CRM udalosti` workflow already imported and published (n8n asks you to create a local owner account on first visit) |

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
| Settings | SLA targets per tier and priority and whether each runs 24/7 or in business hours, business hours and the list of days of rest, email routing rules, templates, users and roles, departments and teams, integrations (mail server status, webhooks, delivery log with retry), data reset |
| Obchodné hovory | Five sales people with a 0-100 score, their profile with the parts of the call and the trend, every reviewed call with quotes and transcript, a button that simulates a sales call and sends the feedback ticket |
| Nábor | Three open positions with a stage board, CV screening against the position's criteria with a quote per criterion, blind review, the same interview questions for everyone, scorecards, e-mails to the candidate, onboarding tasks |
| Zákaznícky portál | A separate app at `/portal` for customers: sign-in by e-mail link, their requests with status and promised time, machines with warranty and service dates, orders, invoices and contracts; new requests with a matching guide shown while typing; replies, ratings and orders; never another company's data or internal notes |
| Hlasová linka | One phone number with three lines and a virtual agent: invoices and order status, advice from the knowledge base, orders taken by phone, and a hand-over to a person with a summary when it cannot go on; voice in and out in the browser |
| Zaškolenie | A course per department built from the knowledge base, lessons with a quiz that quotes the article, spaced review, a bot that answers only from the articles with the source or says it does not know, and a team view with progress, most missed questions and knowledge gaps |
| Financie | Supplier invoices, expenses and credit notes approved step by step by amount, nobody approving their own; a bank statement CSV matched to our invoices (variable symbol, a known account, or name and amount as a suggestion for a person), partial payments and overpayments, outgoing money without an approval flagged; unpaid invoices and three levels of e-mail reminders |

The user switcher in the top bar changes who you are. Agents and supervisors see their own department; managers and admins see all of them. Changing SLA targets needs a manager, routing rules a supervisor, roles an admin.

| | |
|---|---|
| ![Ticket detail with conversation, composer and SLA panel](docs/screenshots/ticket-detail.png) | ![Company 360 view with the merged timeline](docs/screenshots/company-360.png) |
| ![Shared mailboxes](docs/screenshots/inbox.png) | ![SMS gateway with delivery log](docs/screenshots/sms-gateway.png) |
| ![Call log](docs/screenshots/calls.png) | ![Reports](docs/screenshots/reports.png) |

On a phone the tables collapse to the columns that matter and the menu moves behind a button:

<img src="docs/screenshots/mobile-tickets.png" width="260" alt="Ticket list on a phone"> <img src="docs/screenshots/mobile-ticket.png" width="260" alt="Ticket detail on a phone">

## Sales call coaching

Built into the CRM as its own section, **Obchodné hovory**. Details, rubric and decisions: [docs/sales-coaching.md](docs/sales-coaching.md).

```mermaid
flowchart LR
  R["Rep makes a sales call"] --> T["Transcript"]
  T --> AI["Review<br/>Claude or rules, 6 parts, 0-5 each, with quotes"]
  AI --> TK["Feedback ticket<br/>assigned to the rep"]
  AI --> P["Rep profile<br/>score 0-100, trend, strengths"]
  AI -- "score under 60" --> TS["Coaching task<br/>for the sales lead"]
  AI -- "webhook call.reviewed" --> N["n8n or any receiver"]
```

- **The review** rates opening, discovery, value for the customer, objection handling, the agreed next step and talk ratio, each 0 to 5 with a quote from the call. The call score (0 to 100) is the weighted average of the parts that could be judged: when the customer raised no objection, that part is "not judged" and its weight goes to the others.
- **Fair by design:** the call is judged, not the outcome (a lost deal can be a well-run call); accent, dialect and grammar are not judged; everyone gets the same rubric; the rep's score blends call quality (70 %) with closed-deal results (30 %), and a rep with few closed deals has the win rate pulled toward the team average, so one lucky deal does not make a beginner the best.
- **Who sees what:** the rep gets every review as a ticket and sees their own profile; the sales lead, managers and admins see all five profiles and a short note meant for coaching.
- **Engines:** a transparent set of text rules (free, used for the demo data and as the fallback) or Claude (`claude-opus-5-5`, `effort: medium`, structured output) with `CRM_AI_ENABLED=1`. Transcripts are generated: five demo skill profiles (balanced, good at questions but weak at closing, talks too much, average, improving) build calls from good, partial and poor versions of each part. Speech-to-text from a real recording is not part of the prototype. Measured below: on calls written in other words Claude ranks calls like the labels (0.95) and the rules do not (0.37).

![Five sales people with their scores and the rubric](docs/screenshots/coaching.png)

| | |
|---|---|
| ![A rep's profile: score, parts of the call, reviewed calls](docs/screenshots/coaching-rep-profile.png) | ![One reviewed call with quotes and the transcript](docs/screenshots/coaching-review.png) |
| ![The feedback ticket the rep receives](docs/screenshots/coaching-feedback-ticket.png) | <img src="docs/screenshots/coaching-mobile-profile.png" width="260" alt="Profile on a phone"> |

### Call review eval

[backend/evals/run_coaching_eval.py](backend/evals/run_coaching_eval.py) scores each part of a call against a label: good must get 4-5, partial 2-3, poor 0-1, and "no objection" must stay unjudged. Two sets: 24 generated calls (the level of every part is known from the generator) and 12 calls written for the eval in other words ([coaching_cases.jsonl](backend/evals/coaching_cases.jsonl): colloquial speech with grammar mistakes, a discount as the first answer, a lost deal after a well-run call). The paid run (2026-12-12, `claude-opus-5-5`, effort medium) stopped after 34 of 42 calls because the API key reached its monthly spending limit: 10 of the 12 written calls ran, the name-swap pairs did not.

| On the same 10 written calls | Rules | Claude |
|---|---|---|
| Part score in the labelled band | 50 % | 76 % |
| Within one point of the band | 74 % | 100 % |
| Rank correlation of the call score with the labels (Spearman) | 0.37 | 0.95 |
| Good call in colloquial Slovak with grammar mistakes (h08, labels say ~100) | 56 | 78 |
| Good call in other words than the rules know (h01) | 56 | 93 |

On the 24 generated calls the rules are better in band (78 % vs 66 %), as expected: they were written for those phrasings. Claude is stricter on the "partial" versions (a vague "I'll send you an offer" gets 1, the label says 2-3) and left only 2 of 6 calls without an objection unjudged. All four misses are the same follow-up scenario, where the customer says the cooks were afraid they could not set the oven up: that is a fair reading of a hidden objection, so the label is the weak part there, not the model. The rank correlation is the same (0.89 rules, 0.87 Claude). Cost: $1.40 for 34 calls, about $0.04 a call, median 17 s. Caveats: the written calls and their labels are by Claude, the family that is scored, and 10 calls is a small sample; the name-swap fairness test still has to run (the rules give the same score by construction).

```bash
uv run python evals/run_coaching_eval.py                        # rules, free
uv run python evals/run_coaching_eval.py --engine claude        # estimate only (~$1.90 for 42 calls)
uv run python evals/run_coaching_eval.py --engine claude --yes  # paid run, needs ANTHROPIC_API_KEY
```

## Hiring

Built into the CRM as its own section, **Nábor**. Details, criteria and decisions: [docs/hiring.md](docs/hiring.md).

```mermaid
flowchart LR
  A["Candidate applies"] --> B["CV without name,<br/>contact, age, address"]
  B --> S["Screening<br/>Claude or rules, each criterion<br/>meets / partly / not found + quote"]
  S --> L["Sorted list, missing hard<br/>requirements flagged"]
  L --> H{"A person decides"}
  H -- "interview" --> I["Invitation e-mail, same questions<br/>for everyone, scorecards"]
  H -- "reject, reason required" --> R["Polite e-mail,<br/>reason kept in history"]
  I --> O["Offer, hired:<br/>onboarding tasks"]
```

Modelled on how structured hiring works in Greenhouse and Workable: criteria are written before anyone reads a CV, every candidate gets the same interview questions, and interviewers fill in a scorecard each, without seeing each other's ratings first.

- **The screener only sorts.** Each criterion of the position gets *meets*, *partly* or *not found* with a quote from the CV; the match score 0-100 is the weighted sum. A missing hard requirement is flagged on the card, the candidate stays in the list. Moving a candidate to *rejected* needs a person and a written reason (at least 10 characters), and the candidate gets a polite e-mail. Hiring AI is a high-risk use under the EU AI Act (Annex III), so the human decision and the evidence for every point are part of the design, not an option.
- **Fairness:** name, e-mail, phone, date of birth, address and nationality are removed before the CV is judged; the rules use word stems, so a woman's CV with the same content scores the same (tested on all 729 combinations); a gap between jobs, the school and the writing style are not judged. **Blind review** (on by default) hides the name in the board and the detail and shows the anonymized CV.
- **Interview kit:** one question per criterion with what a good answer contains, plus a "check this" line where the CV says too little. Scorecards rate each criterion 1-4 with a recommendation; when interviewers disagree, the detail says so.
- **Who sees what:** managers and admins see every position, a department supervisor the positions of their department, agents none. Every change goes to the audit log and emits `candidate.applied` or `candidate.stage_changed` as a webhook.
- **Engines:** the text rules (free, used for the demo data and as the fallback) or Claude (`claude-opus-5-5`, `effort: low`, structured output) with `CRM_AI_ENABLED=1`. Demo CVs are generated from *meets / partly / nothing* versions of each criterion, so the right answer is known.

![Three open positions](docs/screenshots/hiring.png)

| | |
|---|---|
| ![Stage board of one position, blind review](docs/screenshots/hiring-job-board.png) | ![Candidate: screening with quotes, decision, scorecards](docs/screenshots/hiring-candidate.png) |
| <img src="docs/screenshots/hiring-mobile-candidate.png" width="260" alt="Candidate on a phone"> | |

### CV screening eval

[backend/evals/run_hiring_eval.py](backend/evals/run_hiring_eval.py) compares the level of every criterion with the label. Three sets: 30 generated CVs, 8 CVs written in other words ([hiring_cases.jsonl](backend/evals/hiring_cases.jsonl): "infolinka" instead of "zákaznícka linka", years written as "6 rokov", "papiere na osobné auto"), and 9 generated CVs again with a woman's name.

| Rules, 2026-12-12 | Generated (30) | Written in other words (8) | Name swap (9) |
|---|---|---|---|
| Criteria at the labelled level | 100 % | 85 % | 100 % |
| Hard requirements met but missed | 0 | 4 | 0 |
| Score difference man vs woman | | | 0 in all 9 |

The rules are exact on the phrasings they were written for and miss rephrasings: "Od marca 2018 doteraz" is not read as a period, "vodičák B" and "English C1" are not matched, so a strong candidate (w01) scored 45. That is the reason the screener never rejects and why the CV is always shown next to the score. The Claude run (47 CVs, estimate $0.63) has not been made: the API key is at its monthly limit until 2027-01-01. A second number worth watching is the ranking error: in 19 % of pairs a candidate who meets all hard requirements scores below one who does not, because nice-to-haves carry weight; the red "Chýba" line on the card is there for that.

```bash
uv run python evals/run_hiring_eval.py                        # rules, free
uv run python evals/run_hiring_eval.py --engine claude        # estimate only
uv run python evals/run_hiring_eval.py --engine claude --yes  # paid run, needs ANTHROPIC_API_KEY
```

## Finance: approvals and bank payments

A section of the CRM, **Financie**, for accounting and every head of department. Details: [docs/finance.md](docs/finance.md).

```mermaid
flowchart LR
  S["Bank statement CSV"] --> K{"Already imported?"}
  K -- yes --> D["skipped"]
  K -- no --> V{"Variable symbol<br/>or symbol in the message"}
  V -- found --> M["matched / partial / overpaid"]
  V -- no --> I{"Known account<br/>+ exact amount"}
  I -- one invoice --> M
  I -- no --> N{"Name + amount,<br/>or amount alone"}
  N -- one invoice --> SG["suggestion:<br/>a person confirms,<br/>the account is learned"]
  N -- none or several --> U["waits for a person"]
```

- **Approvals** of supplier invoices, expenses and credit notes: the head of the department always, accounting above 1 000 € and for every credit note, the management above 5 000 €. Nobody approves their own request (the step moves one level up), a rejection needs a reason, a request waiting more than two days on one person is marked stuck, and a reminder becomes a task for the approver.
- **Bank statements** in the CSV Slovak banks export, matched from the surest clue to the weakest; a payment is never booked on a guess. Importing the same statement twice books nothing twice. Payments of approved supplier invoices mark them paid, outgoing money without an approval is flagged.
- **Receivables**: what each customer still owes, days late, and three levels of reminder e-mails, at most one a week, through the same mail queue (Mailpit in Docker).
- **Rules only**: no model and no API key; the matching and the approval chain are plain functions in `finance.py` with their own tests.

| | |
|---|---|
| ![Approvals waiting for the head of accounting](docs/screenshots/finance-approvals.png) | ![A bank statement matched to invoices](docs/screenshots/finance-bank.png) |
| ![One request with its approval steps](docs/screenshots/finance-approval.png) | ![Unpaid invoices and reminders](docs/screenshots/finance-receivables.png) |

## Customer portal

The customers' own app at **http://localhost:8020/portal** on the same data. Details: [docs/customer-portal.md](docs/customer-portal.md).

```mermaid
flowchart LR
  E["Customer enters e-mail"] --> L["One-time link<br/>(15 min, Mailpit)"] --> S["Session cookie<br/>HttpOnly, /api/portal"]
  S --> P["Portal: requests, machines,<br/>orders, invoices, contract, guides"]
  P -- "new request: topic, machine, urgency" --> T["Ticket in the CRM<br/>channel portál, SLA by contract,<br/>auto-assigned, webhook"]
  T -- "agent's reply (not internal notes)" --> P
```

- **Sign-in without a password**: a one-time link by e-mail, hashed tokens, 5 links per hour, the same answer for unknown e-mails. Agents grant or take away access per contact in the CRM; taking it away signs the contact out.
- **Only their own company**: every query is filtered by the contact's company, another company's request is a 404, internal notes, priorities, assignees and internal tickets are never sent.
- **A request in customer words**: topic and urgency map to department and priority; the machine and serial number are added for the technician. While the customer types, a matching guide from the knowledge base is shown, so some requests never need to be sent.
- **Machines** (new `equipment` table): warranty, last and next service, open requests per machine; also a tab on the company page in the CRM.

| | |
|---|---|
| ![Portal overview](docs/screenshots/portal-home.png) | ![A new request with a matching guide](docs/screenshots/portal-new.png) |
| ![Machines with warranty and service dates](docs/screenshots/portal-equipment.png) | ![Orders and invoices](docs/screenshots/portal-orders.png) |
| <img src="docs/screenshots/portal-mobile.png" width="260" alt="Portal on a phone"> | ![Machines on the company page in the CRM](docs/screenshots/portal-crm.png) |

## Voice agent

Built into the CRM as its own section, **Hlasová linka**. Details: [docs/voice-agent.md](docs/voice-agent.md).

```mermaid
flowchart LR
  C["Caller dials<br/>+421 2 3300 4400"] --> M{"Menu"}
  M -- 1 --> CU["Customer line:<br/>invoices, orders, products"]
  M -- 2 --> SA["Sales:<br/>price list, order after a yes"]
  M -- 3 --> TE["Tech support:<br/>advice from the knowledge base"]
  CU & SA & TE -- "cannot go on, asked,<br/>discount, danger" --> H["Person in the department:<br/>summary + transcript in Hovory,<br/>voice.transferred webhook"]
```

- **One number, three lines.** The caller is recognised by the number. The customer line reads order and invoice status, the sales line builds an order item by item and creates it only after reading it back and hearing yes, technical support answers from the knowledge base (the learning bot's search, with its "I don't know" threshold).
- **A person takes over** when the caller asks, when the assistant misses twice, when advice did not help, for discounts, and at once for smoke, sparks or gas (after telling the caller to switch the device off). The person is picked in the line's department and gets the call in the call log with a summary, so the caller does not repeat anything.
- **Engines:** the rules (default, free) or Claude with tool use (`claude-opus-5-5`, `effort: low`, only the line's tools, prices from the price list, an order needs the caller's confirmation) with `CRM_AI_ENABLED=1`; any error falls back to the rules. The Claude path is tested with a fake client only, the API key is at its limit until 2027-01-01.
- **Voice** is the browser's own speech recognition and synthesis in Slovak; the server sees only text. A real line would add a telephony provider and streaming speech.

| | |
|---|---|
| ![A phone order on the sales line](docs/screenshots/voice-call.png) | ![A hand-over on the technical line](docs/screenshots/voice-handover.png) |
| ![The line menu](docs/screenshots/voice-menu.png) | <img src="docs/screenshots/voice-mobile.png" width="260" alt="Technical line on a phone"> |

## Learning bot

Built into the CRM as its own section, **Zaškolenie**. Details, eval and decisions: [docs/learning.md](docs/learning.md).

```mermaid
flowchart LR
  KB[("Published<br/>knowledge base articles")] --> C["Course per department:<br/>article + 2 questions per lesson"]
  C --> Q["Quiz: right option and<br/>the sentence that proves it"]
  Q --> R["Review: tomorrow, 3 days,<br/>a week, a month"]
  KB --> B["Ask the bot: BM25,<br/>Claude or rules"]
  B -- "found" --> A["Answer with a quote<br/>and the source article"]
  B -- "not found" --> G["\"Not in the knowledge base\"<br/>gap for the supervisor,<br/>knowledge.gap webhook"]
```

- **Lessons** are the department's published articles plus two shared ones (contracts, complaints), with 38 hand-written questions. The right option is sent to the browser only after answering, together with the sentence from the article that holds it.
- **Spaced review** with Leitner boxes: a wrong answer comes back tomorrow, a right one in 3 days, then a week, then a month (learned).
- **The bot answers only from the articles.** It names the source and quotes it; when the best article scores too low or covers too little of the question, it says "not in the knowledge base, I do not guess" and logs the question as a gap. The threshold was picked on a 36-question eval where a wrong answer counts twice as bad as "I don't know": the rules answer 18 of 28 answerable questions right, 3 wrongly, and say "I don't know" correctly on 6 of 8.
- **Supervisors** assign courses with a due date (hiring someone in Nábor adds this as an onboarding task) and see progress, accuracy, questions due, the questions most people miss, gaps with "Článok doplnený" to close them, and answers marked unhelpful.
- **Engines:** the rules (free, demo and fallback) or Claude (`claude-opus-5-5`, `effort: low`, structured output, answer only from the given articles) with `CRM_AI_ENABLED=1`. With Claude, supervisors can also draft new questions for a lesson. The Claude eval (estimate $0.31) waits for the API key limit.

![My courses, review and the bot answering with its source](docs/screenshots/learning.png)

| | |
|---|---|
| ![Lesson: article and quiz with the quoted sentence](docs/screenshots/learning-lesson.png) | ![Supervisor view: progress, knowledge gaps, most missed](docs/screenshots/learning-team.png) |
| <img src="docs/screenshots/learning-mobile-lesson.png" width="260" alt="Lesson on a phone"> | |

## MCP server: the CRM for an AI assistant

`crm-mcp` gives Claude Code or Claude Desktop 13 tools over the CRM: find and read tickets, companies and articles, list approvals and unpaid invoices, and (when enabled) add notes, change status, reply to a customer and decide an approval. Details: [docs/mcp.md](docs/mcp.md).

```bash
claude mcp add vektra-crm -e CRM_AGENT_ID=3 -- uv run --directory backend --extra mcp crm-mcp
```

- **The assistant is one CRM user.** The server only calls the REST API with that user's `X-Agent-Id`, so department visibility, roles and "only the current approver decides" come from the CRM itself.
- **Read-only by default**; write tools need `CRM_MCP_WRITE=1`. An e-mail to a customer and an approval decision return a preview first and act only on a second call with `confirm=true`.
- **Customer text is marked untrusted**, and the server instructions tell the model not to follow instructions inside it.
- **Every change is marked in the audit log** as made through the assistant.

## Integrations: business hours, webhooks, n8n, real email, AI triage

```mermaid
flowchart LR
  C["Customer mail client"] -- SMTP --> MP[("Mailpit<br/>:1025 SMTP, :8025 UI/API")]
  MP -- "HTTP API, every 3 s" --> CRM["CRM<br/>routing or Claude triage"]
  CRM -- "SMTP replies" --> MP
  CRM -- "outbox row in the same transaction" --> OB[("webhook_deliveries")]
  OB -- "POST, X-CRM-Signature HMAC-SHA256<br/>retry 30 s, 2 min, 10 min, 1 h" --> N8N["n8n workflow<br/>verify signature, 200 or 401"]
  N8N -- "escalated or urgent: SMTP" --> MP
```

**SLA in business hours.** Each SLA rule says whether its clock runs 24/7 or in business hours (Mon to Fri, 08:00 to 16:00 by default, editable in Settings). Business hours skip Slovak days of rest from Act 241/1993 Coll. § 2, with Easter computed, and they follow the 2026 amendment (§ 4b): 8 May and 15 September are working days in 2026 only. Premium contracts run 24/7, Business and Standard run in business hours. A Standard ticket that arrives on Saturday at 08:45 with an 8 hour target is due on Monday at 16:00. The ticket page says whether the clock is running right now.

![SLA settings with the clock column and business hours](docs/screenshots/settings-sla.png)

**Webhooks.** Ticket created, escalated and resolved events (plus a test event) are written to an outbox table in the same database transaction as the change, so an event is never sent for a change that rolled back, and never lost for one that committed. A background loop posts them with an `X-CRM-Signature: t=<unix time>,v1=<hex>` header, an HMAC-SHA256 of `"<t>.<raw body>"` with the webhook's secret, the same scheme Stripe uses. Failed deliveries retry after 30 s, 2 min, 10 min and 1 h, then stop as failed; Settings shows every attempt and can retry one by hand. The second webhook in the screenshot points at a host that does not exist, to show a retry waiting.

![Integrations: mail server status, webhooks, delivery log](docs/screenshots/settings-integrations.png)

**n8n.** The compose file starts n8n 3.5 with the workflow from [n8n/crm-events.json](n8n/crm-events.json) imported and published. A Code node recomputes the signature from the raw body and rejects anything older than 5 minutes or with a wrong signature with 401. Valid events get 200 at once; escalations and new urgent tickets then send an email to the shift lead through Mailpit.

| | |
|---|---|
| ![The n8n workflow](docs/screenshots/n8n-workflow.png) | ![A run that verified the signature and sent the email](docs/screenshots/n8n-execution.png) |

**Real email.** When `CRM_SMTP_HOST` is set (compose sets it), agent replies leave through SMTP and incoming mail is read from Mailpit's HTTP API every 3 seconds. Mailpit has no IMAP, so the reader uses its API; an IMAP reader would replace one small class. Each message is imported once (keyed by its Mailpit id). Mail to a department mailbox becomes a ticket; a reply whose subject carries `[TK-24363]` joins that ticket and reopens it. "Simulate inbound email" now really sends a message to Mailpit, so you can watch it arrive.

| | |
|---|---|
| ![Mailpit with customer mail, replies and n8n notifications](docs/screenshots/mailpit-inbox.png) | ![The notification n8n sent](docs/screenshots/mailpit-n8n-notification.png) |

**AI triage.** "Navrhnúť zatriedenie" on an email suggests department, category and priority with a one-line reason, and "Vytvoriť tiket podľa návrhu" creates the ticket with it. With `CRM_AI_ENABLED=1` and an API key, new inbound mail is triaged by Claude (`claude-opus-5-5`, `effort: low`, structured output validated by Pydantic) and the ticket gets an internal note saying so. Without a key, or on any error, the keyword rules decide, as before.

### Triage eval

[backend/evals](backend/evals) holds 48 labelled emails, eight per department: 9 contain a routing keyword, 23 describe the problem without one, 13 are tricky (a keyword that points to the wrong department, two topics in one mail), 3 are in English. `run_triage_eval.py` scores department, category and priority, and prints the cost estimate before it spends anything. The sales call reviewer has its own eval, see [Call review eval](#call-review-eval).

| Engine | Department | Category | Priority exact | Priority within one step | Cost |
|---|---|---|---|---|---|
| Keyword rules, 48 cases | 35 % | 21 % | 54 % | 96 % | free |
| Keyword rules, the 35 seed email templates | 54 % | 17 % | 60 % | 97 % | free |
| Claude `claude-opus-5-5`, effort low, 48 cases | **100 %** | **98 %** | **88 %** | 100 % | $0.35 for the run (69k input, 3.5k output tokens), median 1.4 s per email |

The rules get all keyword cases right and only 5 of 23 cases without a keyword, 3 of 13 tricky ones and none in English. Two caveats: the cases were written for this project by Claude, the same model family that is scored, so they likely read easier to it than real customer mail would; and 48 cases is small, so one mistake moves a score by 2 points. Results are in [backend/evals/results](backend/evals/results).

```bash
cd backend
uv run python evals/run_triage_eval.py --engine rules
uv run python evals/run_triage_eval.py --engine claude          # prints the estimate only
uv run python evals/run_triage_eval.py --engine claude --yes    # needs ANTHROPIC_API_KEY, about $0.35
```

## How it works

```mermaid
flowchart LR
  UI["React UI<br/>hash routes, one global refresh"] -- "JSON, header X-Agent-Id" --> API["FastAPI<br/>tickets, comms, customers, work, admin"]
  API --> DB[("SQLite<br/>one file")]
  API --> SLA["SLA clocks<br/>24/7 or business hours, pause on pending"]
  API --> OUT["Outbox<br/>webhooks, SMTP"]
  API --> SMS["Simulated SMS gateway<br/>segments, price, delivery"]
  API -. "optional, off by default" .-> AI["Claude<br/>summary, reply draft, triage"]
```

- **SLA.** Each ticket gets a first response and a resolution deadline from the rule for its company tier (Premium, Business, Standard) and priority. The rule also says whether time counts 24/7 or only in business hours (see above). The last quarter of a window is "at risk". While a ticket waits for the customer the resolution clock stops, and the deadline moves by the time it waited. Changing priority recomputes the deadlines.
- **Routing and assignment.** Inbound email is matched against keyword rules in order; the first match picks department, category and priority. With AI enabled, Claude decides instead and the rules are the fallback. New tickets go to the least loaded active agent in the team or department. Escalation moves the ticket to the supervisor of the target department.
- **SMS gateway.** Messages are checked for a valid +421 or +420 number and for the contact's SMS consent. Delivery is computed lazily from the creation time: queued, sent after 2 s, delivered after 6 s. Numbers ending in 99 fail at the operator, so the failure path is visible too.
- **Demo data.** One seeded generator (`random.Random(7)`) builds everything relative to the current time, so the dashboard always looks like today. The same seed gives the same companies, people and tickets.
- **AI assistant (optional).** The ticket page can summarize a ticket or draft a reply. Without a key it uses simple rules. With `CRM_AI_ENABLED=1` and `ANTHROPIC_API_KEY` in `.env` it calls Claude (`claude-opus-5-5`, `effort: low`) and falls back to the rules on any error. See [.env.example](.env.example).

## Public demo

Running at [vektra-crm-demo.onrender.com](https://vektra-crm-demo.onrender.com). `render.yaml` deploys the same Docker image to Render (free plan, Frankfurt): New, Blueprint, this repository. It runs with `CRM_PUBLIC_DEMO=1`:

- **No outside calls.** Webhooks cannot be added, changed or tested (otherwise anyone could make the server call a URL of their choice), queued deliveries are never sent, and without `CRM_SMTP_HOST` every e-mail stays in the demo database.
- **The customer portal** shows the sign-in link on screen instead of e-mailing it.
- **Fresh data.** The free plan has no disk and sleeps after 15 minutes without visitors; every start seeds the demo data again, so whatever a visitor changes is gone by the next one. The first visit after a pause waits about a minute.
- **No AI key.** The assistant, triage and the other AI features run on their rules.

## Run without Docker

```bash
cd backend && uv sync && uv run crm serve          # API and built UI on :8020 (simulated mail, no SMTP)
cd frontend && npm install && npm run dev          # dev server on :5180, proxies /api
```

`uv run crm seed` rebuilds the demo database.

## Tests

```bash
cd backend && uv run pytest -q && uv run ruff check src tests && uv run mypy src tests
cd frontend && npm test && npx oxlint src && npm run build
```

144 backend tests cover the public demo mode (no webhook can be added, changed, tested or sent), the MCP server (read-only by default, the user's own rights only, customer text marked untrusted, no e-mail or approval without a confirmed second call, the audit mark), the finance section (reading a Slovak bank export, the same line imported once, every matching rule including never guessing between two equal amounts, outgoing money without an approval, the approval chain by amount with nobody signing their own, step by step decisions with a reason for a rejection, reminders to approvers once a day, payment reminders once a week and only after the due date, a learned account, accounting-only access), the customer portal (one-time links, the hourly limit, sign-out, no other company's data, internal notes and internal tickets stay internal, the right department and priority, rating once and reopening within 14 days, list prices only, answers only from public guides, taking access away), the voice agent (knowledge base answers, hand-over rules per line including danger, orders only after a yes, the Claude tool loop with a fake client, fallback, the call log), the learning bot (word stems, an answer names and quotes its article, "I don't know" instead of guessing, every quiz answer is in its article, Leitner boxes, fallback from Claude, a lesson completes, gaps reach the supervisor, who may assign which course, drafting needs Claude), the CV screening (every level found on all generated combinations, the same score for a woman's CV, anonymization, a profile line is not practice, fallback from Claude, a rejection needs a reason, invitation and rejection e-mails, scorecards only after an interview, onboarding tasks, who sees which position), the call scoring (good beats partial beats poor in every scenario, an unjudged part costs nothing, win-rate shrinkage, fallback from Claude, the feedback ticket, who may see which profile, the coaching task), and the SLA clocks and pausing, business hours across weekends, Easter and the 2026 exceptions, webhook signing, retries and the outbox, SMTP sending and Mailpit import with a fake server, triage with a fake Claude client and its fallback, SMS encoding, segments and delivery, seed determinism, routing, auto-assignment, department visibility, role checks, merge, escalation, bulk changes, calls with follow-ups, report counts after a new ticket, the assistant without a key, and reset. CI runs both suites and checks that the Docker image starts and seeds.

## Stack

Python 3.12, FastAPI, SQLAlchemy 2, SQLite, uv, ruff, mypy, pytest. React 19, TypeScript, Vite, Tailwind CSS 4, IBM Plex Sans, vitest, oxlint. Mailpit, n8n, Docker and GitHub Actions.

All companies, people, phone numbers and emails are invented. Domains end in `.demo`.
