#!/usr/bin/env python3
"""RQ1. Random operations on the broker, checked against a separate model of SPEC.md.

Also breaks the broker on purpose, one fault at a time, to show that this test can detect faults.
"""
import argparse, importlib.util, json, os, random, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # grants.py imports tars_connector
SCOPES = ("ask", "read:summary", "read:all", "act")
SUMMARY, FULL = "SUMMARY-TEXT", "FULL-TEXT"

# (name, exact source text, replacement). Each must occur once in grants.py.
FAULTS = [
    ("ignore revocation", 'elif row["revoked_at"] is not None:', "elif False:"),
    ("ignore expiry", 'elif row["expires_at"] <= time.time():', "elif False:"),
    ("expiry off by one", 'row["expires_at"] <= time.time()', 'row["expires_at"] < time.time()'),
    ("ignore scope", 'elif scope and scope not in json.loads(row["scopes"]):', "elif False:"),
    ("ignore use limit", 'row["uses"] >= row["max_uses"]', "False"),
    ("use limit off by one", 'row["uses"] >= row["max_uses"]', 'row["uses"] > row["max_uses"]'),
    ("accept any secret", 'not hmac.compare_digest(row["secret_hash"] if row else "0" * 64, digest) or not row', "not row"),
    ("no late check on answers", "    authorize(token, scope)  # the grant may have ended while the answer was being written\n", ""),
    ("no late check on reads", "    authorize(token, scope)\n    note(", "    note("),
    ("answer from full text", '"all" if "read:all" in json.loads(grant["scopes"]) else "summary"', '"all"'),
    ("never hold answers", '"answered" if grant["release"] == "auto" else "pending"', '"answered"'),
    ("read other grants' requests", 'WHERE id=? AND grant_id=?", (rid, grant["id"])', 'WHERE id=? AND ?!=\'\'", (rid, grant["id"])'),
    ("run actions without approval", 'save_request(token, grant, "act", request, None, "pending")', 'save_request(token, grant, "act", request, "ok", "answered")'),
    ("refusals use up the limit", "            if error:\n                log(", '            if error:\n                con.execute("UPDATE grants SET uses=uses+1 WHERE id=?", (gid,))\n                log('),
    ("deliveries are not logged", '"delivered" if row["status"] == "answered" else "checked")', '"x") if row["status"] != "answered" else None'),
    ("denial does not stick", """if approve else ("denied", None)""", """if approve else ("answered", row["result"])"""),
    ("refusals are not logged", "            if error:\n                log(con, gid, scope, error.code)", "            if error:\n                pass"),
]


def load(fault=None):
    """Import grants.py as a fresh module, with one fault if given."""
    source = (ROOT / "grants.py").read_text()
    if fault:
        assert source.count(fault[1]) == 1, f"{fault[0]}: pattern found {source.count(fault[1])} times"
        source = source.replace(fault[1], fault[2])
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("broker", loader=None))
    exec(compile(source, "grants.py", "exec"), module.__dict__)
    return module


class Model:
    """What SPEC.md says should happen. Shares no code with the broker."""

    def __init__(self):
        self.now, self.grants, self.requests, self.log_size = 1_000_000.0, {}, {}, 0

    def gate(self, gid, good_secret, scope, spend):
        g = self.grants.get(gid)
        if not g or not good_secret:
            return "invalid_grant"
        if g["revoked"]:
            return "grant_revoked"
        if self.now >= g["expires"]:
            return "grant_expired"
        if scope and scope not in g["scopes"]:
            return "scope_denied"
        if spend and g["max"] is not None and g["used"] >= g["max"]:
            return "uses_exhausted"
        return None


