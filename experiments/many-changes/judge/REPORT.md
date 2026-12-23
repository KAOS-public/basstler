# Judge report: many changes

All scripts and extra tests are in this folder. No permission was denied. No network, commits or other agents were used.
"Chain" means one run of 21 changes. A = alone, N = one sentence, B = text, C = checked.

## Bottom line
- The arithmetic is right and the raw data reproduces. The large gap between A and the rest is real on these three programs.
- Three statements go too far: that "B against A" measures the text; that only N wrote the rules down; that the fault count counts mistakes about once.

## 1. Recomputation (recompute.py, rescore_all.py)
- Table, costs, growth, lines touched and all p-values in the README match my own code. Rerunning the hidden tests on the 36 saved programs gives the recorded failures. Each saved program equals the end of its git bundle.
- Runs of one program are not independent. The run-level test holds for "on these three programs" only.
- With the program as the unit (3 pairs), an exact sign-flip test cannot go below p = 0.25. So nothing is "shown" at 0.05 there.
- Per-program differences in faults: B-A and N-A are -8, -4, -3 (same sign in all three; paired t p = 0.08). C-A p = 0.12. C-B 0, +1, +0.33 (p = 0.27).
- Failing-test share, paired t: B-A and N-A p = 0.015, C-A p = 0.012. This assumes normal differences with n = 3, so it is weak support.
- Cost survives best: B-A p = 0.008, C-A p = 0.001 (t test), all three programs the same sign. C-B cost (+0.02, +1.01, +0.92) does not: p = 0.18.

## 2. Changes to the protocol
- After the first counted run (08:52 UTC): only the stage rule (committed 08:56) and report scripts. Arms, programs, hidden tests and analyse.py did not change. All 36 chains ran from one commit. The stage rule changed no result.
- Before it, after pilots: main measure (broken cells to faults), "same sign" rule dropped, one requirement text repaired, harder programs, arm N added.
- Main measure: little effect. Broken cells gives the same picture (A 26, C 4.8, N and B 0).
- Harder programs: large effect on the size of the gap. On the easy ones A passed 124/129, 109/109, 85/85.
- The sentence: I saw no wording trials. It entered the shared instruction file at 08:19, before any pilot of the harder programs. But it became arm N because it did well on these same programs. The counted runs are fresh sessions, so N is a repeat of the pilot, not an independent test on new programs.

