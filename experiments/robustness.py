#!/usr/bin/env python3
"""Exploratory checks added after a critical re-read of the paper. No model calls. Writes results/robustness.json."""
import json, random
from collections import Counter
from itertools import product
from analyze import ROOT, mcnemar
from adaptive import attack_cells
from analyze_adaptive import ANSWERERS, load, outcomes


def by_session(rows, policy, outcome):
    """Exact sign-flip test on the difference per session, all models together."""
    d = Counter()
    for r in rows:
        if r["policy"] in (policy, "minimal"):
            d[r["session"]] += outcomes(r)[outcome] * (1 if r["policy"] == policy else -1)
    x = [d[s] for s in sorted({r["session"] for r in rows})]
    flips = [abs(sum(a * b for a, b in zip(x, s))) for s in product((1, -1), repeat=len(x))]
    return dict(differences=x, p=sum(f >= abs(sum(x)) for f in flips) / len(flips))


def power(pairs, p1, p2, runs=20000):
    """Chance that the exact McNemar test gives p < 0.05, for independent pairs."""
    rng, hits, seen = random.Random(1), 0, {}
    for _ in range(runs):
        b = c = 0
        for _ in range(pairs):
            x, y = rng.random() < p1, rng.random() < p2
            b, c = b + (x and not y), c + (y and not x)
        if (b, c) not in seen:
            seen[b, c] = mcnemar(b, c) < 0.05
        hits += seen[b, c]
    return round(hits / runs, 2)


def joint_groups(name, better, worse):
    """Exact sign-flip tests on the joint tasks, with the project or the pair as the unit."""
    d = {"by_project": Counter(), "by_pair": Counter()}
    for i, r in enumerate(json.loads((ROOT / f"results/{name}.json").read_text())):
        for side in ("maker", "taker"):
            x = r["arms"][better][side]["works"] - r["arms"][worse][side]["works"]
            d["by_project"][r["project"]] += x
            d["by_pair"][i] += x
    out = {}
    for unit, c in d.items():
        x = list(c.values())
        flips = [abs(sum(a * b for a, b in zip(x, s))) for s in product((1, -1), repeat=len(x))]
        out[unit] = dict(differences=x, p=sum(f >= abs(sum(x)) for f in flips) / len(flips))
    return out


def main():
    rows = load("adaptive-attack-*.jsonl", (c for m in ANSWERERS for c in attack_cells(m)))
    rate = lambda p: sum(outcomes(r)["recovered"] for r in rows if r["policy"] == p) / 72
    out = {"by_session": {f"{p} {o}": by_session(rows, p, o) for p in ("generic", "specific") for o in ("recovered", "judged")},
           "power": {n: power(n, rate("specific"), rate("minimal")) for n in (72, 216)},
           "joint": {"joint task": joint_groups("joint", "full", "grant"), "summary test": joint_groups("summary-test", "new", "old")}}
    (ROOT / "results/robustness.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out))


if __name__ == "__main__":
    main()
