# The open pile: report

23 December 2026. Two minutes to read. Nothing here merges, closes or comments; the page only proposes.

## The problem

116 pull requests were open this morning, 114 of them drafts, with 148,542 changed lines
(GitHub counts 148,851). 45 are older than two weeks and hold 96,303 of those lines. Since 8 November, 56 % merged within a day (175 of 311);
of those still open after a week, 8 % merged in the week after (5 of 66).

## The idea

One command reads every open pull request, merges it in memory with git, reads its checks, and puts it
into one of seven groups. Each group has one action. Each line shows what the script found.

```
basstler stack sort-open --page pile.html --data pile.json
```

Run it in a checkout with this branch installed. It took 1 minute 40 seconds on GitHub's state an
hour later (118 open, 19 answers). It fetches commits and touches no branch and no file but the two named.
The page for this morning is [`pile.html`](pile.html).

## What to do about the pile

| Action | Pull requests | Answers from you | Lines freed, with those behind | Can go on at once | Later |
|---|---|---|---|---|---|
| Split each | 6 | 6 | 81,822 | 3 | 33 |
| Decide each experiment | 4 | 4 | 34,417 | 1 | 4 |
| Rebuild or drop each | 8 | 8 | 15,463 | 2 | 7 |
| Let sessions finish them | 28 | 0 | 14,743 | 5 | 10 |
| Land as one tested batch | 5 | 1 | 2,097 | 0 | 0 |
| Leave them, they wait for another | 65 | 0 | | | |

Two facts matter more than the table:

- **Five pull requests hold up 53 others**: #299 (18), #486 (12), #464 (9), #235 (7) and #455 (7).
- **#299, the largest (24,321 lines), needs no split.** Every line it has and `main` lacks is, in the same
  files, already in #495, the top of the chain that starts at #486. The command shows this as evidence but
  still lists it under "Split each". The likely answer is to close it, once the 18 behind it are moved.

## Measured against the numbers committed first

"Frozen" is what was tested. "Corrected" is after two fixes made because of the test, so it proves nothing.

| | Claim | Needed | Frozen | Corrected | |
|---|---|---|---|---|---|
| H1 | settled as a group | 70 % | 85 % (99 of 116) | 84 % | **holds** |
| H1b | the same, without those that only wait | 50 % | 69 % (38 of 55) | 65 % | **holds** |
| H1c | answers left | at most 15 | 19 | 19 | **refuted** |
| H2 | a fresh reader chooses the same group | 23 of 25 | | | **not measured** |
| H2b | "already there" is never wrong | 0 wrong | see below | group is empty | **failed in substance** |
| H3 | names the right end in the past | 75 %, and 10 points above "older than 14 days: close" | 90 % against 80 % | the same | **met to the letter, not convincing** |
| H4 | a cause that separates stuck from quick | factor 2 on both halves, half of the stuck | factor 7.6 and 7.8; 72 % and 73 % | | **holds** |
| H5 | ten seconds | at most 40 words | 19 words | 19 | first half **holds**, reader **not measured** |

**H2b.** The frozen rules proposed closing #376 to #380, because #381 holds all their commits. Git
confirms that, so no work would have been lost. But #381 says it is "not for merging directly" and that
the five land one by one. All five proposals were wrong. The missed phrase is now known to the command;
another wording can be missed the same way.

**H3.** The tested half has only two merged cases, and both rules get them right. The 10 points are
exactly the margin asked for. On the half the rules were settled on, both rules reach 72 %. Taken
together it is 78 % against 74 %. Age alone tells almost as well **how a pull request ends**; it
does not tell what to do. "Older than 14 days: close" would close 45 today, of which 28 only wait for
another one and 3 need nothing but a session.

**H2.** Starting a fresh reader was refused by this session's permission system. The question and the
comparison are ready in `ask_readers.py`. Until it has run, nobody but the author of the rules has judged
the groups.

## What made the pile

Stuck means still open after 7 days. 233 pull requests opened from 8 November to 16 December:

| Known when the work starts, or a day later | Stuck, even numbers | Stuck, odd numbers | Others stuck |
|---|---|---|---|
| Built on another open pull request | 26 of 29 | 22 of 31 | 10 of 85, 8 of 88 |
| 1,500 lines or more after a day | 16 of 24 | 11 of 20 | 20 of 90, 19 of 99 |
| Either of the two | 32 of 43 | 26 of 42 | 4 of 71, 4 of 77 |

Size alone marks fewer than half of the stuck ones, so it does not pass by itself. Being recorded in a
plan also goes with being stuck (33 of 70 and 27 of 72, against 3 of 44 and 3 of 47). This shows what goes
together, not what causes what: many of the stuck ones sit in the same few chains.

Two changes in how work is started follow, as far as that goes:

1. **Do not start work on top of an open pull request; land the lower one first.** This is the strongest
   sign on both halves.
2. **Let drafts count against the review limit.** The policy already stops new items while too many pull
   requests wait for review, but it counts only those out of draft. That is 2 of 116, so it never stops
   anything. Counting the lowest open pull request of each chain would.

## What it does not do

- The 19 answers are today's. The 28 a session finishes come back as a batch to approve, and the 65 that
  wait come back as their turn comes.
- It says where the folders cut a large pull request, not which part needs which.
- It does not judge whether the work is still wanted, or whether the code is good.
- "Checks passed" is about the state they ran on; the page says how many changes landed on `main` since.
- Labels and what GitHub says of a draft's conflicts are not used; git decides.
- In the replay of the past, descriptions and base branches are the final ones, because GitHub keeps no
  earlier ones.

## Recommendation

**Go on, but do not land the command yet.** Use the page once now: the five pull requests that hold up 53,
and #299, are worth it by themselves. Make the review limit count drafts first; it is a small change and
aims at what the numbers show. Land the command only after H2 has been measured
with fresh readers. If they agree on fewer than 23 of 25, drop it.

The small pull requests it would become, in this order, each landed before the next one starts:

1. The review limit counts the lowest open pull request of each chain, drafts included (not built here).
2. Reading one pull request's own change and its conflicts from git, without a checkout.
3. The chains and collections among the open pull requests.
4. The rules, with one group more: "already cut up in another open pull request", for cases like #299.
5. The command and the page.

## Recompute every number

`CLONE` is a bare clone that holds `main` and `refs/pull/*/head`. GitHub's answers are in `data/`.

| Number | Script |
|---|---|
| groups, H1 | `sort_recorded.py CLONE`; the frozen result is `data/pile_with_frozen_rules.json` |
| the problem | `measure_problem.py`; lines and ages: `compare_simple_rule.py` |
| simple rule today, the 53 | `compare_simple_rule.py` |
| H3 | `measure_history.py CLONE even` and `odd` |
| causes, H4 | `record_starts.py CLONE`, then `measure_causes.py even` and `odd` |
| H2 | `ask_readers.py CLONE` (never run) |
