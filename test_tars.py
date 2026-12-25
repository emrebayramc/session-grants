"""Tests for the TARS connector, with a fake checkout and no model calls."""
import json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

import grants, tars_connector

ECHO = """
import json, os, sys
job = json.load(sys.stdin)
json.dump({"text": json.dumps({"job": job, "env": sorted(os.environ), "cwd": os.listdir(".")}), "model": "fake"}, sys.stdout)
"""


class TarsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        (root / "tars/.venv/bin").mkdir(parents=True)
        (root / "tars/.venv/bin/python").symlink_to(sys.executable)
        (root / "tars/.env").write_text("X=1\n")
        (root / "tars/.tars_sessions").mkdir()
        self.file = root / "tars/.tars_sessions/abc.json"
        self.file.write_text(json.dumps({"title": "t", "history": [
            {"role": "user", "content": "PRIVATE question"},
            {"role": "assistant", "content": "reply", "action_log": ["TOOLLOG"]},
            {"role": "developer", "content": "HIDDEN"}, {"role": "user", "content": [{"x": 1}]}]}))
        for patch in (mock.patch.dict(os.environ, {"GRANTS_HOME": str(root / "g"), "OWNER_SECRET": "x"}),
                      mock.patch.object(tars_connector, "CHILD", ECHO)):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop("GRANTS_TARS_HOME", None)
        grants.add_session("s", "SUMMARY", f"tars:{self.file}")

    def ask(self, *scopes):
        token = grants.create_grant("s", "bob", scopes, release="auto")[1]
        return json.loads(grants.ask(token, "q")["answer"])

    def test_model_gets_only_what_the_grant_can_read(self):
        got = self.ask("ask")
        self.assertEqual(json.loads(got["job"]["prompt"]), {"SESSION": "SUMMARY", "QUESTION": "q"})
        self.assertEqual(got["job"]["system"], grants.ANSWER_PROMPT)
        text = json.loads(self.ask("ask", "read:all")["job"]["prompt"])["SESSION"]
        self.assertEqual(text, "user: PRIVATE question\n\nassistant: reply")

    def test_answerer_runs_in_an_empty_folder_and_small_environment(self):
        got = self.ask("ask")
        self.assertEqual(got["cwd"], [])
        self.assertNotIn("OWNER_SECRET", got["env"])

    def test_failure_is_closed_and_never_falls_back_to_claude(self):
        token = grants.create_grant("s", "bob", ["ask"], release="auto")[1]
        with mock.patch.object(tars_connector, "CHILD", "raise SystemExit('boom')"), \
                mock.patch.object(grants, "run_claude") as claude, mock.patch("sys.stderr"):
            with self.assertRaises(grants.GrantError) as e:
                grants.ask(token, "q")
        self.assertEqual(e.exception.code, "answer_failed")
        claude.assert_not_called()

    def test_claude_answers_only_when_the_owner_chose_it(self):
        source = f"tars:{self.file}"
        self.assertIsNot(grants.answer_with(source), grants.claude_answer)
        with mock.patch.dict(os.environ, {"GRANTS_TARS_ANSWERS": "claude"}):
            self.assertIs(grants.answer_with(source), grants.claude_answer)

    def test_only_session_files_are_accepted(self):
        env = self.file.parent.parent / ".env"
        for bad in (env, self.file.parent / "missing.json", "/etc/hosts"):
            with self.assertRaises(tars_connector.TarsError):
                tars_connector.session_file(bad)

    def test_unreadable_session_is_reported_as_unavailable(self):
        self.file.write_text("{half")
        with self.assertRaises(grants.GrantError) as e:
            grants.read(grants.create_grant("s", "bob", ["read:all"])[1], "all")
        self.assertEqual(e.exception.code, "session_unavailable")


if __name__ == "__main__":
    unittest.main()
