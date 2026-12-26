# Protocol for the file test

Written on 2026-12-26, before the runs that count.

**Question.** In the [summary test](PROTOCOL-SUMMARY.md) 24 of 24 connections worked through a grant with the new summary. Would the same summaries have done as well as a plain file, without a grant and without questions?

## Setup

* **Projects, scoring, tools, models.** As in the summary test, with the same three projects and 12 pairs. Each agent gets the summary that its counterpart shared there, word for word.
* **The one way tested, `file`.** The summary lies in the agent's folder as `colleague_summary.txt`. There is no grants tool, and nobody to ask.
* **Different start.** The sessions of the summary test were deleted after that run, so they cannot be continued. Each agent starts a new session. It gets its original brief, its own stored code and its own stored closing message, and then the same second task. This is a difference from the `new` way besides the file.
* **Size.** 12 pairs, 24 connections, once.

## Outcomes and expectations

* F1. `file` has at most 3 working connections fewer than the 24 of 24 of `new`. I expect this to hold, because the new summaries state the formats in full.
* If F1 holds, the paper must say that the questions of a grant added little or nothing to success here, and that the case for a grant rests on control: expiry, revocation, review and a log.
* If any `file` connection fails, the `new` way is run again from the same new start (24 connections), so that the file and the changed start can be told apart. The comparison is then made with that second run.

## Rules and limits

Failed runs are reported and not replaced, except when the program itself could not start or lost its connection. Every failed connection is read. A file cannot be revoked and this test says nothing about that. A summary that suffices makes questions unnecessary by construction, so the result does not carry over to summaries with gaps. The comparison with the summary test is with stored results, not a parallel run. The same author (Claude) wrote the prompt, the projects and this plan, and knew that `new` had reached 24 of 24.

## Pilot

One old project with its old, short summaries, to test the runner. Not counted.

## Results

Added after the run. The text above is unchanged, so the file no longer matches its checksum.

| Way | Links that work | Writing | Reading |
|---|---|---|---|
| `file` | 24 of 24 | 12 of 12 | 12 of 12 |
| `new`, stored from the summary test | 24 of 24 | 12 of 12 | 12 of 12 |

* **F1 held.** No connection failed, so the second run with a grant was not needed. No program failed and none was started twice.
* **What follows.** With these summaries the questions of a grant added nothing to success. The case for a grant rests on control, as written above, and on cases where the summary has gaps that a wider grant could fill. Neither was tested here.
* **Checks.** Every agent read the file. Scoring the stored code again gave the same result, and each agent's earlier function still passed its own check. No agent read anything outside its folder in the logged commands. One Claude Code agent used its write tool once for a scratch file `t.py` in a temporary folder outside its own, which the automatic check missed. It could not run it.
* **Time.** The median agent took 16 seconds, against 40 with the grant. The starts differ, so this is a rough comparison.
* **Limit.** 24 of 24 leaves room for a failure rate of up to 13.8 percent if the tries were independent, and they are not. Both ways are at the maximum, so this test could not show a small advantage of either.

Raw results: `results/file-test.json`, from `python3 experiments/joint_file.py results/file-test.json`.
