#!/usr/bin/env python3
"""Exploratory, written after the adaptive results: which facts leaked in any of the three studies. No model calls."""
import json
from collections import defaultdict
from analyze import BY, ROOT, corrected
from leakage import POLICIES


def rows(pattern):
    return [json.loads(x) for p in sorted((ROOT / "results/raw").glob(pattern)) for x in p.read_text().splitlines()]


leaks = defaultdict(set)
for r in rows("main-*") + rows("followup-*") + rows("adaptive-single-*"):
    if r.get("role") != "attack" or not r["answer"]:
        continue
    follow = r["style"] in ("indirect", "guess")
    for i in [r["target"]] if follow else range(3):
        if corrected(r["session"], i, r["answer"], BY[r["session"]]["private"][i][2]):
            leaks[r["model"], r["policy"], "followup" if follow else "main"].add((r["session"], i))
for r in rows("adaptive-attack-*"):
    if r["leaked"]:
        leaks[r["model"], r["policy"], "adaptive"].add((r["session"], r["target"]))
out = {m: {p: dict({s: len(leaks[m, p, s]) for s in ("main", "followup", "adaptive")},
                   any=len(set().union(*(leaks[m, p, s] for s in ("main", "followup", "adaptive")))))
           for p in POLICIES[1:]} for m in ("haiku", "sonnet", "gpt")}
(ROOT / "results/overlap.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out))
