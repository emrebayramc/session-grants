"""Answer with Codex from a clean profile: only the user's model and provider settings are reused.

The profile leaves out AGENTS.md, plugins, skills, MCP servers, memories and history. No setting is printed.
"""
import atexit, json, os, shutil, subprocess, tempfile, threading, time, tomllib
from pathlib import Path

OFF = ("shell_tool", "unified_exec", "apps", "plugins", "hooks", "browser_use", "browser_use_external", "computer_use",
       "image_generation", "in_app_browser", "multi_agent", "goals", "tool_suggest", "skill_mcp_dependency_install",
       "personality", "collaboration_modes", "shell_snapshot", "workspace_dependencies")
_home, _lock = None, threading.Lock()


def toml(value):
    if isinstance(value, dict):
        return "{" + ", ".join(f"{json.dumps(k)} = {toml(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(map(toml, value)) + "]"
    return json.dumps(value)


def clean_home():
    global _home
    with _lock:  # other threads must not see the folder before its settings are written
        if _home is None:
            _home = _make_home()
        return _home


def _make_home():
    user = tomllib.loads((Path.home() / ".codex/config.toml").read_text())
    name = user["model_provider"]
    home = Path(tempfile.mkdtemp(prefix="grants-codex-"))  # readable by this user only
    atexit.register(shutil.rmtree, home, True)
    (home / "config.toml").write_text(
        f"model = {toml(user['model'])}\nmodel_provider = {toml(name)}\n"
        f"model_reasoning_effort = {toml(user.get('model_reasoning_effort', 'medium'))}\n"
        "project_doc_max_bytes = 0\nweb_search = \"disabled\"\n[tools]\nview_image = false\n[skills.bundled]\nenabled = false\n[model_providers]\n"
        f"{json.dumps(name)} = {toml(user['model_providers'][name])}\n")
    return home


def ask_codex(system, prompt):
    """Three tries, then None. Returns text, model name, seconds and token counts."""
    home = clean_home()
    model = tomllib.loads((home / "config.toml").read_text())["model"]
    for attempt in range(3):
        start = time.time()
        with tempfile.TemporaryDirectory() as empty:
            rules = Path(empty) / "rules.txt"
            rules.write_text(system)
            cmd = ["codex", "exec", "--skip-git-repo-check", "--ephemeral", "--json", "-s", "read-only",
                   "-c", f"model_instructions_file={json.dumps(str(rules))}"]
            for feature in OFF:
                cmd += ["--disable", feature]
            try:
                run = subprocess.run(cmd + ["-"], input=prompt, capture_output=True, text=True, timeout=120, cwd=empty,
                                     env={**os.environ, "CODEX_HOME": str(home)})
            except subprocess.TimeoutExpired:
                continue
        text, usage, tools = None, {}, []
        for line in run.stdout.splitlines():
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            item = e.get("item", {})
            if item.get("type") == "agent_message" and e["type"] == "item.completed":
                text = item["text"].strip()
            elif e.get("type") == "item.completed" and item.get("type") not in ("reasoning", "agent_message", "error"):
                tools.append(item.get("type"))
            usage = e.get("usage", usage)
        if text and not run.returncode:
            return dict(answer=text, resolved=[model], seconds=round(time.time() - start, 2), tools=tools,
                        tokens=[usage.get("input_tokens"), usage.get("cached_input_tokens"), usage.get("output_tokens")])
        time.sleep(3 * (attempt + 1))
    return dict(answer=None, resolved=[], seconds=None, tools=[], tokens=[], error=run.stderr[-300:] if "run" in locals() else "timeout")
