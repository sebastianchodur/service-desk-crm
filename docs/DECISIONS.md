# Decisions

Defaults chosen without asking, with the reason. Newest at the bottom.

| Date | Decision | Why |
|---|---|---|
| 2026-12-11 | SQLite in one file instead of Postgres | It is a demo. One file means one container, no setup, and a reset is a drop and re-seed in under a second. |
| 2026-12-11 | The user switcher sends `X-Agent-Id`, no login | The point is to show roles and departments quickly. A login screen with fake passwords would add nothing a reviewer can check. |
| 2026-12-11 | Email, SMS and calls are simulated inside the app | Nothing may reach a real person. The simulation still has the real rules: SMS segments and encoding, opt-in, invalid numbers, delivery states. |
| 2026-12-11 | SMS delivery is computed from the creation time when read, not by a background worker | Same visible behavior without a scheduler, and tests can check it with a fixed clock. |
| 2026-12-11 | SLA counts calendar minutes (24/7) and pauses only in `pending` | Business hours would need holiday calendars. Pausing on "waiting for customer" is the rule most desks use and is easy to verify. |
| 2026-12-11 | At risk means the last 25 % of the SLA window | Scales with the target: 15 minutes on a 1 hour target, 2 hours on an 8 hour one. |
| 2026-12-11 | Auto-assign picks the least loaded active agent, online first, ties to the lowest id | Deterministic, explainable, and testable. |
| 2026-12-11 | Seed data generated relative to "now" from a fixed seed | The dashboard always shows today's work, and the same seed gives the same story. |
| 2026-12-11 | The Claude assistant is off unless `CRM_AI_ENABLED=1` and a key are set, with a rule-based fallback | No paid calls by default. The page works the same way with or without a key. |
| 2026-12-11 | Hash routing and one global refresh counter instead of a router and a data library | Fewer dependencies. After any change every visible list reloads, which is enough at this data size. |
| 2026-12-12 | SLA rules choose 24/7 or business hours; business hours skip Slovak days of rest | Replaces the 24/7-only decision above. The holiday list comes from Act 241/1993 Coll. § 2 as published on Slov-Lex, with Easter computed. The 2026 amendment (§ 4b) makes 8 May and 15 September working days in 2026 only, so exceptions are kept per year. |
| 2026-12-12 | Premium runs 24/7, Business and Standard in business hours | Premium contracts pay for round-the-clock service; the others match the office hours of the service desk. |
| 2026-12-12 | The container sets `TZ=Europe/Bratislava` | Business hours are local time. In UTC an 08:00 opening would be 09:00 in winter and 10:00 in summer. |
| 2026-12-12 | Webhooks use an outbox table written in the same transaction, sent by a background loop | An event exists if and only if the change committed. A failing receiver never slows down or breaks the user's request. |
| 2026-12-12 | Webhook signature `t=<time>,v1=<HMAC-SHA256 of "t.body">`, 5 minute tolerance | The Stripe scheme: well known, the timestamp stops replays, and the receiver checks the raw body before parsing it. |
| 2026-12-12 | Retries after 30 s, 2 min, 10 min, 1 h, then failed; manual retry in Settings | Covers a receiver restart or a short outage without hammering it. Five attempts keep the log readable. |
| 2026-12-12 | Mailpit as the mail server; incoming mail read through its HTTP API | Real SMTP that never delivers outside the machine. Mailpit has no IMAP, so the reader uses the API; an IMAP reader would replace one class. |
| 2026-12-12 | Mail is imported once, keyed by `mailpit:<id>`; `[TK-xxxxx]` in the subject joins a ticket | Polling must be safe to repeat. The ticket tag is how most help desks thread replies without relying on mail headers. |
| 2026-12-12 | Seed and reset never send mail | Hundreds of generated emails must not flood Mailpit on every reset. |
| 2026-12-12 | n8n container bootstraps itself: first start, stop, import credential and workflow, publish, start | n8n creates its encryption key on first start, and importing before that fails. This makes `docker compose up` give a working workflow with no clicks. |
| 2026-12-12 | Claude triage with structured output, rules as fallback, off without a key | Same rule as the assistant: no paid calls by default, and the desk keeps working when the API fails. |
| 2026-12-12 | A schema change drops and reseeds the demo database at start | It is demo data. A migration tool would add more code than this project has tables. |
| 2026-12-12 | The eval prints a cost estimate and needs `--yes` before calling Claude | A paid run has to be a decision. The full run cost $0.35. |
| 2026-12-12 | P8 sales call coaching lives in the CRM repository as its own section and its own doc | It needs the CRM's reps, calls, deals and tickets. A separate repository would copy all of them. The portfolio still lists it as its own project. |
| 2026-12-12 | Six-part rubric, 0-5 per part with a quote, call score = weighted average of the judged parts | Each point has a reason the rep can check. A part the customer gave no chance for (no objection) is not judged instead of scored zero. |
| 2026-12-12 | Rep score = 70 % call quality (90 days) + 30 % results, win rate shrunk toward the team as if 4 more deals | Quality is what coaching can change; results matter but depend on territory and luck. Shrinkage stops one deal from deciding the ranking. |
| 2026-12-12 | Feedback reaches the rep as a ticket in the sales department; a call under 60 adds a coaching task for the lead | Reuses the queue the reps already work in, with SLA and history. The lead is only pinged when a call needs a conversation. |
| 2026-12-12 | Transcripts are generated from good, partial and poor versions of each part of a call | A prototype without real recordings. The reviewer sees only the text, and tests can check that good calls score above poor ones. |
| 2026-12-12 | Claude reviews with `effort: medium`, the rules are the free fallback and the demo engine | Judging a conversation needs more reasoning than routing an e-mail. The demo and the seed never make a paid call. |
| 2026-12-12 | The call reviewer is measured on generated calls and on calls written in other words, part by part against a score band | Generated calls alone would flatter the rules, which were written for them. Bands instead of exact points, because 2 vs 3 out of 5 is a judgement call even for people. |
| 2026-12-12 | Keep Claude as the engine for real calls, the rules only as the free fallback | On calls in other words Claude ranked calls like the labels (Spearman 0.95), the rules did not (0.37); about $0.04 a call. |
| 2026-12-12 | P9 hiring lives in the CRM repository as its own section and doc, like P8 | It needs the CRM's departments, people, e-mail, tasks, audit and webhooks. |
| 2026-12-12 | The screener sorts and flags, it never rejects; rejecting needs a person and a written reason | Hiring AI is high-risk under the EU AI Act (Annex III). A missed rephrasing must not silently drop a good candidate. |
| 2026-12-12 | Criteria per position with weights and must/nice, written before CVs are read; each gets meets / partly / not found with a quote | Structured hiring as in Greenhouse and Workable: the same yardstick for everyone, and each point has evidence a person can check. |
| 2026-12-12 | The CV is anonymized before screening, blind review is on by default in the UI | Name, age, address and nationality are where bias enters; the rules and Claude never see them. |
| 2026-12-12 | Experience counts only from lines with a period ("2019 – súčasnosť") or "N rokov" | The profile line "looking for a technician job" was counted as practice in the first version. |
| 2026-12-12 | Rule patterns use word stems; a test swaps every CV to a woman's version and compares scores | Slovak verbs change with gender ("pracoval/pracovala"); a pattern on the masculine form would score women lower. |
| 2026-12-12 | Same interview question per criterion for everyone, scorecards 1-4 per criterion with a recommendation | Structured interviews predict job performance better than free conversation and make candidates comparable. |
| 2026-12-12 | Claude screens with `effort: low`; the demo, seed and eval default never call it | Matching a CV to five criteria is extraction, not deep reasoning. The API key is at its limit until 2027-01-01, so P9 is shown with rules. |
| 2026-12-13 | P10 learning bot lives in the CRM repository as its own section and doc, like P8 and P9 | It needs the knowledge base, departments, people, tasks and webhooks; hiring hands new people over to it. |
| 2026-12-13 | Courses are built from the published knowledge base articles, not separate training material | One source of truth: fixing an article fixes the lesson, and the bot and the quiz never disagree. |
| 2026-12-13 | Quiz questions are written by hand; Claude may only draft extra ones, marked for review | A wrong question teaches a wrong fact. A test checks the right answers against the article. |
| 2026-12-13 | The bot answers only from the articles, always with the source, and says "I don't know" below a threshold | A new employee trusts the answer. A visible source lets them check it; an unanswered question becomes a task for the knowledge base. |
| 2026-12-13 | BM25 with 5-letter stems and an idf-weighted coverage check; threshold score 4.0 and coverage 0.15 from a sweep where a wrong answer costs 2 | Score alone answered off-topic questions from the closest article. The sweep makes the trade-off between "I don't know" and wrong answers visible. |
| 2026-12-13 | Spaced review with Leitner boxes (1, 3, 7, 30 days) | Simple to explain and to test; enough for 38 questions. |
| 2026-12-13 | Claude answers with `effort: low` from the top 4 articles; the demo, seed and eval default use the rules | Answering from given text is extraction. The API key is at its limit until 2027-01-01. |
| 2026-12-13 | P11 voice agent lives in the CRM repository as its own section and doc | It needs the contacts, orders, knowledge base, departments and the call log. |
| 2026-12-13 | One number with a menu of three lines, each with its own tools | A narrow job per line is easier to get right and to test than one agent that does everything; the menu also tells the caller a machine answers. |
| 2026-12-13 | The assistant hands over early: on request, after two misses, when advice did not help, for discounts, at once on danger | A caller stuck with a bot is the main failure of voice agents. A hand-over with a summary costs a person a minute; a wrong answer costs a customer. |
| 2026-12-13 | Orders are read back and created only after a yes; Claude's tool refuses without confirmation and prices come from the price list | An order is the one action with money attached; the model never sets a price. |
| 2026-12-13 | Speech in the browser (Web Speech API), text on the server; no telephony provider | A free, local demo. The engine stays the same when a provider is added in front of it. |
| 2026-12-13 | Claude with a manual tool loop per turn, `effort: low`, transcript resent as text; written and tested with a fake client only | Spoken replies must be short and fast. The API key is at its limit until 2027-01-01, so the real run waits. |
