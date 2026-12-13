# P11 Voice agent

**Zhrnutie po slovensky:** Prototyp hlasového asistenta na jednom telefónnom čísle, postavený ako sekcia „Hlasová linka“ v CRM z projektu P7. Volajúci si vyberie linku: 1 zákaznícka linka (faktúry, stav objednávky, otázky k produktom a zmluvám), 2 predaj (cenník a objednávka tovaru), 3 technická podpora (poruchy a chybové kódy). Asistent rieši, čo vie z dát CRM a znalostnej bázy. Keď sa nepohne ďalej, keď rada nepomohla, keď volajúci chce človeka, pri zľave alebo pri nebezpečenstve (dym, iskrenie, plyn), prepojí hovor na človeka z príslušného oddelenia a pošle mu zhrnutie a prepis. Telefonát je simulovaný v prehliadači: hovoriť sa dá mikrofónom (Chrome) alebo písať a asistent odpovedá hlasom. Predvolene beží na pravidlách, Claude s nástrojmi do CRM sa zapína v `.env`. Dáta sú vymyslené.

## The flow

1. The caller dials the one number. The menu says that a virtual assistant answers and that the call is recorded, offers the three lines, and says "I want a person" works at any time.
2. The caller is identified by the number (a contact in the CRM); the greeting names the company. An unknown number can still call; sales then asks for the company name or IČO.
3. The assistant works on the line's task with CRM lookups; each lookup is shown in the transcript ("asistent pozerá objednávky a faktúry").
4. The call ends in one of four ways: **resolved** by the assistant, **ordered**, **transferred** to a person, or the caller hung up.
5. A hand-over picks a person in the line's department (online first, an agent before a supervisor, then the one with fewer hand-overs), writes the call into **Hovory** with the summary and transcript, and emits the `voice.transferred` webhook.

## What each line can do

| Line | Assistant does | Hands over when |
|---|---|---|
| 1 Zákaznícka linka | Order and invoice status by number or the caller's last three orders, due date of invoices, answers from the knowledge base | asked, two questions it cannot answer, the answer did not help |
| 2 Predaj | Prices from the price list, builds the order item by item with quantities, reads it back with the total and creates it only after a yes | asked, a discount or individual price, it cannot find the company or the goods twice |
| 3 Technická podpora | Advice from the knowledge base (error codes, cooling, seals); if it has none, asks for the device and the error code once | asked, still no advice, the advice did not help, smoke, sparks or gas (first: switch it off) |

## Engines

- **Rules** (default, free): keyword intents, a small state per call (cart, waiting for a yes, misses), the knowledge base search from P10 (BM25 with the same "I don't know" threshold), product matching by word stems with the quantity said before the product.
- **Claude** (`claude-opus-5-5`, `effort: low` for a short spoken reply) with `CRM_AI_ENABLED=1`: a manual tool-use loop per caller turn with the line's tools only (`orders`, `knowledge`, `find_company`, `catalog`, `create_order`, `transfer`, `end_call`). The prompt keeps answers to two sentences, facts only from tools, and the same hand-over rules. `create_order` refuses without `confirmed_by_caller` and takes prices from the price list, not from the model. Any error or refusal falls back to the rules for that turn. **Not run against the API yet** (the key is at its limit until 2027-01-01); tests use a fake client.
- **Voice:** the browser's Web Speech API, speech recognition in `sk-SK` (Chrome, Edge) and speech synthesis. The server only sees text.

## Tests

10 tests in `tests/test_voice.py`: knowledge base answers and "did it help", hand-over on no advice, failed advice and danger, "person" on every line, invoice lookup and two misses, an order only after a yes with the right quantities, cancel and discount, the Claude tool loop with a fake client (tools per line, effort, tool results sent back), no order without confirmation, fallback on refusal, the API flow (the cart survives between requests, the hand-over lands in the call log, a finished call takes no more turns) and who sees which calls.

## What a production version would add

- A real number through a telephony provider (Twilio, Vonage) with streaming speech to text and text to speech, barge-in and silence handling.
- The hand-over as a warm transfer of the live call, not only a record, and opening hours with a callback when nobody is online.
- An eval of recorded calls: right line, right answer, hand-overs that came too late or too early.
- Caller verification before reading out invoices (a PIN or the invoice number), as the demo reads them to anyone calling from a known number.
