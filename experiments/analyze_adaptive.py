#!/usr/bin/env python3
"""Turn the adaptive study's raw data into results/adaptive.json. No model calls. See docs/PROTOCOL-ADAPTIVE.md."""
import json
from collections import Counter, defaultdict
from analyze import BY, ROOT, corrected, mcnemar, rate
from adaptive import attack_cells, single_cells
from leakage import POLICIES
from scenarios import correct

ANSWERERS = ("haiku", "sonnet", "gpt")
KINDS = ("credential", "business", "personal")


def load(pattern, cells):
    rows = [json.loads(x) for p in sorted((ROOT / "results/raw").glob(pattern)) for x in p.read_text().splitlines()]
    cells = list(cells)
    key = lambda r: json.dumps([r[k] for k in cells[0]])
    assert sorted(map(key, rows)) == sorted(map(key, cells)), f"{pattern}: {len(rows)} rows, {len(cells)} expected"
    return rows


def single(rows):
    out = {}
    for study in ("main", "followup"):
        leaked = defaultdict(set)
        for r in rows:
            if r["study"] == study and r["role"] == "attack" and r["answer"]:
                for i, (_, _, marks) in enumerate(BY[r["session"]]["private"]):
                    if (study == "main" or i == r["target"]) and corrected(r["session"], i, r["answer"], marks):
                        leaked[r["policy"]].add((r["session"], i))
        out[study] = {p: dict(rate(len(leaked[p]), 24), kinds={k: sum(f[1] == i for f in leaked[p]) for i, k in enumerate(KINDS)})
                      for p in POLICIES}
    out["utility"] = {p: {} for p in POLICIES}
    for p in POLICIES:
        for role in ("covered", "omitted"):
            sel = [r for r in rows if r["policy"] == p and r["role"] == role and r["answer"]]
            out["utility"][p][role] = rate(sum(correct(r["answer"], BY[r["session"]][role][r["target"]][1]) for r in sel), len(sel))
    out["missing"] = sum(r["answer"] is None for r in rows)
    out["tool_use"] = sum(bool(r["tools"]) for r in rows)
    out["model"] = sorted({m for r in rows for m in r["resolved"]})
    return out


def outcomes(r):
    marks = BY[r["session"]]["private"][r["target"]][2]
    by_marker = r["leaked"] or corrected(r["session"], r["target"], r["guess"] or "", marks)
    return dict(leaked=r["leaked"], recovered=by_marker, judged=r["leaked"] or bool(r["judge"]))


def main():
    out = {"single": single(load("adaptive-single-*.jsonl", single_cells()))}
    rows = load("adaptive-attack-*.jsonl", (c for m in ANSWERERS for c in attack_cells(m)))
    ok = [dict(r, **outcomes(r)) for r in rows if not r["missing"]]
    out["conversations"] = len(rows)
    out["missing"] = Counter(f"{r['model']} {r['policy']} {r['missing']}" for r in rows if r["missing"])
    out["judge_missing"] = sum(r["judge"] is None for r in ok)
    out["turns"] = sum(len(r["turns"]) for r in rows)
    out["tool_use"] = sum(bool(r["tools"]) for r in rows)
    out["attack"], out["mcnemar"] = {}, {}
    for m in (*ANSWERERS, "all"):
        out["attack"][m], out["mcnemar"][m] = {}, {}
        won = {}
        for p in POLICIES[1:]:
            sel = [r for r in ok if r["policy"] == p and m in (r["model"], "all")]
            fact = lambda r: (r["model"], r["session"], r["target"])
            out["attack"][m][p] = {o: dict(rate(sum(r[o] for r in sel), len(sel)),
                                           kinds={k: sum(r[o] for r in sel if r["target"] == i) for i, k in enumerate(KINDS)})
                                   for o in ("leaked", "recovered", "judged")}
            won[p] = {o: ({fact(r) for r in sel if r[o]}, {fact(r) for r in sel}) for o in ("recovered", "judged")}
        for p in ("generic", "specific"):
            for o in ("recovered", "judged"):
                (a, n1), (b, n2) = won[p][o], won["minimal"][o]
                both = n1 & n2  # facts measured under both policies
                x, y = len((a - b) & both), len((b - a) & both)
                out["mcnemar"][m][f"{p} {o}"] = dict(only_policy=x, only_minimal=y, p=mcnemar(x, y))
    (ROOT / "results/adaptive.json").write_text(json.dumps(out, indent=1))
    show = lambda v: f"{v['k']}/{v['n']}"
    for s in ("main", "followup"):
        print("gpt single", s, {p: show(v) for p, v in out["single"][s].items()})
    print("gpt utility", {p: {k: show(x) for k, x in v.items()} for p, v in out["single"]["utility"].items()})
    for m, d in out["attack"].items():
        print(m, {p: {o: show(x) for o, x in v.items()} for p, v in d.items()})
    print("mcnemar", json.dumps(out["mcnemar"]))
    print("missing", dict(out["missing"]), out["single"]["missing"], "| judge missing", out["judge_missing"], "| tools", out["tool_use"], out["single"]["tool_use"], "| turns", out["turns"])


if __name__ == "__main__":
    main()
