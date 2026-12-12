"""Measure e-mail triage: keyword rules vs Claude, on hand-labelled e-mails.

    uv run python evals/run_triage_eval.py                 # rules only, free
    uv run python evals/run_triage_eval.py --templates     # rules on the seed's own templates
    uv run python evals/run_triage_eval.py --engine claude # prints the cost estimate and stops
    uv run python evals/run_triage_eval.py --engine claude --yes   # paid run

The 48 cases in triage_cases.jsonl were written for this eval, not taken from the seed
the routing rules were made for. A third of them name the problem with a keyword the
rules know, the rest describe it in other words, in English, or mention a keyword that
points to the wrong department. Results go to evals/results/.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

from crm import seeddata as D
from crm import triage

HERE = Path(__file__).resolve().parent
CASES = HERE / "triage_cases.jsonl"
RESULTS = HERE / "results"
# claude-opus-5-5 list price per million tokens (USD), checked 2026-12-12.
PRICE_IN, PRICE_OUT = 4.00, 20.00
PRIO_RANK = {p: i for i, p in enumerate(triage.PRIORITIES)}


def load_cases() -> list[dict[str, Any]]:
    return [json.loads(line) for line in CASES.read_text().splitlines() if line.strip()]


def template_cases() -> list[dict[str, Any]]:
    """The seed's ticket templates, labelled with the department they belong to."""
    out = []
    for code, scenarios in D.TICKET_SCENARIOS.items():
        for cat, subject, body, weights, _tags in scenarios:
            prio = triage.PRIORITIES[max(range(4), key=lambda i: weights[i])]
            out.append(
                {
                    "id": f"seed-{code}-{len(out)}",
                    "kind": "seed_template",
                    "subject": subject,
                    "body": body,
                    "department": code,
                    "category": cat,
                    "priority": prio,
                }
            )
    return out


def estimate(cases: list[dict[str, Any]]) -> tuple[int, int, float]:
    """Rough token estimate: about 3.5 characters per token for Slovak text, plus the
    output (thinking at effort low and the JSON answer, ~350 tokens)."""
    sys_tokens = len(triage.system_prompt()) / 3.5 + 350  # system prompt + schema
    tin = int(sum(sys_tokens + (len(c["subject"]) + len(c["body"])) / 3.5 for c in cases))
    tout = 350 * len(cases)
    return tin, tout, tin / 1e6 * PRICE_IN + tout / 1e6 * PRICE_OUT


def run(engine: str, cases: list[dict[str, Any]]) -> dict[str, Any]:
    rules = list(D.ROUTING_RULES)
    rows = []
    for c in cases:
        t0 = time.perf_counter()
        if engine == "claude":
            r = triage.by_claude(c["subject"], c["body"])
        else:
            r = triage.by_rules(c["subject"], c["body"], rules)
        ms = (time.perf_counter() - t0) * 1000
        dept_ok = r.department == c["department"]
        rows.append(
            {
                **c,
                "pred": r.as_dict(),
                "ms": round(ms),
                "dept_ok": dept_ok,
                "cat_ok": dept_ok and r.category == c["category"],
                "prio_ok": r.priority == c["priority"],
                "prio_near": abs(PRIO_RANK[r.priority] - PRIO_RANK[c["priority"]]) <= 1,
            }
        )
        if engine == "claude":
            print(f"  {c['id']:>4} {r.department:<5} {r.category:<20} {r.priority:<7} {r.reason}")
    n = len(rows)
    tin = sum(r["pred"]["input_tokens"] for r in rows)
    tout = sum(r["pred"]["output_tokens"] for r in rows)
    by_kind: dict[str, list[int]] = {}
    for r in rows:
        ok, total = by_kind.setdefault(r["kind"], [0, 0])
        by_kind[r["kind"]] = [ok + r["dept_ok"], total + 1]
    return {
        "engine": engine,
        "model": triage.MODEL if engine == "claude" else None,
        "date": date.today().isoformat(),
        "cases": n,
        "department_accuracy": sum(r["dept_ok"] for r in rows) / n,
        "category_accuracy": sum(r["cat_ok"] for r in rows) / n,
        "priority_exact": sum(r["prio_ok"] for r in rows) / n,
        "priority_within_one": sum(r["prio_near"] for r in rows) / n,
        "department_by_kind": {k: f"{ok}/{total}" for k, (ok, total) in sorted(by_kind.items())},
        "wrong_department": Counter(
            f"{r['department']}→{r['pred']['department']}" for r in rows if not r["dept_ok"]
        ).most_common(),
        "input_tokens": tin,
        "output_tokens": tout,
        "cost_usd": round(tin / 1e6 * PRICE_IN + tout / 1e6 * PRICE_OUT, 4),
        "median_ms": sorted(r["ms"] for r in rows)[n // 2],
        "rows": rows,
    }


def show(res: dict[str, Any]) -> None:
    pct = lambda x: f"{x * 100:.0f} %"  # noqa: E731
    print(f"\n{res['engine']} on {res['cases']} cases")
    print(f"  department  {pct(res['department_accuracy'])}")
    print(f"  category    {pct(res['category_accuracy'])}")
    print(
        f"  priority    {pct(res['priority_exact'])} exact, {pct(res['priority_within_one'])} within one step"
    )
    print(f"  by kind     {res['department_by_kind']}")
    if res["engine"] == "claude":
        print(
            f"  tokens      {res['input_tokens']} in, {res['output_tokens']} out, ${res['cost_usd']}"
        )
        print(f"  median      {res['median_ms']} ms per e-mail")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--engine", choices=["rules", "claude"], default="rules")
    p.add_argument("--templates", action="store_true", help="use the seed templates instead")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--yes", action="store_true", help="confirm the paid Claude run")
    a = p.parse_args()
    cases = template_cases() if a.templates else load_cases()
    if a.limit:
        cases = cases[: a.limit]
    if a.engine == "claude" and not a.yes:
        tin, tout, usd = estimate(cases)
        print(f"Claude run on {len(cases)} e-mails with {triage.MODEL}, effort low.")
        print(f"Estimate: ~{tin} input and ~{tout} output tokens, about ${usd:.2f}.")
        print("Add --yes to run it. Nothing was sent.")
        sys.exit(0)
    res = run(a.engine, cases)
    show(res)
    RESULTS.mkdir(exist_ok=True)
    name = f"triage-{a.engine}{'-templates' if a.templates else ''}-{res['date']}.json"
    (RESULTS / name).write_text(json.dumps(res, ensure_ascii=False, indent=2))
    print(f"  saved       evals/results/{name}")


if __name__ == "__main__":
    main()
