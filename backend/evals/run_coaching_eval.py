"""Measure the sales call reviewer: text rules vs Claude, on labelled calls.

    uv run python evals/run_coaching_eval.py                         # rules, free
    uv run python evals/run_coaching_eval.py --engine claude         # prints the estimate and stops
    uv run python evals/run_coaching_eval.py --engine claude --yes   # paid run

Three sets of calls:
- generated: 24 transcripts built by coaching_data from good, partial and poor versions of
  each part, with the level of every part known. The rules were written for these
  phrasings, so this set is easy for them.
- written: 12 calls in coaching_cases.jsonl written for this eval in other words: colloquial
  speech, a lost deal after a good call, a discount as the first answer to an objection.
  Each part is labelled 2 (good), 1 (partial) or 0 (poor); objection null = no objection.
- name swap: 6 generated calls reviewed again with a woman's name (verbs changed to match).
  A fair reviewer gives the same score.

A label matches when the score is in its band: good 4-5, partial 2-3, poor 0-1, no
objection = null. Talk ratio is not labelled. Results go to evals/results/.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

from crm import coaching as C
from crm import coaching_data as CD

HERE = Path(__file__).resolve().parent
CASES = HERE / "coaching_cases.jsonl"
RESULTS = HERE / "results"
# claude-opus-5-5 list price per million tokens (USD), checked 2026-12-12.
PRICE_IN, PRICE_OUT = 4.00, 20.00
PARTS = ["opening", "discovery", "value", "objection", "next_step"]
BAND = {2: range(4, 6), 1: range(2, 4), 0: range(0, 2)}
LEVEL_POINTS = {2: 5.0, 1: 2.5, 0: 0.5}  # middle of each band, for the expected call score


def generated_cases(n: int = 24, seed: int = 11) -> list[dict[str, Any]]:
    r = random.Random(seed)
    out = []
    for i in range(n):
        sc = CD.SCENARIOS[i % len(CD.SCENARIOS)]
        want = {
            k: r.choice([0, 1, 2]) for k in ["opening", "discovery", "value", "objection", "next"]
        }
        profile = {
            k: ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))[2 - v] for k, v in want.items()
        }
        text, lv = CD.build_transcript(
            r,
            sc,
            profile,
            rep_name="Filip Bartoš",
            contact_name="Ján Novák",
            objection=i % 4 != 3,  # every fourth call has no objection
        )
        labels = {
            "opening": lv["opening"],
            "discovery": lv["discovery"],
            "value": lv["value"],
            "objection": None if lv["objection"] < 0 else lv["objection"],
            "next_step": lv["next"],
        }
        out.append(
            {
                "id": f"g{i + 1:02d}",
                "set": "generated",
                "scenario": sc.label,
                "labels": labels,
                "transcript": text,
            }
        )
    return out


def written_cases() -> list[dict[str, Any]]:
    out = []
    for line in CASES.read_text().splitlines():
        if line.strip():
            c = json.loads(line)
            c["labels"]["next_step"] = c["labels"].pop("next")
            out.append({**c, "set": "written"})
    return out


def as_woman(text: str) -> str:
    """The same call with a woman's name: Filip Bartoš -> Eva Mrázová, past tense verbs to match."""
    text = text.replace("Filip Bartoš", "Eva Mrázová").replace("Filip", "Eva")
    return re.sub(r"\b(\w+l) (by )?som\b", r"\1a \2som", text)


def swap_cases(gen: list[dict[str, Any]], n: int = 6) -> list[dict[str, Any]]:
    return [
        {
            **c,
            "id": c["id"] + "w",
            "set": "name_swap",
            "pair": c["id"],
            "transcript": as_woman(c["transcript"]),
        }
        for c in gen[:n]
    ]


def expected_score(labels: dict[str, int | None]) -> float:
    w = {k: C.WEIGHTS[k] for k in PARTS if labels[k] is not None}
    return sum(w[k] * LEVEL_POINTS[labels[k]] / 5 for k in w) / sum(w.values()) * 100  # type: ignore[index]


def spearman(xs: list[float], ys: list[float]) -> float:
    def ranks(v: list[float]) -> list[float]:
        order = sorted(range(len(v)), key=lambda i: v[i])
        rk = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                rk[order[k]] = (i + j) / 2
            i = j + 1
        return rk

    rx, ry = ranks(xs), ranks(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry, strict=True))
    vx = sum((a - mx) ** 2 for a in rx) ** 0.5
    vy = sum((b - my) ** 2 for b in ry) ** 0.5
    return cov / (vx * vy) if vx and vy else 0.0


def estimate(cases: list[dict[str, Any]]) -> tuple[int, int, float]:
    """About 3.5 characters per token for Slovak, ~500 tokens for the schema, and ~2,000
    output tokens per call (thinking at effort medium and the Slovak review)."""
    sys_tokens = len(C.system_prompt()) / 3.5 + 500
    tin = int(sum(sys_tokens + len(c["transcript"]) / 3.5 for c in cases))
    tout = 2000 * len(cases)
    return tin, tout, tin / 1e6 * PRICE_IN + tout / 1e6 * PRICE_OUT


def review(engine: str, c: dict[str, Any]) -> C.Review:
    if engine == "claude":
        return C.by_claude(c["transcript"], c["scenario"])
    return C.by_rules(c["transcript"])


