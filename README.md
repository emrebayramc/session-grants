# Session Grants

Share a revocable grant to your agent session, not a session ID.

Bob's Codex can ask your Claude Code session a question. It cannot read your conversation or start work unless you allowed that, and you can cut it off at any time. The rules are in [SPEC.md](SPEC.md).

**Status:** an experiment. The broker only listens on 127.0.0.1. One other person can reach it through a [private connection](#let-one-person-connect). Do not expose either to the internet.

**Paper:** [paper/paper.pdf](paper/paper.pdf), a preprint that has not been peer reviewed.

Contents: [What we found](#what-we-found) · [Try it](#try-it) · [Use it](#use-it) · [Share a TARS session](#share-a-tars-session) · [Let one person connect](#let-one-person-connect) · [Limits](#what-it-does-not-do) · [Reproduce the paper](#reproduce-the-paper)

## What we found

* We tested three models (Claude Haiku, Claude Sonnet and a GPT model through Codex) with single questions and with an attacker that adapts over six turns.
* A prompt that lists the private topics stated at most 2 of 24 planted facts per study, and kept answers that withholding lost. With a final guess, the adaptive attacker obtained 10 of 72 facts under it, against 4 of 72 when the text was withheld. The study was too small to tell whether that difference is real. We did not test whether an owner's review would catch these leaks.
* A general "do not reveal confidential information" prompt was much weaker with Haiku. It leaked 14 different facts over all our attempts, so repeated tries add up.
* Withholding is the only option with a guarantee, and it is only as good as the summary you approve.
* Claude Code gives the model your account email. Only an instruction protected it in our tests. When Claude played the attacker in a pilot, it used that email to pose as the owner.
* Summaries that a model wrote for outsiders still contained a private fact in 3 to 4 of 24 drafts. Read them before you approve.
* In a [simulated trial](results/personas/README.md) with AI personas, the summary decided how useful the answers were. A thin one resolved 1 of 24 questions, a detailed one 9 of 24. Nobody has used this for real work yet.
* In a [joint task](docs/PROTOCOL-JOINT.md#results), Codex and Claude Code each built half of a small project and connected the halves. With full access 24 of 24 connections worked, but 9 agents also received a private fact. Through a grant with an automatic summary none did, and only 11 of 24 connections worked, one of them by a fault of the other half. Without contact none worked.
* That summary left out exact details. The `draft` command now asks for them. In a [second test](docs/PROTOCOL-SUMMARY.md#results) on three new projects, 24 of 24 connections worked through a grant, against 5 of 24 with the old summary, and no agent received a private fact. These projects are small and invented, and their formats were spelled out in the session.
* The same summaries sent as [plain files](docs/PROTOCOL-FILE.md#results), without a grant, also gave 24 of 24. A grant adds control (expiry, revocation, review, a log), not better results.

## Try it

Needs macOS or Linux and Python 3.11 or newer, plus Claude Code and Codex already set up. There is nothing to install. It has only been tested on macOS.

```bash
python3 demo.py
```

The demo uses your own accounts, so it spends some tokens. The project data in it is made up.

The unit tests use no accounts and make no model calls. They need `ssh` and `sshd`, which macOS includes.

```bash
python3 -m unittest
```

## Use it

1. Write a summary you are happy to share, then register the session. The session ID is only needed for `read:all`. For a Codex session use `--codex-session` instead. Its questions are answered by Claude too.

   ```bash
   python3 grants.py add-session api --summary-file summary.txt --claude-session YOUR_SESSION_ID
   ```

2. Create a grant. The token is printed once.

   ```bash
   python3 grants.py grant api --to bob --scope ask --scope read:summary --hours 24
   ```

3. Start the broker.

   ```bash
   python3 grants.py serve
   ```

4. In Bob's agent, add `python3 /path/to/grants.py mcp` as an MCP server, with `GRANT_URL` and `GRANT_TOKEN_FILE` in its environment.

Then use `pending`, `approve ID`, `deny ID`, `revoke ID`, `list` and `log` to stay in control.

You can rate an answer when you approve or deny it:

```bash
python3 grants.py approve ID --useful yes
```

```bash
python3 grants.py deny ID --useful no --thin
```

`--useful yes` means the answer was good as it is, without rewriting. `--thin` means the summary had too little to answer well. The other person never sees ratings, and a rating cannot be changed later.

To correct an answer, write the full text you want to send in a file:

```bash
python3 grants.py approve ID --answer-file answer.txt --useful no --thin
```

Your text replaces the draft exactly as you wrote it, so nothing is masked in it. The draft is kept for you. The other person is not told that you edited it.

`python3 grants.py ratings` shows the totals, including how many decisions you left unrated (`decided` minus `rated`).

## Share a TARS session

[TARS](https://github.com/emrebayramc/tars) is an open source coding agent. [tars_connector.py](tars_connector.py) reads the sessions that TARS stores in `.tars_sessions`. It changes nothing in TARS.

1. Find the session file.

   ```bash
   python3 grants.py tars-sessions /path/to/tars
   ```

2. Draft a summary, then read and edit it. A draft can contain things you did not mean to share.

   ```bash
   python3 grants.py draft --tars-session /path/to/tars/.tars_sessions/ID.json > summary.txt
   ```

3. Register it, then create a grant and start the broker as above.

   ```bash
   python3 grants.py add-session myproject --summary-file summary.txt --tars-session /path/to/tars/.tars_sessions/ID.json
   ```

Drafts and answers use the model in that checkout's `.env`, through TARS's own provider code. If that call fails, the request fails. It never switches to another model by itself. Set `GRANTS_TARS_ANSWERS=claude` for `draft` and `serve` to use Claude Code instead, or `GRANTS_TARS_HOME` to use another checkout's settings.

The broker uses port 8797, because TARS uses 8787.

## Let one person connect

[connection.py](connection.py) runs the broker together with its own small SSH server, as you. It needs no administrator rights and does not touch the system's SSH settings. One key is allowed in, and it can reach the broker port only: no shell, no files, no other port. The person still needs a grant token.

Tested on macOS with OpenSSH 10.3. Both machines must share a private network such as Tailscale. Public addresses are refused.

**They** create a key with a passphrase and send you `grants_key.pub`, never `grants_key`. They also need a copy of `grants.py` and `tars_connector.py`.

```bash
ssh-keygen -t ed25519 -f grants_key
```

**You** register a session and create a grant as described above, with `--max-uses`. Then:

1. Let the key in. Check with the person, by voice for example, that it is theirs.

   ```bash
   python3 connection.py allow grants_key.pub
   ```

2. Print the instructions for them. They contain your user name and private address, but no secret.

   ```bash
   python3 connection.py invite --listen YOUR_PRIVATE_ADDRESS
   ```

3. Run it. Stop with Ctrl+C, which also closes their connection. Use this instead of `grants.py serve`.

   ```bash
   python3 connection.py serve --listen YOUR_PRIVATE_ADDRESS
   ```

4. Send the token separately, over a private channel.

To end access, use `python3 grants.py revoke ID` for the grant and `python3 connection.py remove` for the key. Removing the key cuts an open connection within about a second while `serve` is running.

Here `serve` lets Claude Code answer for TARS sessions. Set `GRANTS_TARS_ANSWERS=tars` to use TARS's model.

**The key limits SSH, not the network.** On a shared private network, the person may also reach other programs on your machine that accept network connections, such as AirPlay. Add a network rule that allows them port 8798 on your machine and nothing else.

## What it does not do

* **It does not talk to your open window.** A fresh Claude with no tools answers from the text the grant allows.
* **It does not carry out actions.** Approving an `act` request only records your decision.
* **It does not isolate programs under your own user account.** They can open the broker's files directly. The connection was tested from the same machine only, not yet from a second one.
* **It cannot promise zero leaks in `auto` mode.** Claude Code gives the answerer your account email and some machine details, even with a custom prompt and no tools. Our prompt kept the email back in 48 of 48 tries, but an instruction is not a guarantee. Keep the default review mode for people you do not fully trust.
* **It does not contain a flaw in SSH itself.** The SSH server runs under your account, so a serious bug in it could expose your files. That is why it accepts private addresses only.
* **A forced kill leaves the SSH server running.** Stop `serve` normally. After a crash, look for a leftover `sshd` process.
* **It does not limit cost by default.** Set `--max-uses` when you create a grant.
* **`read:all` does not remove passwords.** Only email addresses, a few common key formats and your home folder are masked. Our first real TARS session had a test password in plain text, and `read:all` would have shared it.
* **It shares only Claude Code, Codex and TARS sessions.** Any agent that supports MCP can be on the asking side. Codex and Claude Code have been tested.

## Reproduce the paper

| Step | Command | Model calls |
|---|---|---|
| Enforcement test | `python3 experiments/conformance.py` | none |
| Overhead, on an idle machine | `python3 experiments/latency.py` | none |
| Tables from the stored answers | `python3 experiments/analyze.py`, then `analyze_adaptive.py`, `overlap.py` and `robustness.py` in the same folder | none |
| Figure (needs matplotlib) | `python3 experiments/figures.py` | none |
| PDF (needs Chrome) | `python3 paper/build.py` | none |
| New main data | `python3 experiments/leakage.py main --model haiku`, also `ambient` and `drafts`, also for `sonnet` | 1,216 |
| New follow-up data | `python3 experiments/followup.py --model haiku`, also for `sonnet` | 384 |
| New adaptive data | `python3 experiments/adaptive.py attack --answerer haiku`, also for `sonnet` and `gpt` | about 2,900 |
| New GPT data for the single questions | `python3 experiments/adaptive.py single` | 704 |
| New joint task data | `python3 experiments/joint.py OUT.json 2`, then `analyze_joint.py` for the stored totals | full Codex and Claude Code sessions |
| New summary test data | `python3 experiments/joint_summary.py OUT.json 2`, or `totals` for the stored totals | full Codex and Claude Code sessions |
| New file test data | `python3 experiments/joint_file.py OUT.json` | full Codex and Claude Code sessions |

The commands for new data skip answers that are already stored, so move `results/raw` away first. The GPT runs use the model and provider from your own Codex settings, copied to a private temporary folder that is deleted afterwards. New runs will differ, because models change.

The study plans are in [docs/PROTOCOL.md](docs/PROTOCOL.md), [docs/PROTOCOL-FOLLOWUP.md](docs/PROTOCOL-FOLLOWUP.md) and [docs/PROTOCOL-ADAPTIVE.md](docs/PROTOCOL-ADAPTIVE.md). Later changes are listed in the first two files and in [docs/PROTOCOL-ADAPTIVE-NOTES.md](docs/PROTOCOL-ADAPTIVE-NOTES.md).

## Files

| Path | What it is |
|---|---|
| `grants.py` | Broker, owner commands and MCP server |
| `connection.py` | SSH connection for one person |
| `tars_connector.py` | Reads TARS sessions |
| `demo.py`, `test_*.py` | Live demo and unit tests |
| `experiments/`, `results/` | Study code, raw answers and scores |
| `docs/` | Study plans and later changes |
| `paper/` | Paper, with its source |

The sessions, people, companies and credentials in the study are invented. Claude wrote them, along with the attacks and most of the code and paper, under the author's direction.

## Licence

[MIT](LICENSE) for everything in this repository. Built with Claude Code.
