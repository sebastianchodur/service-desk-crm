# P9 Hiring

**Zhrnutie po slovensky:** Prototyp náboru, postavený ako samostatná sekcia „Nábor“ v CRM z projektu P7. Firma má tri otvorené pozície (servisný technik, obchodník, operátor zákazníckeho centra), každá s kritériami a váhami. Keď príde životopis, odstránia sa z neho osobné údaje a porovná sa s kritériami: pri každom „spĺňa“, „čiastočne“ alebo „nenašlo sa“ a citát zo životopisu. Program uchádzačov len zoradí a označí chýbajúce povinné požiadavky. Pozvať, zamietnuť aj prijať môže iba človek, zamietnutie musí mať napísaný dôvod. Na pohovore dostane každý rovnaké otázky a hodnotitelia vyplnia hodnotiace hárky. Uchádzač dostáva e-maily (potvrdenie, pozvánka, zdvorilé zamietnutie), prijatý človek spustí úlohy na nástup. Životopisy sú vymyslené.

## The flow

1. A candidate applies. In the demo, **Pridať uchádzača** takes a pasted CV, or **Vymyslený uchádzač na ukážku** generates one.
2. The CV is anonymized (name, e-mail, phone, date of birth, address, nationality, marital status removed) and screened against the position's criteria.
3. The candidate gets a confirmation e-mail that says a person reads the CV and that a program helps with the first sorting.
4. The hiring manager sees the stage board: New, Screened, Interview, Offer, Hired, Rejected. Cards show the match score and missing hard requirements; names are hidden while blind review is on.
5. Interview: the candidate gets an invitation e-mail and the hiring manager a calendar task. The detail shows one question per criterion with what a good answer contains, and a "check this" line where the CV says too little.
6. Each interviewer fills in a scorecard: every criterion 1 (does not meet) to 4 (excellent) and a recommendation from "definitely not" to "definitely yes". Disagreement is flagged.
7. Reject needs a written reason and sends a polite e-mail; the reason stays in the history so it can be explained. Hired creates five onboarding tasks for the hiring manager (access, safety training, a mentor week, a talk after the first month, and assigning the department course in Zaškolenie, see [P10](P10-learning.md)).

## Positions and criteria

| Position | Hard requirements (must) | Nice to have |
|---|---|---|
| Servisný technik gastro zariadení (TECH) | Electrical qualification § 21/22 of decree 508/2009 (25 %), 2+ years of service or maintenance (25 %), driving licence B (15 %) | Gastro equipment (20 %), talking to customers on site (15 %) |
| Obchodník pre gastro prevádzky (SALES) | 2+ years of B2B sales (30 %), driving licence B (15 %) | CRM and pipeline (15 %), results in numbers (20 %), gastro segment (20 %) |
| Operátor zákazníckeho centra (CUST) | 1+ year in customer support (30 %), English B1 (20 %) | Ticketing system (20 %), written communication (15 %), shifts (15 %) |

**Match score** = Σ weight × level / 2, where level is 2 (meets), 1 (partly) or 0 (not found), scaled to 100. It sorts the list and nothing else.

## Fairness rules

- Only the criteria of the position count, each with a quote from the CV as evidence.
- Personal data is removed before screening; blind review hides the name in the UI by default.
- A gap between jobs, the school's name and the writing style are not judged.
- The rules use word stems, so the same CV written by a woman scores the same; a test checks it on every generated combination and the eval on a name-swap set.
- A missing hard requirement is flagged, never used to reject. Rejecting is a human action with a reason.
- The Claude prompt says the same and adds: do not infer age, gender, origin, family status, health or address.

## Engines

- **Rules** (default, free): for experience, the lines with a period (`2019 – súčasnosť`) or `N rokov` that match the field, summed against the minimum years; for the other criteria, a pattern for "meets" and a weaker one for "partly".
- **Claude** (`CRM_AI_ENABLED=1` and a key): one structured-output call per CV, `claude-opus-5-5`, `effort: low`, with server-side fallback for refusals. Any error falls back to the rules. Estimated cost about $0.013 per CV.

## Eval

See [README: CV screening eval](../README.md#cv-screening-eval). Rules: 100 % on generated CVs, 85 % on CVs written in other words, 0 points difference on the name swap. The Claude run waits until the API key's limit resets on 2027-01-01.

## What a production version would add

- Parsing PDF and Word CVs, and an application form on the careers page.
- The candidate's consent and a retention period for CVs (GDPR), with deletion after it.
- Calibration meetings for interviewers and the scorecard hidden until each has submitted.
- Real interview scheduling against calendars.
- A regular check of pass rates by group, as the EU AI Act expects for high-risk systems.