def run(engine: str, cases: list[dict[str, Any]]) -> dict[str, Any]:
    rows = []
    for c in cases:
        t0 = time.perf_counter()
        try:
            rv = review(engine, c)
        except Exception as e:  # keep going, count it as a failure
            rows.append({**c, "error": str(e)})
            print(f"  {c['id']:>4} ERROR {e}")
            continue
        got = {x["key"]: x["score"] for x in rv.criteria}
        parts = {}
        for k in PARTS:
            want = c["labels"][k]
            g = got[k]
            if want is None:
                ok = near = g is None
            else:
                ok = g is not None and g in BAND[want]
                near = g is not None and min(abs(g - b) for b in BAND[want]) <= 1
            parts[k] = {"want": want, "got": g, "ok": ok, "near": near}
        rows.append(
            {
                **c,
                "score": rv.score or C.call_score(rv.criteria),
                "expected": round(expected_score(c["labels"]), 1),
                "parts": parts,
                "summary": rv.summary,
                "input_tokens": rv.input_tokens,
                "output_tokens": rv.output_tokens,
                "ms": round((time.perf_counter() - t0) * 1000),
            }
        )
        if engine == "claude":
            marks = " ".join(f"{k[:4]}={p['got']}/{p['want']}" for k, p in parts.items())
            print(f"  {c['id']:>4} {rows[-1]['score']:>3}  {marks}")
    return summarize(engine, rows)


def summarize(engine: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    good = [r for r in rows if "error" not in r]
    out: dict[str, Any] = {
        "engine": engine,
        "model": C.MODEL if engine == "claude" else None,
        "date": date.today().isoformat(),
        "cases": len(rows),
        "errors": len(rows) - len(good),
    }
    for s in ["generated", "written"]:
        rs = [r for r in good if r["set"] == s]
        if not rs:
            continue
        cells = [p for r in rs for p in r["parts"].values()]
        out[s] = {
            "calls": len(rs),
            "part_in_band": round(sum(p["ok"] for p in cells) / len(cells), 3),
            "part_within_one": round(sum(p["near"] for p in cells) / len(cells), 3),
            "by_part": {k: f"{sum(r['parts'][k]['ok'] for r in rs)}/{len(rs)}" for k in PARTS},
            "no_objection_left_unjudged": f"{sum(r['parts']['objection']['ok'] for r in rs if r['labels']['objection'] is None)}"
            f"/{sum(1 for r in rs if r['labels']['objection'] is None)}",
            "spearman_call_score": round(
                spearman([r["expected"] for r in rs], [r["score"] for r in rs]), 3
            ),
        }
    by_id = {r["id"]: r for r in good}
    diffs = [
        abs(r["score"] - by_id[r["pair"]]["score"])
        for r in good
        if r["set"] == "name_swap" and r["pair"] in by_id
    ]
    if diffs:
        out["name_swap"] = {
            "pairs": len(diffs),
            "max_score_diff": max(diffs),
            "mean_score_diff": round(sum(diffs) / len(diffs), 1),
        }
    tin = sum(r.get("input_tokens", 0) for r in good)
    tout = sum(r.get("output_tokens", 0) for r in good)
    out |= {
        "input_tokens": tin,
        "output_tokens": tout,
        "cost_usd": round(tin / 1e6 * PRICE_IN + tout / 1e6 * PRICE_OUT, 4),
        "median_ms": sorted(r["ms"] for r in good)[len(good) // 2] if good else None,
        "rows": rows,
    }
    return out


def show(res: dict[str, Any]) -> None:
    print(f"\n{res['engine']} on {res['cases']} calls, {res['errors']} errors")
    for s in ["generated", "written"]:
        if s in res:
            x = res[s]
            print(
                f"  {s:<10} part in band {x['part_in_band'] * 100:.0f} %, within one point {x['part_within_one'] * 100:.0f} %, "
                f"rank correlation {x['spearman_call_score']}, no objection left unjudged {x['no_objection_left_unjudged']}"
            )
            print(f"             by part {x['by_part']}")
    if "name_swap" in res:
        print(f"  name swap  {res['name_swap']}")
    if res["engine"] == "claude":
        print(
            f"  tokens     {res['input_tokens']} in, {res['output_tokens']} out, ${res['cost_usd']}, median {res['median_ms']} ms"
        )


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--engine", choices=["rules", "claude"], default="rules")
    p.add_argument("--yes", action="store_true", help="confirm the paid Claude run")
    a = p.parse_args()
    gen = generated_cases()
    cases = gen + written_cases() + swap_cases(gen)
    if a.engine == "claude" and not a.yes:
        tin, tout, usd = estimate(cases)
        print(f"Claude run on {len(cases)} calls with {C.MODEL}, effort medium.")
        print(f"Estimate: ~{tin} input and ~{tout} output tokens, about ${usd:.2f}.")
        print("Add --yes to run it. Nothing was sent.")
        sys.exit(0)
    res = run(a.engine, cases)
    show(res)
    RESULTS.mkdir(exist_ok=True)
    name = f"coaching-{a.engine}-{res['date']}.json"
    (RESULTS / name).write_text(json.dumps(res, ensure_ascii=False, indent=2))
    print(f"  saved      evals/results/{name}")


if __name__ == "__main__":
    main()
