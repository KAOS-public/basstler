# Learning judge: handover

The experiment for #481. This branch never merges; what is kept is split into small pull requests.

## State

- The code is `basstler.review_judge` in `packages/notes`, with the commands of `basstler judge`: `learn`, `predict`, `compare`, `report`, `propose-gates`, `confirm`, `backtest`. It posts nothing and decides nothing.
- `predict` reads the diff in parts and lists what the owner might write. It then checks each candidate in the files and raises at most five points, each with its lines, a reason and a chance in ten. Below four in ten it stays silent.
- Only confirmed criteria are used. `--unconfirmed <name>` judges by a proposal as if it were confirmed.
- No criterion is confirmed yet.

## Where the catalogue is

It is not in this repository, and must not be. It is on the owner's private page, artifact `aa4c866b-5f82-4fe1-ac4e-31e07ae23e44`:

- `catalogue/`: the proposed criteria, decision kinds, habits, gates and the comments nothing was learned from.
- The page's database, collection `answers`: the owner's answers to the eleven questions. `answer` is `yes`, `no` or `reworded`, with `wording` and `reach`.
- `sealed/`: two predictions for #500. Do not open them, and do not tell the owner what they say, before the owner has reviewed #500.

To restore the store, copy the files of `catalogue/` into `~/.local/share/basstler/review-judge/repositories/KAOS-public/basstler/`, and `sealed/500-at-most-five-points.yaml` to `judgements/500.yaml` below it. Do not run `learn` instead: it proposes afresh, under other names than the page's.

## Next steps

1. Record the owner's answers: `basstler judge confirm <name> --reach <reach>`, with `--question "<wording>"` for a reworded one.
2. Once the owner has reviewed #500, run `basstler judge compare 500`. The other sealed prediction is in the older format, so compare it by hand.
3. Predict each coming pull request before the owner reviews it, and compare afterwards. Those reviews are the only real test left.

## What was measured

Held-out test, run once with the earlier version, which had no limit of five points: learned from 266 comments before 2026-12-12, tested on 71 comments of 12 pull requests (#437 to #485). These pull requests are used up as a test.

| | After learning | Without learning |
| --- | --- | --- |
| Caught by everything raised | 22 | 9 |
| Of the 52 comments the owner worded | 17 | 1 |
| Raised, nothing the owner wrote near it | 359 of 393 | 191 of 216 |

Tuning numbers of the present version, which are no proof. The ten proposals with the most evidence stood in for confirmed criteria.

| Learned before | Tested on | Points | The owner raised it too | Comments caught |
| --- | --- | --- | --- | --- |
| 2026-12-06 | 8 pull requests | 6 | 3 | 7 of 112 |
| 2026-12-10 | 4 of the same 8 | 4 | 2 | 4 of 60 |

The first row is what the cut at four in ten leaves of a run made without it: 32 points, 6 shared with the owner, 12 comments caught. The cut was chosen on that run.

## What the tuning taught

- Judging the diff in parts raised recall most; one pass over a large diff names one place where the owner marks each.
- The order of the points carries the signal. Over two runs without the cut, the first two points matched the owner in 6 of 18 cases, the others in 1 of 22.
- All five matches above the cut rest on repeated fields. A script can check much of that, and the gate was sent to the session that builds the checkers.
- Criteria about types matched in 3 of 3 points in those two runs, yet the judge gives them a low chance. That is the first thing to look at.
- Not tried: telling the judge how often its points on each criterion were shared by the owner in past comparisons, and asking twice and keeping what both answers raise.
- `learn` drops concerns raised only once or twice. It dropped "does it work where it is used" (#426, #454), which was added by hand as `works-where-used`.

## Limits

- One owner and one repository.
- A point the owner wrote nothing near is not proven wrong, only not raised.
- A model matches points with comments. The 22 matches of the held-out test were read by the session that built it, and by nobody else.
- `learn` reads review threads only, not review bodies or comments on the pull request.
- The kind of change is only the sensitive areas the model names; an item's difficulty is not used, and minor misses are not told from major ones.
- One backtest costs about 8 to 12 US dollars at list price, one prediction about 0.4 to 1.

## To split off first

`basstler` commands ending with their message and status instead of a traceback (`packages/basstler/src/basstler/__main__.py`) has nothing to do with the judge.
