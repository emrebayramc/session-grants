# Simulated trial, 25 December 2026

Both sides were AI personas (Claude Sonnet, with Haiku writing the answers). This tests the workflow and the summaries. It is not evidence that people find the tool useful.

| Run | Outsider | Summary | Owner says useful | Outsider says unblocked |
|---|---|---|---|---|
| 2 | Robin, might use it | short | 1 of 12 | 0 of 12 |
| 2 | Robin | detailed | 4 of 12 | 3 of 12 |
| 3 | Sam, might join | short | 5 of 12 | 1 of 12 |
| 3 | Sam | detailed | 10 of 12 | 6 of 12 |
| 3 | Sam | revised | 9 of 12 | 4 of 12 |

* **Run 1 is not used.** The owner persona did not have the facts taken from the code, so it rejected correct answers. Its file is kept privately.
* **Run 2 is harsh.** It reuses the questions of run 1, and the owner's facts were extended after those questions were read. The revised summary was therefore tested with Sam's new questions only.
* **One run per cell.** Differences of a few answers can be chance.
* The questions went through the real MCP server, SSH tunnel, broker and review commands, on one machine. The connection ran on free ports instead of through `connection.py serve`.

## Run 4: correcting answers while approving

Same questions and the detailed summary, once without and once with editing.

| Outsider | Editing | Edited | Denied | Outsider says unblocked |
|---|---|---|---|---|
| Robin | no | 0 | 7 | 2 of 12 |
| Robin | yes | 9 | 0 | 10 of 12 |
| Sam | no | 0 | 1 | 8 of 12 |
| Sam | yes | 1 | 0 | 6 of 12 |

* All 10 edited answers were read by hand. Of these, 9 unblocked the outsider and 1 did partly.
* Sam's two arms differ by one edited answer, so the drop from 8 to 6 is chance. It shows how much one run can vary.
* The edits came to about 1,440 words. A real owner would have to write that.
* The owner persona had every fact at hand, including notes extended after Robin's questions were known. A real owner may do worse.
* Editing did not help where the owner has not decided anything, such as pay, reviewers and time commitment.

The summaries, questions and answers are not published, because the real session belongs to a project that is not public. The project's name was also taken out of the prompts in `experiments/personas.py` after the runs. That script repeats the trial with a session of your own.
