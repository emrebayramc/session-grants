#!/usr/bin/env python3
"""A private connection to the broker for one person.

Runs a separate SSH server as you, without touching the system's SSH settings. The one allowed key can open
a tunnel to the broker port and nothing else: no shell, no files, no other port. A grant token is still needed.
"""
import argparse, getpass, http.server, ipaddress, os, re, shutil, signal, subprocess, sys, threading, time
from pathlib import Path

import grants

BROKER_PORT, SSH_PORT = 8797, 8798
PRIVATE = [ipaddress.ip_network(n) for n in
           ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "::1/128", "fc00::/7")]

CONFIG = """\
ListenAddress {listen}
Port {ssh_port}
HostKey "{folder}/host_key"
AuthorizedKeysFile "{folder}/allowed_key"
PidFile none
AllowUsers {user}
AuthenticationMethods publickey
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM no
StrictModes yes
MaxAuthTries 3
MaxStartups 5:50:10
LoginGraceTime 20
ClientAliveInterval 30
ClientAliveCountMax 3
LogLevel VERBOSE
# No shell, command, file transfer or terminal
MaxSessions 0
ForceCommand /usr/bin/false
PermitTTY no
PermitUserRC no
PermitUserEnvironment no
# One destination only
AllowTcpForwarding local
PermitOpen 127.0.0.1:{broker_port}
PermitListen none
AllowStreamLocalForwarding no
AllowAgentForwarding no
X11Forwarding no
PermitTunnel no
GatewayPorts no
"""


def folder():
    path = grants.home() / "connection"
    path.mkdir(mode=0o700, exist_ok=True)
    return path


def write(path, text):
    """Replace a private file in one step, so the server never reads half of it."""
    new = path.with_suffix(".new")
    new.unlink(missing_ok=True)
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(text)
    new.replace(path)


def private_address(text):
    """Refuse public addresses and 'every interface'."""
    address = ipaddress.ip_address(text)
    if not any(address in net for net in PRIVATE if net.version == address.version):
        raise ValueError(f"{text} is not a private address. Use this machine's Tailscale address.")
    return str(address)


def allow(public_key, broker_port=BROKER_PORT):
    """Let exactly one key in. The key file's own options and comment are dropped."""
    keys = [x for x in public_key.splitlines() if x.strip()]
    match = re.fullmatch(r"ssh-ed25519 ([A-Za-z0-9+/=]{68})( .*)?", keys[0].strip()) if len(keys) == 1 else None
    if not match:
        raise ValueError("expected one ssh-ed25519 public key (the .pub file)")
    path = folder() / "allowed_key"
    if path.exists():
        raise ValueError("someone already has access. Run 'remove' first.")
    write(path, f'restrict,port-forwarding,permitopen="127.0.0.1:{broker_port}" ssh-ed25519 {match[1]}\n')


def remove():
    path = folder() / "allowed_key"
    found = path.exists()
    path.unlink(missing_ok=True)
    return found


def host_key():
    path = folder() / "host_key"
    if not path.exists():
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", str(path)], check=True)
    return " ".join(path.with_suffix(".pub").read_text().split()[:2])


class Handler(grants.Handler):
    timeout = 30  # a stalled client may not hold a thread forever


class Server:
    """Broker and SSH server together, so the allowed port never leads to some other program."""

    def __init__(self, listen, ssh_port=SSH_PORT, broker_port=BROKER_PORT):
        self.listen = private_address(listen)
        host_key()
        self.key = self.key_state()
        self.broker = http.server.ThreadingHTTPServer(("127.0.0.1", broker_port), Handler)
        threading.Thread(target=self.broker.serve_forever, daemon=True).start()
        config = folder() / "sshd_config"
        write(config, CONFIG.format(listen=self.listen, ssh_port=ssh_port, folder=folder(), user=getpass.getuser(),
                                    broker_port=self.broker.server_port))
        self.sshd = subprocess.Popen([shutil.which("sshd") or "/usr/sbin/sshd", "-D", "-f", str(config),
                                      "-E", str(folder() / "ssh.log")], stdin=subprocess.DEVNULL)

    @staticmethod
    def key_state():
        try:
            return (folder() / "allowed_key").read_text()
        except FileNotFoundError:
            return None

    def disconnect(self):
        """End open tunnels. A new login would be checked against the key file again."""
        found = subprocess.run(["pgrep", "-P", str(self.sshd.pid)], capture_output=True, text=True).stdout
        for pid in found.split():
            try:
                os.kill(int(pid), signal.SIGTERM)
            except ProcessLookupError:
                pass

    def check(self):
        """Call often. Cuts open tunnels when the key changes. False when the SSH server has stopped."""
        now = self.key_state()
        if now != self.key:
            self.key = now
            self.disconnect()
        return self.sshd.poll() is None

    def close(self):
        if self.sshd.poll() is None:
            os.kill(self.sshd.pid, signal.SIGSTOP)  # no new logins while the open ones are ended
            self.disconnect()
            self.sshd.terminate()
            os.kill(self.sshd.pid, signal.SIGCONT)
            self.sshd.wait(10)
        self.broker.shutdown()
        self.broker.server_close()


INVITE = """\
Send this to the other person. It holds no secret. Send the grant token separately.

1. Save this line as grants_known_hosts:

[{listen}]:{ssh_port} {host_key}

2. Keep this running while you use the connection:

ssh -N -F none -i YOUR_KEY -o IdentitiesOnly=yes -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=grants_known_hosts -p {ssh_port} -L 127.0.0.1:{broker_port}:127.0.0.1:{broker_port} {user}@{listen}

3. Add "python3 /path/to/session-grants/grants.py mcp" to your agent as an MCP server, with
   GRANT_URL=http://127.0.0.1:{broker_port} and GRANT_TOKEN_FILE=/path/to/token
"""


def invite(listen, ssh_port=SSH_PORT, broker_port=BROKER_PORT):
    return INVITE.format(listen=private_address(listen), ssh_port=ssh_port, broker_port=broker_port,
                         host_key=host_key(), user=getpass.getuser())


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("allow", help="let one person's public key in").add_argument("public_key_file")
    sub.add_parser("remove", help="take the key away and cut open tunnels")
    for name, text in (("invite", "print what to send to that person"), ("serve", "run the broker and the connection")):
        sub.add_parser(name, help=text).add_argument("--listen", required=True, metavar="PRIVATE_ADDRESS")
    a = p.parse_args()
    try:
        if a.cmd == "allow":
            allow(Path(a.public_key_file).expanduser().read_text())
            print("allowed")
        elif a.cmd == "remove":
            print("removed" if remove() else "nobody had access")
        elif a.cmd == "invite":
            print(invite(a.listen))
        else:
            os.environ.setdefault("GRANTS_TARS_ANSWERS", "claude")
            server = Server(a.listen)
            signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
            signal.signal(signal.SIGHUP, lambda *_: sys.exit(0))
            print(f"listening on {server.listen} port {SSH_PORT}, broker only. Stop with Ctrl+C.", flush=True)
            try:
                while server.check():
                    time.sleep(1)
                sys.exit(f"the SSH server stopped. See {folder() / 'ssh.log'}")
            except KeyboardInterrupt:
                pass
            finally:
                server.close()
    except (OSError, ValueError) as e:
        p.error(str(e))


if __name__ == "__main__":
    main()
