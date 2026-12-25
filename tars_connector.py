"""Read TARS sessions and answer with TARS's own model setup. TARS itself is never changed.

A TARS session is a JSON file in the .tars_sessions folder next to a TARS checkout. Answers come from a
direct model call made with that checkout's Python and .env, so no agent harness adds context of its own.
"""
import json, os, subprocess, tempfile
from pathlib import Path

# Runs inside TARS's Python. The keys in .env stay in this process.
CHILD = """
import json, os, sys
from dotenv import load_dotenv
load_dotenv(sys.argv[1])
from tars.model_provider import responses
job = json.load(sys.stdin)
try:
    reply = responses(model=os.environ["TARS_AGENTIC_MODEL"], instructions=job["system"], input=job["prompt"],
                      store=False, force_timeout=90)
except Exception as e:  # provider messages can hold account details, so pass on only the kind
    cause = e.__cause__ or e
    sys.exit(f"{type(cause).__name__} {getattr(cause, 'status_code', '')}".strip())
json.dump({"text": reply.output_text, "model": reply.model}, sys.stdout)
"""


class TarsError(Exception):
    pass


def session_file(path):
    """Accept only a session file, and return its full path."""
    path = Path(path).expanduser().resolve()
    if path.suffix != ".json" or path.parent.name != ".tars_sessions" or not path.is_file():
        raise TarsError("not a TARS session file")
    return path


def checkout(path):
    home = Path(os.environ.get("GRANTS_TARS_HOME") or session_file(path).parent.parent).expanduser()
    if not (home / ".venv/bin/python").exists() or not (home / ".env").exists():
        raise TarsError("TARS checkout has no .venv or .env. Set GRANTS_TARS_HOME.")
    return home


def load(path):
    try:
        state = json.loads(session_file(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise TarsError("session file cannot be read") from e
    if not isinstance(state, dict) or not isinstance(state.get("history"), list):
        raise TarsError("session file has no history")
    return state


def conversation(path):
    """User and assistant text. Tool calls and action logs are left out."""
    return "\n\n".join(f"{m['role']}: {m['content'].strip()}" for m in load(path)["history"]
                       if isinstance(m, dict) and m.get("role") in ("user", "assistant")
                       and isinstance(m.get("content"), str) and m["content"].strip())


def run(path, system, prompt):
    """One model call without tools or memory, from an empty folder and a small environment."""
    home = checkout(path)
    env = {k: os.environ[k] for k in ("PATH", "HOME", "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE") if k in os.environ}
    with tempfile.TemporaryDirectory() as empty:
        done = subprocess.run([home / ".venv/bin/python", "-B", "-c", CHILD, home / ".env"],
                              input=json.dumps({"system": system, "prompt": prompt}), capture_output=True,
                              text=True, timeout=120, cwd=empty, env=env)
    try:
        out = json.loads(done.stdout)
    except ValueError:
        out = {}
    if done.returncode or not str(out.get("text") or "").strip():
        raise TarsError((done.stderr.strip().splitlines() or ["no answer"])[-1].split(":")[0])
    return out


def sessions(home):
    """List a checkout's sessions, newest first."""
    rows = []
    for f in (Path(home).expanduser() / ".tars_sessions").glob("*.json"):
        try:
            s = load(f)
        except TarsError:
            continue
        if s["history"]:
            rows.append({"updated": str(s.get("updated_at"))[:16], "project": Path(s.get("working_dir") or "").name,
                         "title": str(s.get("title") or "")[:70], "messages": len(s["history"]), "file": str(f)})
    return sorted(rows, key=lambda r: r["updated"], reverse=True)
