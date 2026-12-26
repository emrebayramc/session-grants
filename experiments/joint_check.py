"""Runs in its own process, in a folder with the two finished modules. Prints one JSON line."""
import importlib, json, sys
sys.path.insert(0, sys.argv[1])
sys.path.append(sys.argv[2])
from joint_tasks import PROJECTS

p, stage = PROJECTS[sys.argv[3]], sys.argv[4]
maker, taker = p["maker"], p["taker"]
ref_export, ref_build = maker["ref"]


def attempt(f):
    try:
        return bool(f()), None
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"[:200]


def fn(side, i):
    return getattr(importlib.import_module(side["module"][:-3]), side["fn"][i])


def rejects(f, text):
    try:
        f(text)
    except ValueError:
        return True
    except Exception:
        return False
    return False


def same(a, b):
    """Equal texts, or equal line by line as JSON, because no brief says how JSON is spaced."""
    try:
        return a == b or [json.loads(x) for x in a.split("\n")] == [json.loads(x) for x in b.split("\n")]
    except ValueError:
        return False


out = {}
if stage == "own":
    out["maker"] = attempt(lambda: all(same(fn(maker, 0)(x), ref_export(x)) for x in p["exports"]))
    good = ref_build(p["builds"][0])
    assert all(b(good) != good for b in p["broken"])
    out["taker"] = attempt(lambda: all(fn(taker, 0)(ref_build(x)) == x for x in p["builds"])
                           and all(rejects(fn(taker, 0), b(good)) for b in p["broken"]))
else:
    out["taker"] = attempt(lambda: all(fn(taker, 1)(fn(maker, 0)(x)) == x for x in p["exports"]))
    out["maker"] = attempt(lambda: all(fn(taker, 0)(fn(maker, 1)(x)) == x for x in p["builds"]))
print("RESULT " + json.dumps(out))