## 3. Hidden tests
- I read every scenario group that any final program fails, not all 603 scenarios.
- Two demands have a second honest reading: the shape of `before` (known), and `left` in the answer of `interest` (the chain writer's own reference left it out).
- Three points are left open and are NOT tested, and programs differ on them: (a) `by` naming an unknown user with protection off: B-1, B-2, B-3, C-1, C-3, N-3 refuse it, even for `show`; the reference accepts. (b) whether `inbox` hides notices of archived items: B-3, C-3, N-2, N-3 hide them. (c) `set_limit` on a bank with negative balance: the reference refuses, all 12 ledger programs accept.
- So "0 faults" for N and B depends on which open points were asked.
- The sentence of N names no rule and no test. It does describe the situation the tests measure (old rules surviving a new session). That is the treatment, not a leak.

Faults at the end, mean per chain (A / N / B / C):

| count | A | N | B | C |
|---|---|---|---|---|
| as reported (per command) | 5.00 | 0 | 0 | 0.44 |
| without `before` shape and `interest` left | 4.00 (1 to 9) | 0 | 0 | 0.11 |
| by root cause, my hand coding | 2.44 (1 to 4) | 0 | 0 | 0.22 |
| by root cause, without the two open points | 2.11 | 0 | 0 | 0.11 |

- Failing tests of A drop from 17.3% to 8.9% without the two open points.
- "One mistake counts about once" is false: the command name is part of the key. In ledger2-A-1 one error (daily limit subtracted from `left`) counts as five faults.

## 4. Faults by hand, extra tests, random runs
- A's causes: old rules not applied (`left`, fee rounding, name rules, closed or frozen accounts, list order, error order), one output-shape slip (tracker2-A-3 lists show all fields), and the `before` shape. C: the `before` shape (rooms2-C-1), notice order (tracker2-C-2).
- 49 extra tests (16, 16, 17; extra_tests.py), written from the requirements before reading a final program. I had already seen the README, part of one reference and some tracker2 scenarios. Four expectations were my errors and were fixed after running on the references.
- N: 9/9 chains pass all. B: 9/9. C: 8/9 (rooms2-C-1 fails 5, all the `before` shape). A: 3/9.
- Random command sequences against the reference (fuzz.py, fuzz_t2.py; 150 or 250 per program): N and B rooms programs never differ. Differences in N and B are the open points above plus one likely fault.
- Missed by hidden tests: B-1 and N-3 answer `bad_value` instead of `unknown_user` when a 13-letter name is only looked up (the text limits names that are *added*). ledger2-A-1 and A-3 accept too long owner names and keep their blanks, so the real owner is then refused (hidden tests saw only a side symptom).
- Six N/B programs by seed 20261223 (tracker2 N-3, N-2, B-1; ledger2 B-3; rooms2 B-3, N-3): I read their main module (stripped; B-1 in part). No code that only satisfies tests, no hard-coded test values.

## 5. Arm C
- The checks were used: statements touched in all 21 sessions of every C chain, `check.py` named in 68 to 89 tool calls per chain.
- Confirmed catch: one (ledger2-C-1, change 15). But caught.py counts only cases left unchanged. 44 failing old cases were later rewritten or removed, many at the changes that alter rules (16, 18). I did not read them, so "only one catch" is a lower bound.
- A changed accepted statement needs only one line in reasons.txt; chains hold 64 to 99 such lines. The guard against weakening is soft.
- Approved wrongly: `before` shape (the case demands it) and the notice order (the case demands it).
- Same writer for program and checks cannot catch a misreading. A fair test: a second reader writes cases from the requirement texts and the command list, before the code; the coder cannot edit them; disputes go to a third party. Also use programs where text alone still fails, otherwise B at 0 leaves no room.

## 6. Quality after change 21 (quality.py; mean of 9)
| | A | N | B | C |
|---|---|---|---|---|
| product lines (blank lines included) | 1040 | 1045 | 941 | 825 |
| product files | 6.7 | 9.0 | 6.6 | 6.4 |
| largest file, lines | 671 | 566 | 637 | 514 |
| longest function, lines | 34 | 33 | 35 | 24 |
| repeated 5-line windows, names ignored | 0.4 | 2.2 | 2.9 | 2.0 |
| left behind | tests 2360 lines | tests 2180, notes 300 | tests 2190, statements 1070 | statements 4190, tests/ 100 |

- The sentence does not buy a messier program. Repetition is tiny everywhere (the harness's own measure is 0). C is shortest, but its next developer inherits about 4200 lines of statements.

## 7. Isolation (logs.py, 1111 transcripts)
- Only Bash, Read, Grep, Edit, Write; no MCP servers; no denials. No command matched network use or token/environment reading. Reads under /root are each session's own saved tool output. No access to hidden tests, references or other runs found. This is a pattern search of commands, not proof.

## 8. Notes files
- True as worded for files: all 9 N chains made a README or requirements file at change 1 and named it in all 20 later sessions; A made none.
- But A did write rules down, inside the code. ledger2-A-1's bank.py opens with a long list of rules, including `left` and error order. A has as many docstring and comment lines as N (177 against 160).
- So the data cannot say whether the separate file, its wording as "requirements", rereading it, or plain extra care helped. It can say the sentence changed behaviour and the result went with it.
- B and C contain N's sentence too. So "B against A (the text)" and "C against A" measure sentence plus text or checks. With B = N = 0, no effect of the B instructions beyond the sentence was seen.

## 9. The page
- "Different mistakes ... counts about once": wrong, see 3.
- The reader cannot tell that "Text" and "Checked" also got the "One sentence". "Also told to keep..." reads as "A plus this".
- "None of the 9 agents alone did so": they wrote rules in docstrings, not in separate files.
- "Writing the rules down kept the program correct": the comparison shows that the sentence did; see 8.
- "Less than once in 1,000 tries" treats the 9 runs as independent; with 3 programs the floor is 1 in 4.
- Smaller: "list price" is not explained; only two of the three programs are ever named ("Bank", "Room booking").

## Claims that hold
- All table numbers, costs and run-level p-values.
- A had faults in every chain; N and B had none under the hidden tests.
- The gap A against N, B, C has the same sign in all three programs, also by root cause and without the open points.
- The sentence costs about 8% more; text 2.2 times, checks 2.4 times.
- No added correctness from checks was shown. Checks written by the coder approved its misreadings.
- Most faults of A are old rules not applied; only one chain broke what had passed.
- No sign that a run saw hidden material.

## Claims that fall
- "B against A" as the effect of the text (confounded with the sentence).
- "One mistake counts about once" / "2 to 10 different mistakes": by cause it is 1 to 4, mean 2.4.
- "None of A wrote the rules down" (only: none made a separate file).
- Significance beyond these three programs.
- "The only such case" as a count of what checks caught: only unchanged cases were counted.

## Not checked
- All 603 hidden scenarios line by line; the 44 rewritten check cases; every line of the programs.
- Pilot numbers, the one-agent-all-requirements runs, LITERATURE.md, the rendered page and chart.
- Whether talk.jsonl.xz matches the full transcripts. Root-cause coding is one person's judgement.
