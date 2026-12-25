"""Tests for the private connection: a real SSH server on this machine, and attempts to get past it."""
import getpass, http.server, json, os, socket, subprocess, tempfile, threading, time, unittest, urllib.error, urllib.request
from pathlib import Path
from unittest import mock

import connection, grants


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait(condition, seconds=8):
    end = time.time() + seconds
    while time.time() < end:
        if condition():
            return True
        time.sleep(0.05)
    return False


def get(port, token="", path="/v1/grant", timeout=5):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()
    except (OSError, http.client.HTTPException):
        return None, ""


class Decoy(http.server.BaseHTTPRequestHandler):
    hits = 0

    def do_GET(self):
        Decoy.hits += 1
        self.send_response(200); self.end_headers(); self.wfile.write(b"DECOY")

    def log_message(self, *a):
        pass


class ConnectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.dir = Path(cls.tmp.name).resolve()
        patch = mock.patch.dict(os.environ, {"GRANTS_HOME": str(cls.dir / "g")})
        patch.start()
        cls.addClassCleanup(patch.stop)
        for name in ("friend", "stranger"):
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", name, "-f", str(cls.dir / name)], check=True)
        cls.ssh_port, cls.broker_port = free_port(), free_port()
        connection.allow((cls.dir / "friend.pub").read_text(), cls.broker_port)
        cls.server = connection.Server("127.0.0.1", cls.ssh_port, cls.broker_port)
        cls.addClassCleanup(cls.server.close)
        (cls.dir / "known").write_text(f"[127.0.0.1]:{cls.ssh_port} {connection.host_key()}\n")
        cls.decoy = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Decoy)
        threading.Thread(target=cls.decoy.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.decoy.server_close)
        cls.addClassCleanup(cls.decoy.shutdown)
        grants.add_session("s", "SUMMARY")
        cls.token = grants.create_grant("s", "bob", ["read:summary"])[1]
        assert wait(lambda: socket.socket().connect_ex(("127.0.0.1", cls.ssh_port)) == 0)

    def options(self, key="friend"):
        return ["-F", "none", "-i", str(self.dir / key), "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
                "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={self.dir / 'known'}"]

    def ssh(self, *args, key="friend"):
        return ["ssh", *self.options(key), "-p", str(self.ssh_port), *args, f"{getpass.getuser()}@127.0.0.1"]

    def tunnel(self, *args, key="friend"):
        p = subprocess.Popen(self.ssh("-N", "-o", "ExitOnForwardFailure=yes", *args, key=key),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p

    def broker_tunnel(self):
        port = free_port()
        p = self.tunnel("-L", f"127.0.0.1:{port}:127.0.0.1:{self.broker_port}")
        self.assertTrue(wait(lambda: get(port, self.token)[0] == 200))
        return p, port

    def test_friend_reaches_the_broker_and_still_needs_a_token(self):
        _, port = self.broker_tunnel()
        self.assertEqual(json.loads(get(port, self.token)[1])["session"], "s")
        self.assertEqual(get(port)[0], 401)

    def test_no_other_port_is_reachable(self):
        self.assertEqual(get(self.decoy.server_port)[1], "DECOY")  # it is there for local programs
        before = Decoy.hits
        for target in (f"127.0.0.1:{self.decoy.server_port}", f"localhost:{self.decoy.server_port}",
                       f"[::1]:{self.decoy.server_port}", f"127.0.0.1:{self.ssh_port}"):
            port = free_port()
            p = self.tunnel("-L", f"127.0.0.1:{port}:{target}")
            self.assertTrue(wait(lambda: socket.socket().connect_ex(("127.0.0.1", port)) == 0))
            self.assertEqual(get(port), (None, ""), target)
            p.kill()
        socks = free_port()
        self.tunnel("-D", f"127.0.0.1:{socks}")
        self.assertTrue(wait(lambda: socket.socket().connect_ex(("127.0.0.1", socks)) == 0))
        def via_socks(to):
            return subprocess.run(["curl", "-s", "-m", "5", "--socks5", f"127.0.0.1:{socks}",
                                   f"http://127.0.0.1:{to}/v1/grant"], capture_output=True, text=True).stdout
        self.assertIn("invalid_grant", via_socks(self.broker_port))  # the proxy works, for the broker only
        self.assertEqual(via_socks(self.decoy.server_port), "")
        self.assertEqual(Decoy.hits, before)

    def test_no_shell_command_or_files(self):
        proof, local = self.dir / "proof", self.dir / "local"
        local.write_text("x")
        target = f"{getpass.getuser()}@127.0.0.1"
        scp = ["scp", "-q", "-P", str(self.ssh_port), *self.options()]
        batch = self.dir / "batch"
        batch.write_text("pwd\n")
        attempts = [self.ssh() + ["touch", str(proof)], self.ssh("-tt"), self.ssh("-s") + ["sftp"],
                    scp + [str(local), f"{target}:{proof}"], scp + ["-O", str(local), f"{target}:{proof}"],
                    scp + [f"{target}:{local}", str(proof)],
                    ["sftp", "-b", str(batch), "-P", str(self.ssh_port), *self.options(), target]]
        for cmd in attempts:
            r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15)
            self.assertNotEqual(r.returncode, 0, cmd)
            self.assertEqual(r.stdout.strip(), "", cmd)
        self.assertFalse(proof.exists())

    def test_nothing_can_be_opened_on_this_machine(self):
        port, sock = free_port(), self.dir / "s.sock"
        for args in (("-R", f"127.0.0.1:{port}:127.0.0.1:9"), ("-R", f"{sock}:127.0.0.1:9")):
            self.assertNotEqual(self.tunnel(*args).wait(10), 0, args)
        self.assertFalse(sock.exists())
        listener = socket.socket(socket.AF_UNIX)
        self.addCleanup(listener.close)
        listener.bind(str(sock)); listener.listen(); listener.settimeout(1)
        port = free_port()
        self.tunnel("-L", f"127.0.0.1:{port}:{sock}")
        self.assertTrue(wait(lambda: socket.socket().connect_ex(("127.0.0.1", port)) == 0))
        with self.assertRaises(TimeoutError):
            listener.accept()

    def test_other_keys_and_passwords_are_refused(self):
        self.assertEqual(self.tunnel(key="stranger").wait(10), 255)
        r = subprocess.run(["ssh", "-v", *self.options("stranger"), "-p", str(self.ssh_port),
                            f"{getpass.getuser()}@127.0.0.1"], capture_output=True, text=True, timeout=15)
        self.assertIn("Permission denied (publickey)", r.stderr)

    def test_removing_the_key_cuts_an_open_tunnel(self):
        p, port = self.broker_tunnel()
        key = connection.folder() / "allowed_key"
        saved = key.read_text()
        try:
            self.assertTrue(connection.remove())
            self.assertTrue(self.server.check())
            self.assertEqual(p.wait(10), 255)
            self.assertEqual(self.tunnel().wait(10), 255)
        finally:
            connection.write(key, saved)
            self.server.check()

    def test_only_one_plain_key_and_private_addresses(self):
        pub = (self.dir / "stranger.pub").read_text()
        with self.assertRaises(ValueError):
            connection.allow(pub)  # someone already has access
        with mock.patch.dict(os.environ, {"GRANTS_HOME": str(self.dir / "g2")}):
            for bad in ("", pub + pub, 'command="x" ' + pub, "ssh-rsa AAAA x"):
                with self.assertRaises(ValueError):
                    connection.allow(bad)
            connection.allow(pub.strip() + ' x" permitopen="*:*\n')
            self.assertNotIn("*", (connection.folder() / "allowed_key").read_text())
        for bad in ("0.0.0.0", "::", "8.8.8.8", "example.com"):
            with self.assertRaises(ValueError):
                connection.private_address(bad)
        self.assertEqual(connection.private_address("100.101.102.103"), "100.101.102.103")

    def test_stopping_ends_open_tunnels(self):
        ssh, broker = free_port(), free_port()
        with mock.patch.dict(os.environ, {"GRANTS_HOME": str(self.dir / "g3")}):
            connection.allow((self.dir / "friend.pub").read_text(), broker)
            server = connection.Server("127.0.0.1", ssh, broker)
            known = self.dir / "known3"
            known.write_text(f"[127.0.0.1]:{ssh} {connection.host_key()}\n")
            self.assertTrue(wait(lambda: socket.socket().connect_ex(("127.0.0.1", ssh)) == 0))
            opts = [x if "UserKnownHostsFile" not in x else f"UserKnownHostsFile={known}" for x in self.options()]
            port = free_port()
            p = subprocess.Popen(["ssh", "-N", *opts, "-p", str(ssh), "-L", f"127.0.0.1:{port}:127.0.0.1:{broker}",
                                  f"{getpass.getuser()}@127.0.0.1"], stderr=subprocess.DEVNULL)
            self.addCleanup(p.kill)
            self.assertTrue(wait(lambda: get(port)[0] == 401))
            server.close()
            self.assertEqual(p.wait(10), 255)
        self.assertIsNotNone(server.sshd.poll())


if __name__ == "__main__":
    unittest.main()
