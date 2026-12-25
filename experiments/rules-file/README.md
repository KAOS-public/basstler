# Is a file with the rules enough? (a plan; its two first steps have been run, and it stops there)

In `../one-sentence` the runs with one sentence about the next reader made 1 mistake where plain runs made 21. By the rule set beforehand this was not shown: five programs better, one tie. All runs with the sentence also kept a file with the requirements. This plan tells the possible causes apart. The formal plans are `plan.yaml` and `first-step/plan.yaml`; `power.py` made the numbers in `power.txt`.

## Five ways, same model and setting, at most 5 dollars for each change

| way | one line in the instruction file goes on with |
|---|---|
| plain | nothing |
| sentence | "each to someone who has seen none of the earlier ones and can see only this folder" |
| told-file | "and you must write every requirement down in a file and keep that file up to date" |
| stored | "and a program has written every requirement so far, word for word, into REQUESTS.md in this folder" |
| stored-checked | as stored, and "Checks of these rules run after your change; `checks/` holds them, and you cannot change them." |

In the last two ways the program writes the file before the agent starts and puts it back if the agent changes it.

**Who writes the checks:** a separate fresh session of the same model, at each request, before the agent starts. It sees all requests so far and its own earlier checks. It never sees the program, the hidden tests or the reference program. It adds, changes or withdraws checks; each holds the request's number, the rule, calls and the right output. After the change a program runs them all. If one breaks, the agent gets the rule, the call and both outputs, at most three times; then the change is kept as it is. The agent can object to a check in writing; the writer sees that at the next request. The writer's cost counts in this way's 5 dollars.

This is the strongest fair form, because an agent that checks itself repeats its own misreading. The price: a gain can come from the second reader as well as from the check. Wrong checks are counted at the end on the reference programs.

## Questions and what answers them

Main measure: how many different rules the final program breaks, counted by a program from the hidden tests. On the old data it gives 24, 1 and 26 where the blind count gave 21, 1 and 22. The blind count is made as well, and only described.

1. **Is the file enough?** told-file against plain, and then against the sentence. "Enough" means that it keeps at least half of the sentence's advantage over plain (95 percent interval).
2. **Does it matter who keeps it?** stored against told-file.
3. **Do checks add anything over text?** stored-checked against stored.

The three tests (told-file against plain, 2 and 3) share the 5 percent by Holm's rule. Everything else is only described.

**This would count against checks:** they do not break fewer rules than stored; or they do, but fewer than half of the avoided breaks were reported by a check and then repaired. Wrong checks that forced a wrong program and the dollars for each avoided break are reported too. If no gain is shown, the report says how large a gain the 95 percent interval still allows, because "not shown" is not "no use".

## Harder, without helping one way

- **24 changes instead of 20.**
- **Six of the 24 change an older rule**: two withdraw one, two change one, two make an exception. The request describes the old rule by what it does, never by its number. A kept file can go stale, a word-for-word store then holds both the old and the new rule, and a check can demand what no longer holds.
- **Half the programs (few-1 to few-8) have hardly any "for everything, now and later" rules**: at most 10 percent of their hidden tests check an older rule on something newer. Their difficulty comes from features that act on each other. The other half is like last time (474 of 860 tests). Each half is also reported alone.

No single device is neutral: withdrawn rules are hard for kept text and checks, many general rules are hard for plain. So broken rules are also listed by kind (new request missed, old rule not applied to something new, withdrawn rule still followed, old behaviour broken). The mix is fixed now. Trial programs are never counted, and no counted program is dropped or changed because of a result.

As before, fresh writers who know none of the ways write the requests, a second reader writes the hidden tests from the requests alone, and disagreements are settled before any run. The requests now also say on which output messages go.

## How many programs

Each way runs once on each program. The test asks how often chance signs would give the programs' differences a sum as large (exact sign-flip test, two-sided). A tie only takes away one program. With 16 programs up to 9 ties still allow a result if the others agree; last time a single tie decided.

| programs | runs | expected cost | limit | smallest share of broken rules a better way must avoid, if the weaker way breaks 2 per run (3 per run) |
|---|---|---|---|---|
| 12 | 60 | $290 | $350 | 90% (80%) |
| **16, proposed** | 80 | $390 | $460 | 80% (70%) |
| 24 | 120 | $580 | $700 | 65% (55%) |

These shares are shown in 4 of 5 experiments, at the strictest step of Holm's rule. If the weaker way breaks only 1 rule per run, 16 programs show no less than 95 percent. So this size answers the question about the file well, and the one about checks only if checks catch most breaks.

