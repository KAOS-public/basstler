# Judge's report on the pilot

## Verdict

The numbers hold. The claim holds only as "on these 12 cases". It is no evidence against the idea:
the model reading alone missed nothing, so no method could do better, and stop rules 1 and 2 could not be
passed. The proposed next step is not sound as written, because it would count published labels as truth.

Evidence: `results/`. Scripts: `scripts/` (kept as `.txt` where they are probes and not project code).

## What stands

- **Numbers.** Recomputed from verdicts and condition results: wrong let through A 0/6, B 0/6, B2 0/6, C 1/6,
  D 0/6; right refused 0, 2, 1, 0, 0; intervals and paired p values match. Larger check: 9/118 and 49/100.
  Tool calls, time and tokens match `data/run_costs.json` (not rederived from reader logs, which lack tokens).
- **Protocol.** GitHub's push log: protocol pushed 01:19:54 UTC, results 06:35 and 06:46. All three sealed
  hashes match. The protocol text is unchanged apart from the appended list. Prompts, `cases.json` and the
  judged fixes are unchanged. The draw reproduces byte for byte from its seed, and was followed.
- **Labels.** 4 of 12 checked by hand (case-11, case-03 wrong; case-04, case-02 right): all hold as the
  protocol defines them. Both "right" ones keep a gap in the reported scenario that the project's fix keeps too.
- **No reader is seen to have read a label or another answer.** All tool calls of 61 transcripts searched.
  No reading-only run used a shared folder, so a leak cannot explain A's 6 of 6.

## What falls or needs correcting

- **The shared folder was worse than stated.** It was the experimenter's own: the one listing
  (run-a378be0b, thrown away) shows `answers.json`, `draw.json`, `labels`, `mkanswers.py`. That run also ran
  a script another reader had overwritten. 14 runs (13 counted plus that one) used the folder; 9 of them
  used the same name `t.py`. One more used `/tmp/claude-0/run.sh`. So labels were sealed from the public,
  not from readers. The protocol's note names only `answers.json`.
- **The page's "218 other published fixes"** include the 12 judged fixes. Without them: right 9 of 112
  refused, wrong 44 of 94 (not 49 of 100).
- **Stop rules 1 and 2 "fail"** only because B let 0 through. That is a ceiling, not a result.
- **case-03**, the only case that separates C from the readers, shows a hint: the fix's own comment says
  "This is a bit fragile if column names have underscores", which is the bug. C never saw it.
  No other leftover text, and size does not split the labels (median added lines 10 wrong, 24 right).

## The selection rule and the ceiling (question 4)

- 5 of the 6 kept wrong fixes fail on the report's own example or scenario (01, 05, 08, 11, 12). The sixth
  (03) carries the comment above. All six are easy for a reader.
- 13 of 19 published wrong fixes were removed. No arm ran on them, so the rule's share of the ceiling cannot
  be measured. It is a likely cause, not a shown one.
- `draw.json` holds only candidate ids. `selection_log.md` gives one line per task, with no input or output
  for any of the 13. Four tasks "run while the list was being settled" have no reason recorded.

## "13 of 19 did what the report asked" (question 5)

5 checked. Clear: opensandbox-816, pdm-3759, huggingface-4056. Debatable: virtualizarr-979 (raw inline
strings still raise the very error reported) and pandas-64796 (`method="pad"` still matches NaT). The two
debatable ones are exactly the subtle kind that might separate the arms. 8 of the 13 come from two tasks, so
it is no rate. It does matter beyond this experiment: in these 3, a "resolved = false" label marks a fix
that answers the report.

## What the pilot supports (question 6)

"These cases cannot show it." 0 of 6 reaches 46%; with a true miss rate of 20%, 0 of 6 still happens
26% of the time. Small signs against the condition: one miss every reader caught, one condition that cannot
tell right from wrong (case-11), about 7 estimated minutes per condition.

"A alone on a fresh draw, stop below 1 in 5 missed" needs changes:

1. Do not count misses on published labels. Correct fixes labelled wrong would count as misses, and the
   rule might never fire.
2. Verify labels by running, blind to A's verdict, for what A accepted and what it refused. Record the
   input and output of every fix, the dropped ones too.
3. Fix the rule on the interval. Even with 0 misses, an upper 95% bound under 20% needs 17 verified wrong
   fixes (about 54 published ones at this pilot's yield of 6 in 19).
4. One fix per task, and report "unclear" labels separately, not dropped.
5. Each reader gets a private scratch folder, and no label is on the readers' machine.

## Not checked

- The other 8 labels by hand, and `verify_labels.py` in full.
- That no arm ran before the protocol push: transcripts carry no times.
- The general system text readers got, and paths replaced by `[removed]`.
- The other 8 of the 13 unfair fixes, the memory claims, and the minutes to read a condition (an estimate).
