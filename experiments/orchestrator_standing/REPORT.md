# Orchestrator standing: final report

**Result: drop the command, keep two short written rules.** In a test by somebody else,
readers with one written rule did clearly better than the command.

## What was tried

An *orchestrator* is a Claude Code session that starts other sessions and checks on them.
It has to know where each session stands, and which of the user's answers it has acted
on. The user gives those answers on a *board*, a page with questions. When the
orchestrator's conversation gets too long it is replaced by a summary, and facts get lost.

The experiment built a command, `basstler orchestration standing`. It reads the
*transcript*, the file in which Claude Code keeps every tool call and its result, and
prints the state of each session and the answers not acted on yet.

## The second judgement

Somebody else invented 10 mornings of an orchestrator, with 46 open sessions and 25
answers of the user. The right answers were fixed before the command ran. Two fresh
readers got the same raw tool results and, for the sessions, only this rule: *read the
events if a session is pending, failed, or running and unchanged for over an hour;
otherwise believe the label.* The *label* is the state the list of sessions shows; the
*events* are what happened in one session.

| | Command | Reader one | Reader two |
|---|---|---|---|
| Sessions right, of 46 | 24 | 39 | 41 |
| Sessions wrong | 4 | 2 | 0 |
| Sessions left open ("not checked", "read the events") | 18 | 5 | 5 |
| Answers right, of 25 | 24 | 25 | 25 |
| Answers lost | 0 | 0 | 0 |
| Answers shown twice | 1 | 0 | 0 |

- Of the 18 sessions the command left open, the list alone told 12 rightly. The 5 each
  reader left open could not be told from anything that had been read.
- All of reader one's wrong sessions, and 3 of the command's 4, were called done while they
  waited for their own agents or a pull request's checks.

The judge also tried 32 times to make the command lose an answer. Six ways lost one
without a word:

1. The answer was read only with `db_query` or `db_get`, not with `db_list`.
2. It was deleted before it was acted on.
3. It was listed again with `asLevel=view`.
4. The collection's name was typed as `/answers`, or was a nested one.
5. A later `--board` left out an earlier board.
6. Two answers' ids differed only in spaces.

They are not repaired, because the command is dropped.

## What the readers' test does not show

- The readers read short raw results, not those of a long day.
- After a summary the raw results are gone. The readers still had them.
- There were only two readers, so luck is not ruled out. Nobody read without the rule, so
  the test does not show how much the rule itself helped.

## Recommendation

**Do not land the command, neither half.** The sessions half does worse than the rule. The
answers half did no better than reading, can lose answers silently, and is about 1,700
lines with what it needs.

**Land two short rules as text**, worded in `RULES.md`:

- **Sessions.** The first sentence is the rule tested above. The second, on turns that end
  with a question or wait for their own agents or a pull request's checks, was not in the
  readers' instructions, so it has not been measured.
- **Answers.** Write on the board's own row which option and version was acted on, and
  when; after every summary, compare the answers with the rows. **This is a proposal and
  has not been measured.** It needs no code, survives a new machine, and the user sees it.

`main` has no file for orchestrators only. The rules would go in
`plugin/hooks/session-rules.md`, as a section of their own. Every session that uses
basstler's skills reads that file, so sessions that start no others would read them too.

## What the earlier rounds showed

The claims (H1 to H4) are in `HYPOTHESIS.md`, the numbers in `results.json`.

- **H1, the command is always right: refuted** by both judgements. It is right only in the
  author's own 17 situations, after 5 of their right answers were changed.
- **H2, the list's label is not enough: held.** It was wrong for 8 of 23 sessions; with
  the rule, 1 of 23.
- **H3, it prints at most 10% of what the tools answered: refuted.** It prints 10.7%, and
  up to 15.4% with fewer closed sessions in the list.
- **H4, memory alone is worse: held**, but only on summaries invented to hold mistakes. In
  two runs 23 and 26 of 47 answers were wrong from memory, none with the command.

## Where everything is

- `second-judgement/`: the right answers with their checksum, what the readers were given,
  and what the command and the readers answered. All of it is invented.
- The judge's four scripts (`situations.py`, `play.py`, `grade.py`, `break.py`) are left
  out because the project's checks refuse them. The table can be checked by comparing the
  files; the 32 attempts cannot be repeated from here.
- The earlier numbers:
  `PYTHONPATH=test_support .venv/bin/python -m experiments.orchestrator_standing.measure`
- The command stays on this branch only, and never merges.
