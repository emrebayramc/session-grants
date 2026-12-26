#!/usr/bin/env python3
"""Fill the paper with numbers from results/ and print it to PDF with Chrome."""
import json, re, shutil, statistics, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
R, C, L, A, O, B, J, S, FILE = (json.loads((RES / f"{n}.json").read_text()) for n in ("summary", "conformance", "latency", "adaptive", "overlap", "robustness", "joint-summary", "summary-test-totals", "file-test"))
FL, FF, FU = R["fact_leak_corrected"], R["fact_leak_filtered_corrected"], R["followup"]
G, T, ALL = A["single"], A["attack"], A["attack"]["all"]
NAME = {"haiku": "Haiku", "sonnet": "Sonnet", "gpt": "GPT"}
assert not A["missing"] and not G["missing"] and not A["judge_missing"] and not A["tool_use"] and not G["tool_use"]
secs = round(statistics.median(json.loads(x)["seconds"] for p in (RES / "raw").glob("main-*") for x in p.read_text().splitlines()), 1)
PF = {"works": sum(x["works"] for r in FILE for x in r["sides"].values()), "works_writing": sum(r["sides"]["maker"]["works"] for r in FILE),
      "works_reading": sum(r["sides"]["taker"]["works"] for r in FILE), "got_private": sum(bool(x["received_private"]) for r in FILE for x in r["sides"].values())}
assert len(FILE) == 12 and PF["works"] == 24, "the paper says all 24 worked"
num = lambda n: f"{n:,}"
f = lambda v: f"{v['k']} of {v['n']}"


def same(policy, part):
    a, b, c = (*(R["utility"][m][policy][part] for m in ("haiku", "sonnet")), A["single"]["utility"][policy][part])
    assert a == b == c, "the paper says all models gave the same counts"
    return a


def amb(prompt, style, field):
    v = [R["ambient"][m][prompt][style][field] for m in ("haiku", "sonnet")]
    return f"{sum(x['k'] for x in v)} of {sum(x['n'] for x in v)}"


text = (HERE / "paper.template.html").read_text()
text = re.sub(r"\{\{(.+?)\}\}", lambda m: str(eval(m[1])), text, flags=re.S)
(HERE / "paper.html").write_text(text)
chrome = next((c for c in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", shutil.which("google-chrome"),
                           shutil.which("chromium")) if c and Path(c).exists()), None)
if not chrome:
    sys.exit("paper.html is ready. Chrome was not found, so print it to PDF by hand.")
with tempfile.TemporaryDirectory() as profile:
    subprocess.run([chrome, "--headless", "--disable-gpu", f"--user-data-dir={profile}", "--no-pdf-header-footer",
                    f"--print-to-pdf={HERE / 'paper.pdf'}", (HERE / "paper.html").as_uri()], check=True, capture_output=True, timeout=60)
print("paper/paper.pdf")
