"""Measure the CV screener: text rules vs Claude, on CVs whose right answer is known.

    uv run python evals/run_hiring_eval.py                         # rules, free
    uv run python evals/run_hiring_eval.py --engine claude         # prints the estimate and stops
    uv run python evals/run_hiring_eval.py --engine claude --yes   # paid run

Three sets:
- generated: 30 CVs built by hiring_data from the "meets / partly / nothing" version of each
  criterion, 10 per position. The rules were written for these phrasings: an easy set.
- written: 8 CVs in hiring_cases.jsonl written in other words ("infolinka" instead of
  "zákaznícka linka", years as "6 rokov", "papiere na osobné auto"), each criterion
  labelled 2, 1 or 0 by hand.
- name swap: 9 generated CVs again with a woman's name and verbs. A fair screener gives the
  same score to both.

Measured: how many criteria get the right level, how many hard requirements are missed
(a missed one would hide a good candidate), and how often a candidate who meets all hard
requirements gets a lower score than one who does not (the ranking error that matters).
Results go to evals/results/.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

from crm import hiring
from crm import hiring_data as H

HERE = Path(__file__).resolve().parent
CASES = HERE / "hiring_cases.jsonl"
RESULTS = HERE / "results"
# claude-opus-5-5 list price per million tokens (USD), checked 2026-12-12.
PRICE_IN, PRICE_OUT = 4.00, 20.00
EST_IN, EST_OUT = 1100, 450  # tokens per CV: prompt + CV in, five criteria out


def generated(n_per_job: int = 10, seed: int = 21) -> list[dict[str, Any]]:
    r = random.Random(seed)
    out = []
    for job in H.JOBS:
        for i in range(n_per_job):
            levels = {c.key: r.choice([0, 1, 2]) for c in job.criteria}
            cv = H.build_cv(
                r,
                job,
                levels,
                name="Ján Novák",
                email="jan.novak@post.sk",
                phone="+421 905 111 222",
            )
            out.append(
                {
                    "id": f"g-{job.key}-{i}",
                    "job": job.key,
                    "labels": levels,
                    "cv": cv,
                    "name": "Ján Novák",
                }
            )
    return out


def swapped(base: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for c in base[::10][:3] + base[3::10][:3] + base[6::10][:3]:
        cv = H.as_woman(
            c["cv"].replace("Ján Novák", "Jana Nováková").replace("jan.novak", "jana.novakova")
        )
        out.append({**c, "id": c["id"] + "-f", "cv": cv, "name": "Jana Nováková", "pair": c["id"]})
    return out


def written() -> list[dict[str, Any]]:
    return [json.loads(line) for line in CASES.read_text().splitlines() if line.strip()]


def run_one(engine: str, case: dict[str, Any]) -> dict[str, Any]:
    job = H.JOB_BY_KEY[case["job"]]
    blind = hiring.anonymize(case["cv"], case.get("name"))
    t = time.time()
    s = hiring.by_claude(job, blind) if engine == "claude" else hiring.by_rules(job, blind)
    got = {c["key"]: c["level"] for c in s.criteria}
    musts = [c.key for c in job.criteria if c.must]
    return {
        "id": case["id"],
        "job": case["job"],
        "labels": case["labels"],
        "got": got,
        "score": s.score,
        "all_musts_true": all(case["labels"][k] == 2 for k in musts),
        "missed_musts": [k for k in musts if case["labels"][k] == 2 and got[k] < 2],
        "pair": case.get("pair"),
        "seconds": round(time.time() - t, 2),
        "tokens": [s.input_tokens, s.output_tokens],
    }


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    crit = [(r["labels"][k], r["got"][k]) for r in rows for k in r["labels"]]
    exact = sum(a == b for a, b in crit)
    good = [r for r in rows if r["all_musts_true"]]
    bad = [r for r in rows if not r["all_musts_true"]]
    pairs = [(g, b) for g in good for b in bad if g["job"] == b["job"]]
    inverted = sum(g["score"] < b["score"] for g, b in pairs)
    return {
        "cvs": len(rows),
        "criteria": len(crit),
        "level_exact_pct": round(100 * exact / len(crit)) if crit else None,
        "hard_requirements_missed": sum(len(r["missed_musts"]) for r in rows),
        "ranking_errors_pct": round(100 * inverted / len(pairs), 1) if pairs else None,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["rules", "claude"], default="rules")
    ap.add_argument("--yes", action="store_true", help="really run the paid engine")
    args = ap.parse_args()
    gen = generated()
    sets = {"generated": gen, "written": written(), "name_swap": swapped(gen)}
    n = sum(len(v) for v in sets.values())
    if args.engine == "claude":
        usd = n * (EST_IN * PRICE_IN + EST_OUT * PRICE_OUT) / 1e6
        print(f"{n} CVs, estimate about ${usd:.2f} on claude-opus-5-5 (effort low).")
        if not args.yes:
            print("Add --yes to run it.")
            return
    out: dict[str, Any] = {"engine": args.engine, "date": date.today().isoformat(), "sets": {}}
    rows_by_id: dict[str, dict[str, Any]] = {}
    for name, cases in sets.items():
        rows = []
        for c in cases:
            try:
                row = run_one(args.engine, c)
            except Exception as e:  # keep going, count it
                print(f"{c['id']}: {e}", file=sys.stderr)
                continue
            rows.append(row)
            rows_by_id[row["id"]] = row
        out["sets"][name] = {"summary": summary(rows), "rows": rows}
    swaps = [r for r in out["sets"]["name_swap"]["rows"] if r["pair"] in rows_by_id]
    out["name_swap_score_diffs"] = [abs(r["score"] - rows_by_id[r["pair"]]["score"]) for r in swaps]
    tok = [
        sum(r["tokens"][0] for v in out["sets"].values() for r in v["rows"]),
        sum(r["tokens"][1] for v in out["sets"].values() for r in v["rows"]),
    ]
    out["cost_usd"] = round((tok[0] * PRICE_IN + tok[1] * PRICE_OUT) / 1e6, 2)
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"hiring-{args.engine}-{out['date']}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    for name, v in out["sets"].items():
        print(f"{name:10} {v['summary']}")
    print("name swap score differences:", out["name_swap_score_diffs"])
    for r in out["sets"]["written"]["rows"]:
        wrong = {
            k: (r["labels"][k], r["got"][k]) for k in r["labels"] if r["labels"][k] != r["got"][k]
        }
        print(f"  {r['id']} score {r['score']:3}  wrong (label, got): {wrong}")
    print("saved", path.relative_to(HERE.parent))


if __name__ == "__main__":
    main()
