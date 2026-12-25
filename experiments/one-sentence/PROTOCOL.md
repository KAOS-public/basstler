# Protocol

Written on 23 December 2026, before any run and before the programs of this experiment existed.

## Question
In `../many-changes` one extra sentence in the instruction file was enough for an agent to pass every hidden test on three small programs. The sentence had already done well in a trial on the same programs. Two questions are open:
1. Does it also help on new programs?
2. Is it this sentence, or would any call for care do the same?

## Programs
Six new programs of different kinds (`writers/kinds.json`), each with 20 requirements that come one after the other: `notes` (reader for a recipe format), `shifts` (scheduler), `query` (query language over tables), `spans` (library without a command line), `stock` (stock with orders and undo), `layout` (text layout).

- **Writer.** For each program one fresh session writes the requirements and a reference program (`writers/chain-prompt.md`). It is not told about the arms, the sentence, or the experiment before. It is asked for four to six rules that also hold for what is added later, and one or two later changes of a rule. That is where the plain agent failed before, so the programs are made to leave room; they are no sample of all software.
- **Reader.** For each program another fresh session sees only the requirements and writes about 130 hidden tests with the expected answers (`writers/tests-prompt.md`). Places with two readings go to a list instead.
- **Where they disagree**, or the reader lists a place: the writer says what was meant and makes the requirement clear, or the test is dropped. If the text was already clear, the side that misread it is repaired. All of this happens before any counted run and is listed in `writers/README.md`.
- **Third reading.** One agent with the instruction file of A gets all 20 requirements at once. It must pass at least 98% of the tests; what it fails is looked at in the same way. These six runs do not count. After the first counted run, texts and tests are fixed. A test found wrong later is reported and taken out for all arms, with the numbers before and after.

## Arms
The same instruction file word for word, except for one line:
- **A**: "Every change comes as one new requirement."
- **N**: "Every change comes as one new requirement, each to someone who has seen none of the earlier ones and can see only this folder." The sentence of the experiment before, unchanged.
- **P**: "Every change comes as one new requirement, so work very carefully and check your work twice, because hidden tests check everything that you do." A call for care with the same number of words (18 each), fixed here.

## A run
As before (`../many-changes/PROTOCOL.md`, "A run"): every requirement is a fresh session that sees only the program's folder and this requirement; same model and effort, at most 5 dollars and 40 minutes per session; hidden tests, other runs and references are out of its reach; it never learns a test result. All runs start from one frozen copy of the committed files. The network is not cut off; transcripts are searched for its use.

## Rounds and stop rules
- Round 1: one run for each program and arm, 18 runs, all started together.
- Room: round 2 (18 more) follows only if A has at least one mistake by cause after the last requirement in at least 3 of the 6 programs. Otherwise the report says that there was no room.
- Only if round 1 shows a difference (N has fewer mistakes than A in at least 4 programs and more in none) and money is left: one run per arm with one other model, on the program where A had the most mistakes. It is only described.
- Hard limit: 130 dollars at list price for all runs of agents under test, the six runs with everything at once included. No run starts after 26 December, 22:00 UTC (first version: 24 December; see "Change during round 1"). When a limit stops a round, only programs with all three arms count.

## How it is judged
- **Main measure**: mistakes by cause after requirement 20. For each program one fresh session gets the final programs under random names, without their notes and instruction files, and the hidden tests each fails. It puts failing tests that come from the same error in the program into one cause, and marks causes where the requirement can honestly be read in two ways. Those are left out of the main number and shown beside it. It is not told which arm a program is from. Notes in the code can still hint at it.
- **Unit**: the program. For each program and arm the mean over its runs.
- **Test**: the exact sign test over the six programs, two-sided; equal programs drop out. Only 6 of 6 gives p = 0.03; 5 of 5 with one tie gives 0.06, 5 of 6 gives 0.22. So with six programs only a difference in the same direction in every program counts as shown.
- **Comparisons**: N against A (does it hold on new programs?), N against P (is it the reader who comes next, not care?), P against A (does care help?). If N beats A but not P, the sentence as such is not shown to matter.
- Beside it, without a claim: exact permutation test of the runs within programs (after round 2), share of failing tests, automatic count of faults as in the experiment before, size of the program, tokens, dollars, and what each run leaves for the next developer: files of notes, lines of docstrings and comments.
- After the last round one fresh session tries to prove the result wrong (`judge/`).