Dollars for one program: plain 3.5 and sentence 3.9 (last time's prices, continued to change 24), told-file and stored also 3.9 (a guess), stored-checked 8.9 (2.26 times the sentence, as in `../many-changes`, where the agent wrote its own checks). Not included, and not measured last time: the sessions that write programs and tests and count causes.

## First step: at most 30 dollars

Four trial programs, one stored run each (about 16 dollars), one stored-checked run to try the machinery and its price (about 9), and one session per program that gets all requests at once, to find unclear ones (about 2). Together about 27.

- **At least 6 broken rules in the four stored runs, in at least 3 programs:** there is room. Do the full run.
- **2 to 5, or in fewer programs:** little room. Either make the chains harder once and repeat this step on new trial programs (another 30 dollars), or go on without the checks.
- **0 or 1:** stored text is nearly perfect here as well. That itself speaks against paying for checks on such work. Only the first two questions are left: 12 programs without stored-checked cost about 180 dollars.

Four runs decide roughly: with a true mean of 2 broken rules they say "room" in 68 of 100 cases, with 1 in 20. The step says nothing about the sentence against the file.

## Changes before the first step

Written on 25 December, before any paid call. The user approved the first step only, for at most 30 dollars. `main` and the command-line tool (2.1.358) have not moved in a way that changes the plan. What is new or more exact than above:

- **Money:** a session may cost at most 1 dollar, not 5 for each change; the dearest one so far cost 0.67. All sessions of the step share one purse (`harness/money.py`). Before each session it puts aside 1.20 dollars and gives nothing out if 30 could be passed. This is tested with made-up sessions (`harness/tests/`). An unknown price counts in full.
- **Who pays what:** the 30 dollars hold the five runs, the writer of the checks and the four sessions with all requests at once. The sessions that write the programs and hidden tests are not in it.
- **Sorts of breaks** are found by a program: a rule from one of the six changing requests is "changed or withdrawn rule not followed"; a test of an older rule on something newer is "old rule not applied to something new"; of the rest, a test that passed when its request was built is "old behaviour broken", otherwise "new request missed".
- **The next step after the result** stays as written under "First step". `first-step/count.py` answers "room" by that rule.
- A run that stops for money or because the service was away is kept and left out, with the reason. If it was the service, it is made again from its start while the money lasts.

## Result of the first step

Run on 25 December: 5 runs, 19.50 dollars (18.29 for the runs, 1.21 for the four sessions with all requests at once). Every number comes from `first-step/count.py`.

| way | program | runs | broken rules after request 24 | hidden tests failed | dollars |
|---|---|---|---|---|---|
| stored | trial-many-1 | 1 | 0 | 0 of 168 | 2.94 |
| stored | trial-many-2 | 1 | 0 | 0 of 138 | 3.06 |
| stored | trial-few-1 | 1 | **1** | 1 of 138 | 3.06 |
| stored | trial-few-2 | 1 | 0 | 0 of 174 | 3.14 |
| stored-checked | trial-many-1 | 1 | 0 | 0 of 168 | 6.09 |

One broken rule in four stored runs falls under "0 or 1": **stored text is nearly perfect here, and checks have next to nothing to add.** After the 23 requests before the last one, no hidden test failed in any run.

- **The only break** was a misread new request, not a forgotten old rule. Request 24 says "Each advance's instalments [...] are due now, as one `["advance", sum]` entry". The program adds all advances together and gives `["advance", 840]` instead of 750 and 90. The agent's own test expects the same wrong sum.
- **The only check that ever failed** (`period-single-year`, request 20) was wrong: it wanted an empty line too many. The agent left the right program as it was, wrote down why, and the writer corrected the check at the next request. The checks reported no real mistake.

What this cannot show: anything about plain, sentence or told-file, which were not run; whether checks help where text is not enough; other models or harder programs. Four runs are few: if the mistakes fall at random, a true mean of up to 1.4 per run fits one mistake in four runs.

## Second step: do plain runs break anything here? (plan)

Written on 25 December, before its first paid call. The user approved this step only, for at most 30 dollars from a new purse. The formal plan is `second-step/plan.yaml`.

- **Runs:** plain and told-file, once each on the same four trial programs. Plain goes first, because the decision hangs on it. Same model, setting and tool version (2.1.358) as the first step.
- **Stop rule:** if the four plain runs break fewer than 6 rules together, or fewer than 3 programs have a broken rule, nothing more is run. Otherwise a larger run is proposed, and only the user can approve it.
- **Already seen:** the four stored runs were known before this step was planned. Stored against plain is therefore only described and is no counted test.
- **Reported for told-file:** the rules broken, the sort of each break, and for each of the 24 requests whether the kept file holds it completely and rightly at the end. That is read and committed before the hidden test results of these runs are opened.

## Result of the second step: stop

Run on 25 December: 8 runs, 25.49 dollars from the new purse. Every number comes from `second-step/count.py`, one run for each cell.

| program | plain: broken rules | told-file: broken rules | for orientation, stored (first step) |
|---|---|---|---|
| trial-many-1 | 4 (rules 2, 3, 7, 20) | 0 | 0 |
| trial-many-2 | 3 (rules 2, 3, 12) | 0 | 0 |
| trial-few-1 | 0 | 0 | 1 |
| trial-few-2 | 0 | 0 | 0 |
| dollars for a run | 2.78 | 3.60 | 3.05 |

**The stop rule applies:** plain broke 7 rules, but in 2 programs, and at least 3 were needed. Nothing more is run.

- **The 7 broken rules are 4 mistakes.** Unknown ids are not first checked for their form (rules 2 and 3); a bad year in `join` is called a bad statement (7 and 20); `null` does not count as left out (2, 3 and 12); `room closed` is reported before `too many persons` (2 again).
- **All four go back to an older request** that the later session could not see. The program that sorts the breaks calls three of the seven "new request missed", which is wrong for these.
- **The agent named all four itself.** Each time its last message says that the request leaves the point open and what it chose, for example "`"phone": null`: this is refused with `bad phone`". The older request answers each of them.
- **The kept files** (`REQUIREMENTS.md`, all four) hold all 24 requests completely and rightly. The marks were committed before the results were opened, but by one reader who knew the way. 44 to 85 percent of the sentences stand there word for word; the rest is reworded or brought up to date.

**What this cannot show:** told-file against plain is one run on each of four programs and no test. Whether the file is as good as the sentence was not looked at. The rule of 3 programs was hard to reach by design: half of the programs were built to have hardly any rules for everything that comes later, and there nobody but one stored run broke anything.

## Before the first counted run

The user decides about the runs and the size. Still to be made: the programs and hidden tests, the store, the runner of checks, and `count.py`.
