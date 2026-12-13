"""Measure the learning bot: does it answer from the right article, and say "I don't know"
when the knowledge base has no answer?

    uv run python evals/run_learning_eval.py                         # rules, free
    uv run python evals/run_learning_eval.py --sweep                 # rules at several thresholds
    uv run python evals/run_learning_eval.py --engine claude         # prints the estimate and stops
    uv run python evals/run_learning_eval.py --engine claude --yes   # paid run

learning_cases.jsonl has 36 questions written the way people ask in chat, in other words
than the articles: 28 have an answer in one of the 19 articles, 8 do not (holiday days,
a night setting the articles do not describe, the price of a contract). Each answer is
one of: right article, wrong article (the worst case: a confident wrong answer), or
"I don't know". A wrong answer counts twice as bad as "I don't know" in the score used to
pick the threshold, because a new employee trusts what the bot says.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import date
from pathlib import Path
from typing import Any

from crm import learning as L
from crm import seeddata as D

HERE = Path(__file__).resolve().parent
CASES = HERE / "learning_cases.jsonl"
RESULTS = HERE / "results"
# claude-opus-5-5 list price per million tokens (USD), checked 2026-12-12.
PRICE_IN, PRICE_OUT = 4.00, 20.00
EST_IN, EST_OUT = 900, 250


def index() -> tuple[L.Index, dict[int, str]]:
    docs = [L.Doc(i, t, b) for i, (_c, _cat, t, b) in enumerate(D.KB_ARTICLES, 1)]
    return L.Index(docs), {d.id: d.title for d in docs}


def cases() -> list[dict[str, Any]]:
    return [json.loads(x) for x in CASES.read_text().splitlines() if x.strip()]


def grade(case: dict[str, Any], got: str | None) -> str:
    want = case["article"]
    if got is None:
        return "abstain_ok" if want is None else "abstain_miss"
    return "right" if got == want else "wrong"


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n_in = sum(r["article"] is not None for r in rows)
    n_out = len(rows) - n_in
    c = {
        k: sum(r["grade"] == k for r in rows)
        for k in ("right", "wrong", "abstain_ok", "abstain_miss")
    }
    return {
        "answered_right": f"{c['right']}/{n_in}",
        "wrong_answers": c["wrong"],
        "said_dont_know_correctly": f"{c['abstain_ok']}/{n_out}",
        "said_dont_know_but_answer_exists": c["abstain_miss"],
        "score": c["right"] + c["abstain_ok"] - 2 * c["wrong"],
    }


def run_rules(idx: L.Index) -> list[dict[str, Any]]:
    rows = []
    for c in cases():
        a = L.by_rules(idx, c["question"])
        got = a.sources[0]["title"] if a.answered else None
        rows.append({**c, "got": got, "grade": grade(c, got), "answer": a.text})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["rules", "claude"], default="rules")
    ap.add_argument("--sweep", action="store_true", help="try several thresholds for the rules")
    ap.add_argument("--yes", action="store_true", help="really run the paid engine")
    args = ap.parse_args()
    idx, titles = index()
    if args.sweep:
        print("score cov   " + "  ".join(["right", "wrong", "dont-know ok", "score"]))
        for s_min in (2.0, 3.0, 4.0):
            for c_min in (0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.5):
                L.MIN_SCORE, L.MIN_COVERAGE = s_min, c_min
                sm = summarize(run_rules(idx))
                print(
                    f"{s_min:4} {c_min:4}  {sm['answered_right']:>5}  {sm['wrong_answers']:>5}  {sm['said_dont_know_correctly']:>12}  {sm['score']:>5}"
                )
        return
    if args.engine == "claude":
        n = len(cases())
        print(
            f"{n} questions, estimate about ${n * (EST_IN * PRICE_IN + EST_OUT * PRICE_OUT) / 1e6:.2f} on claude-opus-5-5 (effort low)."
        )
        if not args.yes:
            print("Add --yes to run it.")
            return
        rows, tok = [], [0, 0]
        for c in cases():
            t = time.time()
            a = L.by_claude(idx, c["question"])
            got = titles.get(a.sources[0]["id"]) if a.answered and a.sources else None
            rows.append(
                {
                    **c,
                    "got": got,
                    "grade": grade(c, got),
                    "answer": a.text,
                    "seconds": round(time.time() - t, 1),
                }
            )
            tok[0] += a.input_tokens
            tok[1] += a.output_tokens
        cost = round((tok[0] * PRICE_IN + tok[1] * PRICE_OUT) / 1e6, 2)
    else:
        rows, cost = run_rules(idx), 0.0
    out = {
        "engine": args.engine,
        "date": date.today().isoformat(),
        "thresholds": [L.MIN_SCORE, L.MIN_COVERAGE],
        "summary": summarize(rows),
        "cost_usd": cost,
        "rows": rows,
    }
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"learning-{args.engine}-{out['date']}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(out["summary"])
    for r in rows:
        if r["grade"] in ("wrong", "abstain_miss"):
            print(
                f"  {r['id']} {r['grade']:13} {r['question'][:55]:55} -> {(r['got'] or '-')[:35]}"
            )
    print("saved", path.relative_to(HERE.parent))


if __name__ == "__main__":
    main()
