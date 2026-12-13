# P10 Learning bot

**Zhrnutie po slovensky:** Prototyp zaškolenia, postavený ako samostatná sekcia „Zaškolenie“ v CRM z projektu P7. Každé oddelenie má kurz zo svojich článkov znalostnej bázy (plus dva spoločné: zmluvy a sťažnosti). Lekcia je článok a dve otázky s výberom odpovede; po odpovedi človek vidí vetu z článku, ktorá ju dokazuje. Pokazená otázka sa vráti zajtra, správna o 3 dni, potom o týždeň, potom o mesiac (Leitnerove krabice). Bot odpovedá na otázky len z článkov, vždy povie zdroj a keď odpoveď v článkoch nie je, povie „nehádam“ a otázku zapíše vedúcemu ako medzeru v znalostnej báze. Vedúci vidí pokrok tímu, najčastejšie chyby v testoch a otázky bez odpovede, a prideľuje kurzy. Nový zamestnanec z náboru (P9) dostane úlohu prideliť mu kurz. Dáta sú vymyslené.

## The flow

1. A supervisor assigns a department course with a due date (default 14 days). Hiring someone in P9 adds this as an onboarding task.
2. The person opens a lesson: the article on the left, two multiple-choice questions on the right. The right answer is not sent to the browser before answering.
3. After each answer the lesson shows whether it was right, the correct option, and the sentence from the article that holds it ("V článku: …").
4. A lesson is done when every question was answered right at least once; the course is done when every lesson is.
5. **Review** gives up to 10 questions that are due. Leitner boxes: a right answer moves a question one box up (tomorrow, 3 days, a week, a month = learned), a wrong one sends it back to tomorrow.
6. **Ask the knowledge base**: a free question. The answer quotes the article and names it as the source, with a link. If the articles do not hold the answer, the bot says so and does not guess. The person can mark an answer as unhelpful.
7. The supervisor's **Tím** tab: progress per person (lessons, accuracy, questions due, due date), the questions most people get wrong (a hint that the article is unclear), questions the bot could not answer (each one a topic for a new article, with "Článok doplnený" to close it), and answers marked unhelpful.

## Courses

| Department | Course |
|---|---|
| Technické centrum | Technik: servis a diagnostika |
| Zákaznícke centrum | Zákaznícke centrum: prvá línia |
| IT podpora | IT podpora: pokladnice a siete |
| Obchodné centrum | Obchod: ponuky a ceny |
| Fakturácia | Fakturácia: doklady a pohľadávky |
| Logistika | Logistika: zásielky a vratky |

Each course is the two shared articles plus the department's articles, published ones only: publishing an article adds its lesson, a draft is left out (in the demo data 2 to 4 lessons per course). The 38 questions (two per article) are written by hand; a test checks that the words of every right answer appear in its article. With Claude enabled, a supervisor can ask it to draft more questions for a lesson; drafted questions are marked "návrh od Claude".

## How the bot answers

- **Retrieval:** BM25 over the published articles (title counted twice). Words are lowercased, diacritics removed and cut to their first 5 letters, so "reklamácia" and "reklamáciu" match; numbers and codes like "E12" stay whole. Common words are dropped.
- **When to say "I don't know":** the best article must score at least 4.0 *and* cover at least 15 % of the question's words, weighted by how rare each word is in the articles. Without the coverage check the bot answered "what to do when a technician is injured" from the payment reminders article.
- **Rules engine** (free, the demo and the fallback): returns the article's sentence that shares the most words with the question, a second one only when it is as good, and the article as the source.
- **Claude engine** (`claude-opus-5-5`, `effort: low`, structured output) with `CRM_AI_ENABLED=1`: gets the top 4 articles and must answer only from them, name the article ids and one supporting sentence, or return `answered=false`. Any error or refusal falls back to the rules.
- Every question is logged with the answer, the engine and the article ids. An unanswered one emits the `knowledge.gap` webhook, so n8n can open a task for the knowledge base owner.

## Eval

[backend/evals/learning_cases.jsonl](../backend/evals/learning_cases.jsonl) has 36 questions written the way people ask in chat, in other words than the articles. 28 have an answer in one article, 8 do not (holiday days, the guest wifi password, the price of a Premium contract, replacing a boiler in the Barista Pro, which the error codes article only mentions).

| Rules, 2026-12-13 | |
|---|---|
| Answered from the right article | 18 of 28 |
| Said "I don't know" although the answer exists | 9 |
| Answered from the wrong article | 3 (1 in-KB, 2 out-of-KB) |
| Said "I don't know" correctly | 6 of 8 |

The thresholds come from a sweep (`--sweep`, 3 score levels × 7 coverage levels), scored as right + correct "I don't know" − 2 × wrong, because a new employee trusts what the bot says. Higher coverage removes the wrong answers but also most right ones (at 0.5: 7 of 28 right, 1 wrong). The two wrong out-of-KB answers are near misses, a question about the Barista Pro or the Premium contract that the article almost answers; the shown source and quote let the reader see that. The misses are rephrasings with no shared words ("vypadol internet" vs "offline"), the case where Claude should help. The Claude run (36 questions, estimate $0.31) has not been made: the API key is at its monthly limit until 2027-01-01.

```bash
uv run python evals/run_learning_eval.py                         # rules, free
uv run python evals/run_learning_eval.py --sweep                 # rules at several thresholds
uv run python evals/run_learning_eval.py --engine claude --yes   # paid run, needs ANTHROPIC_API_KEY
```

## What a production version would add

- Embeddings next to BM25 for rephrasings, measured with the same eval.
- Questions linked to the article version, so a changed article sends its questions back for review.
- A short practical check-off by the supervisor (for technicians, a real repair), because a quiz only shows the facts were read.
