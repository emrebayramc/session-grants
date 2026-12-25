import json, os, tempfile, threading, time, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

import grants


class GrantTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"GRANTS_HOME": self.tmp.name})
        self.env.start()
        grants.add_session("api", "GET /users is paginated.")

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def make(self, *scopes, **kw):
        return grants.create_grant("api", "bob", list(scopes), **kw)

    def refused(self, code, func, *args):
        with self.assertRaises(grants.GrantError) as e:
            func(*args)
        self.assertEqual(e.exception.code, code)

    def test_no_scope_implies_another(self):
        calls = {"ask": lambda t: grants.ask(t, "q", lambda c, q: "a"), "act": lambda t: grants.act(t, "x"),
                 "read:summary": lambda t: grants.read(t, "summary"), "read:all": lambda t: grants.read(t, "all")}
        with mock.patch.object(grants, "conversation", return_value="full text"):
            for held in grants.SCOPES:
                token = self.make(held)[1]
                for wanted, call in calls.items():
                    if held == wanted:
                        call(token)
                    else:
                        self.refused("scope_denied", call, token)

    def test_answerer_sees_only_what_the_grant_can_read(self):
        seen = []
        answerer = lambda context, q: seen.append(context) or "a"
        with mock.patch.object(grants, "conversation", return_value="full text"):
            grants.ask(self.make("ask", "read:summary")[1], "q", answerer)
            grants.ask(self.make("ask", "read:all")[1], "q", answerer)
        self.assertEqual(seen, ["GET /users is paginated.", "full text"])

    def test_revoke_and_expiry(self):
        gid, token = self.make("read:summary")
        grants.revoke(gid)
        self.refused("grant_revoked", grants.read, token, "summary")
        token = self.make("read:summary", hours=1)[1]
        with mock.patch.object(grants.time, "time", return_value=time.time() + 3601):
            self.refused("grant_expired", grants.read, token, "summary")

    def test_revoked_while_answering(self):
        gid, token = self.make("ask", release="auto")
        self.refused("grant_revoked", grants.ask, token, "q", lambda c, q: grants.revoke(gid) and "late")

    def test_review_holds_the_answer(self):
        gid, token = self.make("ask")
        held = grants.ask(token, "q", lambda c, q: "private")
        self.assertEqual(held["status"], "pending")
        self.assertNotIn("private", json.dumps([held, grants.check(token, held["request_id"])]))
        self.refused("not_found", grants.check, self.make("ask")[1], held["request_id"])
        grants.decide(held["request_id"], True)
        self.assertEqual(grants.check(token, held["request_id"])["answer"], "private")
        grants.revoke(gid)
        self.refused("grant_revoked", grants.check, token, held["request_id"])

    def test_max_uses_under_concurrency(self):
        token, results = self.make("read:summary", max_uses=3)[1], []

        def go():
            try:
                results.append(grants.read(token, "summary")["status"])
            except grants.GrantError as e:
                results.append(e.code)
        threads = [threading.Thread(target=go) for _ in range(12)]
        [t.start() for t in threads]; [t.join() for t in threads]
        self.assertEqual((results.count("answered"), results.count("uses_exhausted")), (3, 9))

    def test_token_is_hashed_and_bad_tokens_look_alike(self):
        gid, token = self.make("ask")
        with open(os.path.join(self.tmp.name, "grants.db"), "rb") as f:
            self.assertNotIn(token.split(".")[1].encode(), f.read())
        for bad in ("", None, "g_nope.x", gid, gid + ".wrong"):
            self.refused("invalid_grant", grants.describe, bad)

    def test_redaction(self):
        text = grants.redact("a@b.com ghp_" + "a" * 30 + " " + str(grants.Path.home()) + "/x")
        self.assertEqual(text, "[email removed] [secret removed] ~/x")

    def test_live_grants_stay_with_their_session(self):
        gid, token = self.make("read:summary")
        grants.add_session("api", "New summary.")
        self.assertEqual(grants.read(token, "summary")["text"], "New summary.")
        with self.assertRaises(ValueError):
            grants.add_session("api", "Other project.", "another-session")
        self.assertEqual(grants.read(token, "summary")["text"], "New summary.")
        grants.revoke(gid)
        grants.add_session("api", "Other project.", "another-session")

    def test_only_one_owner_decision_wins(self):
        for _ in range(15):
            token, wins = self.make("ask")[1], []
            rid = grants.ask(token, "q", lambda c, q: "private")["request_id"]
            barrier = threading.Barrier(2)

            def go(approve):
                barrier.wait()
                if grants.decide(rid, approve):
                    wins.append(approve)
            threads = [threading.Thread(target=go, args=(x,)) for x in (True, False)]
            [t.start() for t in threads]; [t.join() for t in threads]
            self.assertEqual(len(wins), 1)
            self.assertEqual(grants.check(token, rid)["status"], "answered" if wins[0] else "denied")

    def test_failures_and_deliveries_are_logged(self):
        def broken(context, question):
            raise grants.GrantError("answer_failed", 502)
        token = self.make("ask")[1]
        self.refused("answer_failed", grants.ask, token, "q", broken)
        rid = grants.ask(token, "q", lambda c, q: "a")["request_id"]
        grants.check(token, rid)
        grants.decide(rid, True)
        grants.check(token, rid)
        self.refused("not_found", grants.check, token, "r_none")
        with grants.db() as con:
            seen = [r["outcome"] for r in con.execute("SELECT outcome FROM log ORDER BY rowid")]
        self.assertEqual(seen, ["created", "allowed", "answer_failed", "allowed", "pending", "checked",
                                "owner_approved", "delivered", "not_found"])

    def test_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), grants.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        token = self.make("read:summary")[1]

        def call(path, body=None, **headers):
            req = urllib.request.Request(f"http://127.0.0.1:{server.server_port}{path}", data=body,
                                         headers={"Authorization": f"Bearer {token}", **headers})
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, json.load(r)
            except urllib.error.HTTPError as e:
                return e.code, json.load(e)
        self.assertEqual(call("/v1/read", b'{"level":"summary"}')[1]["text"], "GET /users is paginated.")
        self.assertEqual(call("/v1/read", b'{"level":"all"}'), (403, {"error": "scope_denied"}))
        self.assertEqual(call("/v1/read", b'[]')[0], 400)
        self.assertEqual(call("/v1/read", b'not json')[0], 400)
        self.assertEqual(call("/v1/grant", Host="evil.example")[0], 403)
        self.assertEqual(call("/v1/grant", Authorization="Bearer x")[0], 401)
        self.assertNotIn("claude_id", call("/v1/grant")[1])

    def test_ratings_are_saved_with_the_decision_and_stay_private(self):
        token = self.make("ask", "act")[1]
        held = [grants.ask(token, "q", lambda c, q: "a")["request_id"] for _ in range(5)]
        grants.decide(held[0], True, useful=True)
        grants.decide(held[1], False, useful=False, thin=True)
        grants.decide(held[2], True, useful=False)
        grants.decide(held[3], True)
        self.assertFalse(grants.decide(held[0], False, useful=False))  # a decision and its rating are final
        self.assertEqual(grants.rating_totals(), {"decided": 4, "rated": 3, "useful": 1,
                                                  "useful_and_approved": 1, "thin_summary": 1, "edited": 0})
        self.assertEqual(grants.check(token, held[0]), {"status": "answered", "request_id": held[0], "answer": "a"})
        self.assertEqual(grants.check(token, held[1]), {"status": "denied", "request_id": held[1]})
        action = grants.act(token, "x")["request_id"]
        with self.assertRaises(ValueError):
            grants.decide(action, True, useful=True)
        self.assertEqual(grants.check(token, action)["status"], "pending")
        self.assertTrue(grants.decide(action, True))
        grants.ask(self.make("ask", release="auto")[1], "q", lambda c, q: "a")
        self.assertEqual(grants.rating_totals()["decided"], 4)

    def test_owner_can_correct_an_answer_while_approving_it(self):
        gid, token = self.make("ask", "act")
        rid, other = [grants.ask(token, "q", lambda c, q: "DRAFT")["request_id"] for _ in range(2)]
        action = grants.act(token, "x")["request_id"]
        for args in ((rid, False, None, False, "x"), (rid, True, None, False, "  "), (rid, True, True, False, "x"),
                     (action, True, None, False, "x")):
            with self.assertRaises(ValueError):
                grants.decide(*args)
        self.assertEqual(grants.check(token, rid)["status"], "pending")
        self.assertEqual(grants.check(token, action)["status"], "pending")
        self.assertTrue(grants.decide(rid, True, useful=False, thin=True, answer="CORRECTED\n"))
        self.assertEqual(grants.check(token, rid), {"status": "answered", "request_id": rid, "answer": "CORRECTED"})
        self.assertFalse(grants.decide(rid, True, answer="again"))
        with grants.db() as con:
            self.assertEqual([tuple(r) for r in con.execute("SELECT * FROM edits")], [(rid, "DRAFT")])
            self.assertIn("owner_edited", [r["outcome"] for r in con.execute("SELECT outcome FROM log")])
        self.assertEqual(grants.rating_totals()["edited"], 1)
        grants.decide(other, True, answer="CORRECTED")
        grants.revoke(gid)
        self.refused("grant_revoked", grants.check, token, other)


if __name__ == "__main__":
    unittest.main()
