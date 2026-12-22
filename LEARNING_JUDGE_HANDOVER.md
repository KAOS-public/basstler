# Learning judge: handover

The experiment for #481. This branch never merges; what is kept is split into small pull requests.

## State

- The code is `basstler.review_judge` in `packages/notes`, with the commands of `basstler judge`. It posts nothing and decides nothing.
- `gather OWNER/NAME` reads everything the owner wrote on a repository's pull requests: line threads, review bodies and the comments below them. It leaves out what sessions posted, and the owner's answers to reviewers of the owner's own work.
- `learn` works on every repository gathered. A cheap model reads the concern behind each comment, what it is about and how much of the change it covers. A strong model drafts criteria from the concerns. The cheap model then sorts every concern under the criteria, confirmed ones included.
- `standings.yaml` keeps, for each criterion, its subject, its weight, and how often it was raised on others' work and on the owner's. A concern about the whole change weighs 10, about one class or function 3, about one line 1. Those weights are a choice, not a measurement.
- `predict` reads the diff in parts, looks at the design of the whole change in the files, checks each candidate there and raises at most five points. It keeps the points below four in ten as `held_back`.
- `confirm` and `refuse` record the owner's answers. A refused entry is never proposed again.

## The owner's answers

All eleven answers of the first round are recorded in the store. Some criteria are confirmed for one repository only; the page says which are worth asking the owner about again.

What the comments say about how the owner reviews is on the page, and must not be repeated here: this repository is public.

## Where the catalogue is

It is not in this repository, and must not be. It is on the owner's private page, artifact `aa4c866b-5f82-4fe1-ac4e-31e07ae23e44`:

- `catalogue/`: a copy of the store, without the owner's reviews.
- The page's database, collection `answers`: the owner's answers. The twelve new questions carry the names of their proposals.
- `sealed/`: three predictions for #500, all at commit `c6001239`. Do not open them, and do not tell the owner what they say, before the owner has reviewed #500.

To restore the store:

1. Copy what is in `catalogue/` into `~/.local/share/basstler/review-judge/`.
2. Run `basstler judge gather` for `cram2/cognitive_robot_abstract_machine` and for `KAOS-public/basstler`. It asks no model and takes a few minutes. A cloud session needs cram2 attached first; use it for reading only.
3. Copy `sealed/500-learned-from-both-repositories.yaml` to `repositories/KAOS-public/basstler/judgements/500.yaml`.

`learn` replaces every open proposal, under new names. Record the answers on the page before running it again.

## Next steps

1. Record the answers to the twelve new questions with `basstler judge confirm <name> --reach <reach>`, with `--question "<wording>"` for a reworded one, or with `basstler judge refuse <name>`.
2. Once the owner has reviewed #500, run `basstler judge compare 500`, and compare the two older sealed predictions by hand.
3. Do not show the judge's points to the owner before a review yet: see the test.

## The held-out test

The newest fifth of the reviews of each repository, chosen by date before learning. Of those, every pull request up to 400 lines and every second bigger one was judged, to limit the cost. The judge learned from the older reviews only; the twenty heaviest proposals stood in for confirmed criteria. Run once, at `35c811f5`. One pull request had to be asked again, because the model named a criterion that does not exist.

| | Pull requests | Points raised | The owner's too | Right concern, other place or fix | Nothing near | Owner's comments | Caught |
| --- | --- | --- | --- | --- | --- | --- | --- |
| cram2, over 400 lines | 16 | 35 | 4 | 4 | 27 | 176 | 6 |
| cram2, up to 400 lines | 6 | 5 | 0 | 0 | 5 | 15 | 0 |
| basstler, over 400 lines | 11 | 23 | 3 | 4 | 16 | 116 | 5 |
| basstler, up to 400 lines | 7 | 5 | 0 | 1 | 4 | 15 | 0 |
| All | 40 | 68 | 7 | 9 | 52 | 322 | 11 |

- 19 comments without a concern are left out.
- With a cut at three in ten: 155 points, 13 shared, 17 comments caught. At five in ten: 20 points, 1 shared.
- basstler is not a clean test: earlier versions were tuned and tested on many of the same pull requests. cram2 is.
- There was no run without learning, so the test does not show what learning adds.
- These pull requests are now used up.

## What to look at first

- The chances are not calibrated: points given four in ten or more were shared in one of ten. Set them from past comparisons, not from the model's own judgement.
- The judge turns every criterion into a request for a change and never asks a question.
- The model puts too many comments under "whole change".

## Limits

- One owner. Both repositories are public; `learn` pools them, so gather no private repository into the same store.
- A point the owner wrote nothing near is not proven wrong, only not raised.
- A model matches points with comments. The session that built the test read every match, and nobody else has.
- A model answer naming an unknown criterion stops the command. Running it again continues where it stopped.

## Cost at list price

About 64 US dollars in all: 27 for three tuning runs, 32 for the test, 4 for the final catalogue, 1 for comparing it with what the owner says they look for, 0.6 for the prediction. One prediction costs about 0.7. Sonnet 5.6 read, judged and matched, and Opus 5.6 drafted the criteria, both at medium effort.

## To split off first

`basstler` commands ending with their message and status instead of a traceback (`packages/basstler/src/basstler/__main__.py`) has nothing to do with the judge.
