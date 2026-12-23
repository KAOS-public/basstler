# Orchestrator standing: what is claimed before anything is built

Written 2026-12-23, before the command exists and before any result was seen. The text
below is not edited afterwards; anything learned later is a dated note at the end.

## Problem

An orchestrator is a Claude Code session that starts other sessions and checks on them.
It keeps in its memory which of them run, which wait for a place, which stopped, which
are done but still open, and which of the user's answers it has acted on. That memory is
summarised when it grows long. Facts get lost or go stale: a finished session is left open, a session whose start was refused
waits for a message nobody sends, an answer is acted on twice or never.

## Idea

One command, `basstler orchestration standing`, works this out from facts each time. It
reads the orchestrator's own transcript - the file in which Claude Code already keeps
every tool call with its full result - so nothing has to be copied or summarised by hand.
It prints one state and one next action per session, and the user's answers that nobody
has confirmed as handled. A second command, `handled`, is that confirmation.

## Words used

- **State** of a session: runs; waits for a place; stopped at a usage limit; stopped on
  an error; asks something; done and still open; silent for long; or **not checked**,
  when the results read so far cannot tell and the command names the call that can.
- **Situation**: an invented transcript of tool calls and results in the shape the real
  tools give, with the right state of every open session and the right set of new answers
  written down before the command is built.
- **Raw text**: every character of the tool results in that transcript.
- **The list's own label**: the `status_bucket` the session list gives each session, read
  literally (working = runs, blocked = asks, review ready or completed = done, failed =
  stopped on an error).

## Hypotheses, with the number that decides each

- **H1 - the command is right.** On at least 12 situations, including one whose earlier
  results are stale and one after a summary, it gives the right state for every open
  session, and the set of answers it calls new is exactly the right one. "Not checked" is
  right only where the situation's right answer says so. *Refuted* by one wrong state, one
  dropped answer or one repeated answer.
- **H2 - the list alone is not enough.** The list's own label gives the wrong state for
  at least 25% of the open sessions in the same situations. *Refuted* below 25%: then
  reading the list is nearly as good, and the command is not worth its code.
- **H3 - it is cheap to read.** Over all situations together, the command prints at most
  10% of the characters of the raw text. *Refuted* above 10%. The worst single situation
  is reported too.
- **H4 - memory alone is worse.** A fresh agent given only the orchestrator's summary
  names the wrong state or the wrong set of new answers clearly more often than one given
  the command's output: at least 20 percentage points more, over all questions of the
  situations. *Refuted* below 20 points.

## What these numbers cannot show

- The situations and the command have the same author, so H1 shows that the command does
  what was intended on the cases thought of, not that no other case exists.
- H2 depends on which cases the situations hold, and they were chosen to hold the hard
  ones. It is no estimate of how often the list misleads in real use.
- H4 needs fresh agents. The session building this cannot start any, so the prompts,
  right answers and grading are prepared here, and H4 stays undecided until somebody runs
  them.

## Dated notes

- 2026-12-23, after building: a read-only run on one real transcript showed that a
  board's last page carries an *empty* cursor, where the invented results had none. The
  invented results were corrected and the command, which would have asked for the same
  board again and again, was repaired. No right answer of a situation changed.
- 2026-12-23: H2 is counted over the 23 sessions whose state can be told. The other 7
  have the right answer "not checked", which no label of the list can express; counting
  them as wrong labels would only raise the number.
- 2026-12-23, after somebody else judged the first version: the claims above are
  unchanged, but one figure about an account's limits was taken out of "Problem", where
  it did not belong. The judge's own cases refuted H1 for the first version; `REPORT.md`
  names them.
- 2026-12-23, after the repair: five right answers of four situations changed from "runs"
  to "not checked" (`session_01rat`, `session_01lamps`, `session_01tide`,
  `session_01quay`, `session_01bell`). The list calls a session running while it waits
  for an answer, so nobody can tell until its events are read. The answers written down
  first are kept in `first_answer_key.json`, and H2 and H4 are still counted against
  them.
- 2026-12-23, after the second judgement: on situations somebody else wrote, two readers
  with a short written rule did better than the command. H1 is refuted for the repaired
  version too, and the experiment ends: the command is dropped. `REPORT.md` has the
  numbers, `RULES.md` the text to keep.
