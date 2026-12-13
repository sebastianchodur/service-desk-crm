# P12 Customer portal

**Zhrnutie po slovensky:** Zákaznícky portál pre firmy, ktoré Vektra Servis servisuje. Je to samostatná aplikácia na adrese `/portal` nad tými istými dátami ako CRM z projektu P7. Zákazník sa prihlási bez hesla odkazom z e-mailu. Potom vidí:
- svoje hlásenia so stavom a termínom;
- zariadenia so zárukou a dátumom prehliadky;
- objednávky a faktúry vrátane tých po splatnosti;
- servisnú zmluvu;
- návody.

Môže nahlásiť poruchu (téma, zariadenie, naliehavosť), odpovedať na hlásenie, ohodnotiť vyriešené hlásenie, objednať tovar z cenníka a opýtať sa návodov. Kým píše hlásenie, portál ponúkne návod, ktorý by mohol problém vyriešiť hneď. Hlásenie z portálu pristane v CRM ako tiket s kanálom „portál“ v správnom oddelení a s prioritou a SLA podľa zmluvy. Zákazník nikdy nevidí cudzie firmy, interné poznámky ani interné tikety. Dáta sú vymyslené.

| | | |
|---|---|---|
| <img src="screenshots/p12-mobile-login.png" width="240" alt="Sign-in on a phone"> | <img src="screenshots/p12-mobile-new.png" width="240" alt="A new request on a phone"> | ![A request with the conversation](screenshots/p12-ticket.png) |

## What the customer can do

| Screen | Shows | Can do |
|---|---|---|
| Prehľad | Open requests, requests waiting for the customer, unpaid and overdue invoices, the next service visit | Start a new request |
| Hlásenia | Open and resolved requests, status in plain words, the promised time (or that we are late) | Read the conversation, reply (reopens a resolved request within 14 days), rate once 1 to 5 |
| Nové hlásenie | Topics (fault, POS and IT, invoices, delivery, contract), the company's machines, three urgency levels | Submit; a matching guide is shown while typing |
| Zariadenia | Model, place, serial number, warranty, last and next service, open requests per machine | Report a fault on that machine (serial number filled in) |
| Objednávky | Orders with status, invoice number, due date, paid or overdue | Order goods from the price list |
| Zmluva | Contracts, monthly fee, end date, the service level, the company's details | |
| Návody | Public guides by category | Ask a question; the answer comes only from the guides |

## How a request reaches the CRM

The customer picks a topic and urgency instead of a department and priority:

| Topic | Department | | Urgency | Priority |
|---|---|---|---|---|
| Porucha zariadenia | Technické centrum | | Prevádzka stojí | urgent |
| Pokladnica a IT | IT podpora | | Obmedzuje nás to | high |
| Faktúra a platby | Fakturácia | | Otázka alebo drobnosť | normal |
| Doručenie a vrátenie | Logistika | | | |
| Zmluva a iné | Zákaznícke centrum | | | |

The request then goes through the same `create_ticket` as every other channel:
- SLA from the company's contract;
- auto-assignment to the least loaded agent;
- a confirmation e-mail;
- the `ticket.created` webhook.

An urgent request therefore also reaches the shift lead through n8n. The machine and the callback number are added to the first message. In the CRM, the company page has a **Zariadenia** tab, and every contact has a button to grant or take away portal access. Taking access away signs the contact out at once.

## Security

- **Sign-in by link, no password.** The link is valid 15 minutes and works once. At most 5 links per contact per hour. Only SHA-256 hashes of link and session tokens are stored.
- **Session cookie.** It is `HttpOnly`, `SameSite=Lax` and limited to `/api/portal`, and lasts 7 days. Signing out ends it on the server.
- **The login answers the same for every e-mail,** so nobody can find out who is a customer.
- **Every query is filtered by the signed-in contact's company.** Another company's request returns 404, as if it did not exist.
- **The customer sees only replies to them.** Internal notes, the priority, the assignee and internal tickets (call coaching from P8) are not sent to the portal at all. They are not merely hidden in the page.
- **Orders take prices from the price list**, with at most 50 pieces per item. This is the same `place_order` the voice line (P11) uses.
- **The sign-in e-mail goes straight to SMTP** and not into the CRM mailbox, so agents never see a working link.

Two things exist only for the demo:
- the list of sample contacts on the sign-in page;
- the link shown on the page when no mail server is configured.

With Docker the link arrives in Mailpit at http://localhost:8025.

## Guides

The knowledge base had articles written for agents, and their visibility was random. Now:
- agent procedures are internal;
- three articles that suit customers as they are stay public;
- eight new guides written for customers are added, for example "Kávovar Barista Pro hlási chybu E12" and "Chladiaca vitrína alebo box nechladí".

The portal answers questions and suggests guides with the P10 search, which uses the same "I don't know" threshold. It searches only the published public articles and shows the whole guide. The P10 evaluation gives the same result as before the change.

## Tests

11 tests in `tests/test_portal.py`:
- the login gives the same answer for unknown and known e-mails, and a link works only once;
- the hourly limit;
- sign-out;
- no data from another company (requests, replies, machines);
- internal notes stay internal;
- a request lands in the right department and priority with the machine attached;
- rating works once and a resolved request reopens within 14 days, but not a closed one;
- orders use list prices and reject unknown goods or too many pieces;
- help answers only from public articles;
- taking access away signs the customer out;
- internal coaching tickets never appear;
- only your own messages are marked as yours.

## Why it is in the CRM repository

The portal shares the database, tickets, SLA rules, e-mail, webhooks and price list with the CRM. A separate repository would have to copy them or call them over a network. It is therefore a separate app in the same repository and the same build:
- `frontend/portal.html` and `frontend/src/portal/`;
- `backend/src/crm/api/portal.py`.

It has its own sign-in and its own API prefix, and the staff CRM code never runs in it.

## What a production version would add

- Several people per company with roles (who may order, who sees invoices), managed by the customer's admin.
- Invoices as PDF downloads and online payment.
- Photos attached to a request.
- Notifications by e-mail or SMS when a request changes.
- The portal on its own domain with HTTPS and secure cookies (`CRM_SECURE_COOKIES=1`).
