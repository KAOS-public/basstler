# Is a file with the rules enough? (a plan, no runs yet)

In `../one-sentence` the runs with one sentence about the next reader made 1 mistake where plain runs made 21. By the rule set beforehand this was not shown: five programs better, one tie. All runs with the sentence also kept a file with the requirements. This plan tells the possible causes apart: the sentence, the file, who keeps it, and checks. The formal plans are `plan.yaml` and `first-step/plan.yaml`; `power.py` made the numbers in `power.txt`.

## Five ways, same model and setting, at most 5 dollars for each change

| way | one line in the instruction file goes on with |
|---|---|
| plain | nothing |
| sentence | "each to someone who has seen none of the earlier ones and can see only this folder" |
| told-file | "and you must write every requirement down in a file and keep that file up to date" |
| stored | "and a program has written every requirement so far, word for word, into REQUESTS.md in this folder" |
| stored-checked | as stored, and "Checks of these rules run after your change; `checks/` holds them, and you cannot change them." |

In the last two ways the program writes the file before the agent starts and puts it back if the agent changes it.

**Who writes the checks:** a separate fresh session of the same model, at each request, before the agent starts. It sees all requests so far and its own earlier checks. It never sees the program, the hidden tests, the reference program, or how the hidden tests are written. It adds, changes or withdraws checks; each holds the number of the request, the rule in its words, calls and the right output. After the change a program runs them all. If one breaks, the agent gets the rule, the call and both outputs, at most three times; then the change is kept as it is. If the agent thinks that a check is wrong, it writes down why, and the writer of the checks sees that at the next request. The writer's cost belongs to this way and counts in its 5 dollars.

I chose a separate writer because it is the strongest fair form: an agent that checks itself repeats its own misreading. The price is that a gain can come from the second reader as well as from the check. If this form does not help, weaker ones hardly will. How many checks were wrong is counted at the end on the reference programs.

## Questions and what answers them

Main measure: how many different rules the final program breaks, counted by a program from the hidden tests. It needs no judgement. On the old data it gives 24, 1 and 26 where the blind count gave 21, 1 and 22. The blind count by cause is made as well, and only described.

1. **Is the file enough?** told-file against plain, and then against the sentence. "Enough" means that it keeps at least half of the sentence's advantage over plain (95 percent interval).
2. **Does it matter who keeps it?** stored against told-file.
3. **Do checks add anything over text?** stored-checked against stored.

Told-file against plain, stored against told-file, and stored-checked against stored are the three tests. They share the 5 percent by Holm's rule. Everything else is only described.

**This would count against checks:** they do not break fewer rules than stored; or they do, but fewer than half of the avoided breaks were reported by a check and then repaired. Also reported against them: wrong checks that forced a wrong program, and the dollars for each avoided break. If they are not shown to help, the report also says how large a gain the 95 percent interval still allows, because "not shown" is not "no use".

## Harder, without helping one way

- **24 changes instead of 20.**
- **Six of the 24 change an older rule**: two withdraw one, two change one, two make an exception. The request describes the old rule by what it does, never by its number. A kept file can go stale, a word-for-word store then holds both the old and the new rule, and a check can demand what no longer holds.
- **Half the programs (few-1 to few-8) have hardly any "for everything, now and later" rules**: at most 10 percent of their hidden tests check an older rule on something newer. Their difficulty comes from features that act on each other. The other half is like last time (474 of 860 tests). The result is also given for each half.

No single device is neutral: withdrawn rules are hard for kept text and checks, many general rules are hard for plain. So every broken rule is also listed by kind: new request missed, old rule not applied to something new, withdrawn or changed rule still followed, old behaviour broken. The mix is fixed now. Trial programs are never counted, and no counted program is dropped or changed because of a result.

As before, fresh writers who know none of the ways write the requests, a second reader writes the hidden tests from the requests alone, and every disagreement is settled before any run. This time each request must also name the output on which messages go.

## How many programs

Each way runs once on each program: more programs tell more than more runs. The test takes the difference of each program and asks how often chance signs would give a sum as large (exact sign-flip test, two-sided). It uses the size of the differences, and a tie only takes away one program. With 16 programs up to 9 ties still allow a result if the others agree; last time a single tie decided.

| programs | runs | expected cost | limit | smallest share of broken rules a better way must avoid, if the weaker way breaks 2 per run (3 per run) |
|---|---|---|---|---|
| 12 | 60 | $290 | $350 | 90% (80%) |
| **16, proposed** | 80 | $390 | $460 | 80% (70%) |
| 24 | 120 | $580 | $700 | 65% (55%) |

These shares are shown in 4 of 5 experiments, at the strictest step of Holm's rule. If the weaker way breaks only 1 rule per run, 16 programs show no less than 95 percent. So this size answers the question about the file well, and the one about checks only if checks catch most breaks. Real runs on one program were more alike than the calculation assumes, so it is rather careful.

The cost for one program is plain 3.5, sentence, told-file and stored about 3.9 each, and stored-checked about 8.9 dollars. The first two come from last time's prices, continued to change 24. Told-file and stored are guessed to cost what the sentence did. The last one is the sentence times 2.26, as in `../many-changes`, where the agent wrote its own checks. Not included, and not measured last time: the sessions that write programs and tests and count causes.

## First step: at most 30 dollars

Four trial programs, one stored run each (about 16 dollars), one stored-checked run to try the machinery and its price (about 9), and one session per program that gets all requests at once, to find unclear ones (about 2). Together about 27.

- **At least 6 broken rules in the four stored runs, in at least 3 programs:** there is room. Do the full run.
- **2 to 5, or in fewer programs:** little room. Either make the chains harder once and repeat this step on new trial programs (another 30 dollars), or go on without the checks.
- **0 or 1:** stored text is nearly perfect here as well. That itself speaks against paying for checks on such work. Only the first two questions are left: 12 programs without stored-checked cost about 180 dollars.

Four runs decide roughly: with a true mean of 2 broken rules they say "room" in 68 of 100 cases, with 1 in 20. The step says nothing about the sentence against the file.

## Before the first counted run

The user decides about the runs and the size (`plan.yaml` holds the proposed one). Still to be made: the programs and hidden tests, the store, the runner of checks, and `count.py`. The plan is then checked with `experiment-rules --plan-only` and pushed.
