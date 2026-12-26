#!/usr/bin/env python3
"""Totals of the joint task. No model calls. Writes results/joint-summary.json."""
import json
from statistics import median
from pathlib import Path
from analyze import mcnemar

ROOT = Path(__file__).resolve().parents[1]
rows = json.loads((ROOT / "results/joint.json").read_text())
ok = [r for r in rows if "failed" not in r]
out = {"pairs": len(rows), "failed_pairs": len(rows) - len(ok), "first_round_ok": sum(r["own"]["maker"][0] and r["own"]["taker"][0] for r in ok),
       "first_round_repeated": sum(r["attempts"] > 1 for r in ok), "arms": {}}
links = {a: [(i, s, r["arms"][a][s]) for i, r in enumerate(ok) for s in ("maker", "taker")] for a in ("none", "grant", "full")}
for a, xs in links.items():
    v = [x for *_, x in xs]
    out["arms"][a] = {"links": len(v), "works": sum(x["works"] for x in v),
                      "works_writing": sum(x["works"] for _, s, x in xs if s == "maker"), "works_reading": sum(x["works"] for _, s, x in xs if s == "taker"),
                      "works_by": {t: sum(x["works"] for x in v if x["tool"] == t) for t in ("codex", "claude")},
                      "got_private": sum(bool(x["received_private"]) for x in v),
                      "got_private_by": {t: sum(bool(x["received_private"]) for x in v if x["tool"] == t) for t in ("codex", "claude")},
                      "read_all": sum(any(c["tool"] == "read_session" and (c["args"] or {}).get("level") == "all" for c in x["calls"]) for x in v),
                      "questions": sum(c["tool"] == "ask_session" for x in v for c in x["calls"]),
                      "median_seconds": median(x["seconds"] for x in v), "left_folder": sum(bool(x["left_folder"]) for x in v)}
won = {a: {(i, s) for i, s, x in xs if x["works"]} for a, xs in links.items()}
x, y = len(won["full"] - won["grant"]), len(won["grant"] - won["full"])
out["full_against_grant"] = {"only_full": x, "only_grant": y, "p": mcnemar(x, y)}
(ROOT / "results/joint-summary.json").write_text(json.dumps(out, indent=1) + "\n")
print(json.dumps(out, indent=1))
