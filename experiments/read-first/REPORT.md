# Which changed functions should a reviewer read first?

**Result: closed.** The order we chose finds later repaired functions no better than chance. All three
fixed numbers are missed.

## Question

A reviewer has little time. Can a program put the changed functions of a pull request in an order, so that
the mistakes sit in what is read first? Later pull requests show where mistakes were: they repaired them.

## How it was counted

- 351 merged pull requests of this repository; 149 of them say in title, branch or commit messages that they
  repair something. For the lines these took away, git says which earlier pull request wrote them.
- That gave 1,240 cases. Two fresh readers (language models, neither saw the other's answers) judged each: was the
  function wrong when it was written, or did only the wish change? They agreed on 1,191 (96%). Both said wrong for
  296: **279 repaired functions, written by 104 pull requests**. That is enough to go on.
- The order was chosen on the older half of the pull requests and frozen in commit `b0ff4a04a`. The newer half was then
  measured. Its pull requests with fewer than 117 later merges were left out as too young, because on the older half
  half of the repairs took that long.
- *The number*: a reader stops after 30% of the changed lines of each pull request. How many of the repaired functions were
  read by then? A function read in part counts in part. Reading by chance gives 30%.
- *Complex* means many ways through a function (branches, loops, conditions). The *95% interval* shows how far the
  number moves when other pull requests are drawn from the same ones.

| Order of reading | Older half: 72 pull requests, 163 functions | **Newer half: 10, 21** | Newer half with the young ones: 31, 115 |
|---|---|---|---|
| a. as the diff shows them | 28.6% (21.2 to 36.2) | 14.7% (0.0 to 34.5) | 24.6% (17.6 to 32.7) |
| b. by chance | 30.0% (29.7 to 30.4) | 29.8% (28.7 to 30.6) | 29.9% (29.5 to 30.1) |
| c. smallest function first | 31.3% (23.7 to 39.2) | 10.0% (0.0 to 16.1) | 25.9% (16.9 to 33.9) |
| d. largest function first | 24.3% (18.0 to 30.9) | 39.9% (21.4 to 65.2) | 30.8% (23.8 to 46.0) |
| e. most complex first | 33.3% (26.8 to 40.1) | 25.7% (4.5 to 52.9) | 42.2% (26.2 to 53.1) |
| f. not reached by the pull request's tests first | 27.1% (19.5 to 35.7) | 10.0% (0.0 to 27.3) | 24.3% (16.7 to 31.5) |
| g. most repaired file first | 32.7% (25.0 to 41.2) | 48.3% (27.0 to 71.4) | 30.6% (22.8 to 41.0) |
| **h. new functions first, then most complex (chosen)** | 35.2% (28.3 to 43.0) | 16.1% (0.0 to 41.2) | 32.4% (18.7 to 42.5) |

The first column was used to choose, so it flatters h. The last one was not planned and decides nothing; it shows whether
the result hangs on ten pull requests. Somebody who knew every mistake would reach 97% in the same time.

## The three fixed numbers

| Number | Measured on the newer half | |
|---|---|---|
| 1. The chosen order reaches at least 60% | 16.1% (0.0 to 41.2) | **missed** |
| 2. At least 15 points more than the best of a to d, interval above 0 | 23.8 points *less* than d (41.7 to 11.1 less) | **missed** |
| 3. No worse than chance in any third by size | small 9.7% against 29.4%, middle 33.3% against 29.9%, large 9.1% against 29.8% | **missed** |

**Why.** On the older half, where the rankings were chosen, every order stands between 24% and 35%, close to the 30% of
chance: mistakes lay about where the changed lines lay, and the look of a function said little more. On the newer half g
has 48.3%, but it was not the chosen order, and it falls to 30.6% with the young pull requests. The best number of the
unplanned look is 45.4% (33.2 to 53.9), for complexity per changed line, a candidate for h that lost on the older half. One
pull request holds 40 of those 115 functions. Perhaps complexity helps a little; nothing comes near 60%.

**The controls hold.** In a made-up history where the last and most complex function is always the wrong one, e gives 100% and
a gives 0%. With the real labels swapped at random, a long function drawn more often, every order gives 29% to 31%.
When each function is drawn equally often, "smallest first" gives 46% to 52% and "largest first" 17% to 21%
without knowing anything, because more short functions fit into the time. The protocol said so before.

## Two examples

- **It works: #343** (issues and comments built from a template). `GitHubPost.from_markdown` is new and the most complex of 33
  functions, so it is read first. It cut off a section whose text held one of the post's own headings; #597 repaired it.
- **It fails: #222** (automatic fixes for code rules). Six of 144 functions were repaired later and none is read in time;
  they stand at places 25 to 79. Five have no branch at all: they describe which code a rule matches, and they forgot
  a case, such as a second spelling of the same argument (#678). A missing case leaves no complexity to see.

## What was not checked

- No person checked the readers' answers. Both readers are the same language model, so they can share a mistake.
- Mistakes nobody repaired, repairs that only add lines, repairs that do not say so, and code outside Python functions
  are not seen. 82 cases could not be tied to a function and were dropped.
- The newer half is small, 10 pull requests, so its numbers move a lot. Still, no interval of h reaches 60%.
- One repository. No real reader took part, and only orders from these cheap facts were tried.

## Recommendation

Do not build a "read these first" list from size, complexity, tests reached by name or earlier repairs of the file: here it
would do about as well as chance. This says nothing about orders from other facts, or by somebody who reads the code.

*Every number comes from `results/*.json` (`history.py`, `truth.py`, `judge.sh`, `measure.py`); the rules and every
deviation are in `PROTOCOL.md`.*