## Known weak points, stated before
- Writers, readers, coders of causes and the agent under test come from one family of models, so they may share misreadings.
- 20 requirements and a few hundred lines are still small.
- P speaks of hidden tests. That is more than a neutral call for care, and may make the agent test more.

## Change during round 1

Written on 23 December, about 12:15 UTC, while round 1 was running at about step 9 of 20. The progress lines of the runs (tests passed per step) had been on the screen; no result had been compared or read by arm. The reason is the weekly usage limit of the account, which may be reached before the reset on 25 December, 03:00 UTC, and not anything in the results.

- A run is cut off by the limit when any of its sessions ended, or did not start, because of the usage limit, whatever step it had reached. Such a run is not continued: its folder is set aside unread, and the run is repeated from its start after the reset. This holds for every arm and program alike. Every such run is listed with the step it reached, and its cost counts towards the 130 dollars.
- A run that finished all 20 steps without such a session stands and is never repeated.
- The raw output of a run is pushed as soon as the run is finished.
- Round 2 starts only after the reset, and only if the room rule asks for it.

## An error in the material, found after round 1

Written after round 1, before the blind count. In the program shifts the requirements never say that error messages go to standard output. The writer of the hidden tests knew it from my prompt (`writers/tests-prompt.md`), and the third reader happened to guess it. All three runs of round 1 write them to standard error from requirement 2 on, an honest reading, and fail about half of the hidden tests for it (N as many as A and P).

- As planned for a place with two honest readings, it is left out of the main number.
- So that those tests can still find other mistakes, the final programs of all runs, in every program, arm and round, are judged once more by one rule: when a command writes nothing to standard output, its message on standard error counts as its answer (`rescore.py`). The blind count uses these verdicts. The first verdicts stay in each run's `record/`.
- The requirements stay as they are in round 2, so that both rounds are the same.
- Seen when rescoring round 1, before the blind count: the program notes has the same gap. There A and P write messages to standard error and N to standard output, so 17 tests that A and P had failed now pass. The rule above was written before this was seen and is not changed for it.

## How the two rounds become one answer

Written on 23 December after the count of round 1 and before any run of round 2. Round 1 gave 10, 0 and 12 mistakes for A, N and P, with N below both in five programs and a tie in spans.

- Both rounds count the same, and there is one answer, from both together. Round 1 is not reported as a result of its own, and round 2 cannot be left out, whatever it shows.
- For each program and arm the number is the mean of its two runs' mistakes by cause. The sign test compares these six pairs of means, for N against A, N against P and P against A. A comparison is shown only at p < 0.05, which needs all six programs in the same direction. Otherwise the report says "not shown", with the count of programs.
- Since round 1 has a tie in spans, N against A can reach six of six only if A makes a mistake there in round 2 and N makes fewer. The same holds for P. This is known now; the rule is not changed for it.
- The permutation test of the runs within programs stays beside it, without a claim.
- Round 2 is counted blind by fresh sessions with new random letters and the same prompt, without the causes found in round 1.
- Every table is given twice: with the later rule for the output of messages, and with the first verdicts, where a message on the other output counts as one more mistake.
- If a program lacks a complete round 2 (three arms), its round 1 alone gives its means, and the report says so.
- For every mistake it is noted whether the missed rule stood in a file that the session could have read (`results/rule-in-reach/`). This is only described. It is the ground for a possible next experiment, "keep the rules in a file" against the sentence.

## Corrections after the judge

Written on 25 December, after both rounds. The texts added for N and P have 17 words each, not 18. The change during round 1 was committed at 12:11 UTC, not after 12:15. The automatic count of faults was not made (see README.md).
