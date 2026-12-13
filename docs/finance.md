# Finance: approvals and bank payments

**Zhrnutie po slovensky:** Sekcia Financie v CRM rieši dve rutiny, ktoré vo firme berú čas účtovníčke aj vedúcim.

**Schvaľovanie.** Faktúry dodávateľov, výdavky a dobropisy prechádzajú krokmi podľa pravidiel:
- vedúci oddelenia schvaľuje vždy;
- nad 1 000 € kontroluje aj Fakturácia, dobropis vždy;
- nad 5 000 € podpisuje aj vedenie firmy;
- nikto neschvaľuje vlastnú žiadosť;
- zamietnutie musí mať dôvod.

Je vidno, na kom sa žiadosť zasekla a ktorá faktúra má blízko splatnosť. Schvaľovateľovi sa dá poslať pripomienka.

**Platby z banky.** Výpis z banky (CSV) sa spáruje s vydanými faktúrami podľa variabilného symbolu, symbolu v správe, známeho účtu platiteľa alebo podľa mena a sumy. Pri mene a sume ide len o návrh, ktorý potvrdí človek. Čiastočné platby a preplatky sa označia. Úhrada schválenej faktúry dodávateľa ju označí ako uhradenú. Odchádzajúca platba bez schválenia sa ukáže ako podozrivá. Ten istý riadok výpisu sa nezapíše dvakrát.

K tomu prehľad neuhradených faktúr a tri stupne upomienok e-mailom, najviac jedna za týždeň. Všetko funguje na pravidlách, bez AI a bez API kľúča. Dáta sú vymyslené.

| | |
|---|---|
| ![Approvals waiting for the head of accounting](screenshots/finance-approvals.png) | ![One request with its approval steps](screenshots/finance-approval.png) |
| ![A bank statement matched to invoices](screenshots/finance-bank.png) | ![Unpaid invoices and reminders](screenshots/finance-receivables.png) |
| ![Approved items waiting for payment](screenshots/finance-payable.png) | <img src="screenshots/finance-mobile.png" width="260" alt="Bank payments on a phone"> |

## Who sees what

Accounting (the Fakturácia department), managers and admins see the whole section. Everybody else sees **Na schválenie** (what waits for them) and **Žiadosti** (what they asked for, and what their department asked for if they are a supervisor). Bank payments and receivables are refused with 403 for them.

## Approvals

```mermaid
flowchart LR
  R["Request: supplier invoice,<br/>expense or credit note"] --> H["Head of the<br/>department"]
  H -- "over 1 000 €<br/>or a credit note" --> F["Accounting"]
  F -- "over 5 000 €" --> B["Management"]
  H & F & B -- "rejected, with a reason" --> X["Rejected"]
  B --> A["Approved:<br/>waits for payment"]
  A -- "payment order CSV,<br/>bank statement" --> P["Paid"]
```

`finance.approval_steps()` builds the chain when the request is created and stores it with the request, so a later change of the rules does not change requests already on their way.

- **Nobody approves their own request.** If the requester is the approver of a step, that step goes to the management; if the management itself asks, to its deputy. Someone who already signs is not asked twice (the head of accounting asking for her own department gets one step, the management).
- **Only the person whose step it is can decide.** A rejection needs at least a short reason; the requester sees it on the request.
- **Stuck and due soon.** A request waiting more than 2 days on one person is marked stuck; a supplier invoice due within 3 days is marked in red. The requester or accounting can send a reminder: a task for the approver, at most once a day.
- **Webhooks** `approval.requested` (each time a request waits for someone) and `approval.decided`, for n8n or a chat notification.
- **Paying.** Approved items can be downloaded as a payment order CSV for the bank. When the payment shows up on the statement, the item becomes paid.

## Matching a bank statement

The importer reads the CSV that Slovak internet banking exports: semicolons, a decimal comma, `d.m.yyyy` dates, header names with or without diacritics. Each line gets a key (the bank's reference, or date, amount, symbol, account and message), so importing the same statement twice books nothing new.

An incoming payment is matched from the surest clue to the weakest:

| Clue | Result |
|---|---|
| Variable symbol of an open invoice | matched, partial (still owed) or overpaid |
| The symbol written only in the message (`FA 2600133 dakujeme`) | the same |
| The account the company paid from before and the exact amount of one of its open invoices | matched, even with a typo in the symbol |
| The payer's name and the exact amount | a suggestion, a person confirms it |
| The exact amount alone, if exactly one open invoice has it | a suggestion |
| Two open invoices with the same amount and nothing else | not matched: never guess |

Interest and bank fees are recognised and set aside. Outgoing payments are matched to approved supplier invoices by symbol (or supplier name and amount); an outgoing payment that matches nothing is flagged: *money left without an approved invoice*.

When a person confirms a payment from an account the CRM did not know, the account is saved with the company, so the next payment from it is matched by rule 3. An invoice is paid once its payments cover the total, so two partial payments close it.

**Načítať ukážkový výpis** builds a statement from today's open invoices with every case once: three payments by the book, a symbol only in the message, a half payment, an overpayment, a typo in the symbol from a known account, a payment without a symbol, an unknown payer, a bank fee, two supplier payments, one outgoing payment without an approval, and one line the bank sent twice.

## Receivables and reminders

Invoices are due 14 days after issue (the same date the customer portal shows). The list shows what is still owed, partial payments, and how many days late. A reminder is an e-mail from the Fakturácia mailbox to the company's main contact, in three steps (a polite reminder, a second one with 7 days, a last one before supplies stop), at most one a week and only after the due date. It goes out through the same mail queue as every other e-mail, so with Docker it lands in Mailpit.

## Data

New tables `approvals`, `bank_statements` and `bank_payments`; `companies.iban` (the learned account) and `orders.reminder_level` and `reminded_at`. The seed gives every paid invoice the payments behind it on weekly statements, leaves the newest invoices unpaid for the demo statement, sends earlier reminders for very late invoices, and creates 27 requests in every state, some stuck and one due in two days.

## Not done

Reading supplier invoices from PDF (the invoice pipeline project does that), real bank connections (PSD2 or camt.053 XML), VAT and booking into an accounting system, approval limits edited in Settings, substitutes during holidays, and partial approval.
