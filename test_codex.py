"""Tests for sharing Codex sessions, with a made up session file and no model calls."""
import json, os, tempfile, unittest
from pathlib import Path
from unittest import mock

import grants

ID = "019b0000-0000-7000-8000-000000000001"


def line(kind, **payload):
    return json.dumps({"timestamp": "t", "type": kind, "payload": payload})


class CodexTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        day = root / "codex/sessions/2026/12/26"
        day.mkdir(parents=True)
        (day / f"rollout-2026-12-26T10-00-00-{ID}.jsonl").write_text("\n".join([
            line("session_meta", id=ID, base_instructions="BASE", cwd="/work"),
            line("response_item", type="message", role="user", content=[{"type": "input_text", "text": "AGENTS RULES"}]),
            line("event_msg", type="user_message", message="PRIVATE question"),
            line("response_item", type="function_call_output", output="TOOL OUTPUT"),
            "not json",
            line("event_msg", type="agent_message", message="reply"),
            line("event_msg", type="task_complete", last_agent_message="reply")]))
        env = mock.patch.dict(os.environ, {"GRANTS_HOME": str(root / "g"), "CODEX_HOME": str(root / "codex")})
        env.start()
        self.addCleanup(env.stop)
        grants.add_session("s", "SUMMARY", f"codex:{ID}")

    def test_only_what_people_and_the_agent_said_is_shared(self):
        token = grants.create_grant("s", "bob", ["read:all"])[1]
        self.assertEqual(grants.read(token, "all")["text"], "user: PRIVATE question\n\nassistant: reply")

    def test_ask_alone_uses_the_summary(self):
        seen = []
        token = grants.create_grant("s", "bob", ["ask"], release="auto")[1]
        grants.ask(token, "q", lambda context, question: seen.append(context) or "a")
        self.assertEqual(seen, ["SUMMARY"])
        with self.assertRaises(grants.GrantError):
            grants.read(token, "all")

    def test_unknown_or_odd_ids_are_refused(self):
        for thread in ("019b0000-0000-7000-8000-000000000002", "*", "../x", ""):
            with self.assertRaises(grants.GrantError) as e:
                grants.conversation(f"codex:{thread}")
            self.assertEqual(e.exception.code, "session_unavailable")


if __name__ == "__main__":
    unittest.main()