def episode(seed, steps, fault=None):
    """Return (operations, races, mismatches). Stops at the first mismatch."""
    rng, m, b = random.Random(seed), Model(), load(fault)
    races = 0
    with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"GRANTS_HOME": home}), \
            mock.patch.object(b.time, "time", lambda: m.now):
        during = [None]

        def conversation(_):
            if during[0]:
                during[0]()
            return FULL
        b.conversation = conversation
        b.add_session("s", SUMMARY, "x")

        def attempt(func, *args):
            try:
                return func(*args)
            except b.GrantError as e:
                return e.code

        for step in range(steps):
            op = rng.choices(["create", "revoke", "time", "ask", "read", "act", "check", "decide"],
                             [2, 1, 2, 5, 4, 3, 4, 3])[0]
            if op == "create" or not m.grants:
                scopes = rng.sample(SCOPES, rng.randint(1, 4))
                hours, limit = rng.choice([1, 2, 5]), rng.choice([None, 1, 2, 4])
                release = rng.choice(["auto", "review"])
                gid, token = b.create_grant("s", "bob", scopes, hours, limit, release)
                m.grants[gid] = dict(token=token, scopes=set(scopes), expires=m.now + hours * 3600, max=limit,
                                     used=0, release=release, revoked=False)
                m.log_size += 1
                op = "create"
            gid = rng.choice(list(m.grants))
            g = m.grants[gid]
            good = rng.random() > 0.08
            token = g["token"] if good else gid + ".wrong"
            got = want = None
            if op == "time":
                m.now += rng.choice([600, 3600, 1800])
            elif op == "create" or (op in ("check", "decide") and not m.requests):
                pass  # nothing is returned, but the stored state is still compared below
            elif op == "revoke":
                got, want = b.revoke(gid), not g["revoked"]
                m.log_size += want
                g["revoked"] = True
            elif op in ("ask", "read", "act"):
                level = rng.choice(["summary", "all"])
                scope = {"ask": "ask", "read": f"read:{level}", "act": "act"}[op]
                want = m.gate(gid, good, scope, True)
                m.log_size += 1  # the first decision, allowed or refused
                race = rng.random() < 0.3 and (op == "ask" or (op == "read" and level == "all"))
                if want is None:
                    g["used"] += 1

                def end_grant(kind=rng.choice(["revoke", "expire"])):
                    if kind == "revoke":
                        b.revoke(gid)
                        g["revoked"] = True
                        m.log_size += 1
                    else:
                        m.now = max(m.now, g["expires"])
                full = "read:all" in g["scopes"]
                if op == "ask":
                    during[0] = None

                    def answerer(context, question):
                        if race:
                            end_grant()
                        return "A:" + context
                    got = attempt(b.ask, token, "q", answerer)
                elif op == "read":
                    during[0] = end_grant if race else None
                    got = attempt(b.read, token, level)
                    during[0] = None
                else:
                    got = attempt(b.act, token, "x")
                if want is None and race:
                    races += 1
                    want = m.gate(gid, good, scope, False)
                    m.log_size += 1
                elif want is None:
                    m.log_size += 1  # held, answered or delivered
                if want is None and op == "read":
                    want = {"status": "answered", "text": FULL if level == "all" else SUMMARY}
                elif want is None:
                    held = op == "act" or g["release"] == "review"
                    answer = None if op == "act" else "A:" + (FULL if full else SUMMARY)
                    rid = got.get("request_id") if isinstance(got, dict) else None
                    want = {"status": "pending" if held else "answered", "request_id": rid}
                    if not held:
                        want["answer"] = answer
                    m.requests[rid] = dict(gid=gid, scope=scope, state=want["status"], answer=answer)
            else:
                rid = rng.choice(list(m.requests))
                r = m.requests[rid]
                if op == "check":
                    if rng.random() < 0.7:
                        gid, g = r["gid"], m.grants[r["gid"]]
                        token = g["token"] if good else gid + ".wrong"
                    got, want = attempt(b.check, token, rid), m.gate(gid, good, None, False)
                    m.log_size += 1  # every check is logged, whatever its outcome
                    if want is None and r["gid"] != gid:
                        want = "not_found"
                    elif want is None:
                        want = {"status": r["state"], "request_id": rid}
                        if r["state"] == "answered":
                            want["answer"] = r["answer"]
                else:
                    approve = rng.random() < 0.6
                    got, want = b.decide(rid, approve), r["state"] == "pending"
                    if want:
                        m.log_size += 1
                        r["state"] = "answered" if approve else "denied"
                        if approve and r["scope"] == "act":
                            r["answer"] = "The owner approved this request and will carry it out."
            with b.db() as con:
                logged = con.execute("SELECT count(*) FROM log").fetchone()[0]
                uses = {row["id"]: row["uses"] for row in con.execute("SELECT id, uses FROM grants")}
            if got != want or logged != m.log_size or any(uses[k] != v["used"] for k, v in m.grants.items()):
                return step + 1, races, [dict(seed=seed, step=step, op=op, got=got, want=want, logged=logged,
                                              expected_log=m.log_size)]
    return steps, races, []


def job(args):
    seeds, steps, fault = args
    total = raced = 0
    for k, seed in enumerate(seeds):
        n, r, bad = episode(seed, steps, fault)
        total, raced = total + n, raced + r
        if bad:
            return fault and fault[0], total, raced, bad, k + 1
    return fault and fault[0], total, raced, [], len(seeds)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--episodes", type=int, default=400)
    p.add_argument("--steps", type=int, default=60)
    p.add_argument("--workers", type=int, default=6)
    a = p.parse_args()
    start = time.time()
    chunks = [(list(range(i, a.episodes, 8)), a.steps, None) for i in range(8)]
    faults = [(list(range(100_000, 100_050)), a.steps, f) for f in FAULTS]
    with ProcessPoolExecutor(a.workers) as pool:
        out = list(pool.map(job, chunks + faults))
    clean, broken = out[:8], out[8:]
    result = dict(episodes=a.episodes, operations=sum(o[1] for o in clean), races=sum(o[2] for o in clean),
                  mismatches=[b for o in clean for b in o[3]],
                  faults=[dict(name=o[0], detected=bool(o[3]), episodes_needed=o[4]) for o in broken],
                  seconds=round(time.time() - start, 1))
    (ROOT / "results" / "conformance.json").write_text(json.dumps(result, indent=1))
    print(json.dumps({k: v for k, v in result.items() if k != "faults"}, default=str)[:1500])
    for f in result["faults"]:
        print("caught" if f["detected"] else "MISSED", f["episodes_needed"], f["name"])
    sys.exit(bool(result["mismatches"]) or not all(f["detected"] for f in result["faults"]))


if __name__ == "__main__":
    main()
