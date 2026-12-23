# Asked and there

**Most things called done are there. A few are not, and one stops real work today.** On a fork
that uses the upstream-reviews Action (the job that copies the upstream project's checks and
comments to your pull request), every stack pass in a cloud session crashes, and so does
`/upstream-reviews` everywhere, in every release from 7.0.0 to 7.0.20. A stack pass brings pull
requests that build on each other up to date; every kickoff starts with one.

## Problem and idea

> always we find things that we want ... that aren't there

A plan calls an item *done* when its pull request merged; nobody looks whether it can be used. So 60
of the 143 done items were drawn at random, their promises written down, and each was used on
`main` as its user would. Thirty items settled the method, thirty were counted.

## How to look at it

Open `there.html`: first what is called done and is not there, with the line that shows it; then
what is there, with one line to try it. Of the two drafts in `sketches/`, the list that starts
with what is missing was kept: the table by subject hides the missing things between the working
ones and breaks into narrow columns on a phone.

`python measure.py` prints the numbers; `data/tries.yaml` holds each call and what it showed.

## Result

| Claim, committed before the first try | Found | |
|---|---|---|
| (a) At least 15% of the counted half does not hold | 5 of 29, 17%; the true share lies between 8% and 35% | confirmed, narrowly |
| (b) A second reader agrees in 17 of 20 cases | not run yet; the question is written | open |
| (c) At most four causes explain 70% of the failures | 4 of 5 | confirmed, on five cases |

Do not lean on (a). The first half had 2 of 28; both together 7 of 57, 12%. Two of the five are
arguable (37 called itself a first step, 52 was changed on purpose); without them (a) is open.

- **Why they failed:** later code broke it and no check noticed (3); cut while building and never
  taken up again (3); built narrower than its words (1).
- **Simple rivals:** suspecting items without a test that runs a command finds 2 of the 5 and names
  17 of 24 sound items wrongly. Suspecting those older than a month finds 3 and names 15 wrongly.
  Trusting the word finds none. A fresh agent given only the titles is not run yet.
- **Issues 446, 447, 448, 452, 463, 475:** none is there. 446 is built and 463 partly; they wait in
  open pull requests #455 to #462 and #464 to #473.

## What is broken

`data/findings.yaml` has a check that fails today for each, and what open pull requests change.

1. **The crash:** `time.sleep(seconds=...)` in `upstream_reviews/action/read.py:122` and
   `upstream_reviews/mirror/refresh.py:214`; Python's `sleep` takes no named value. The tests pass
   because their stand-in for `time` takes one. No open pull request fixes it.
2. A plan file with unindented lists can end a save in a long error that blames the file.
3. `code-rules check` and `fix` pass over a variable that holds a path.
4. One commit whose checks stay unreadable stops the whole plan site build.
5. Two texts describe what was before: `plan_site.publication --help` and the setup check's line on
   the upstream-reviews Action.
6. A stack pass, saving a plan, publishing the site and reading upstream reviews are not in `basstler`.
7. Inside only: eight hook scripts handle the notes branch in bash, and the count of Actions runs
   reads GitHub's answer by hand.

## What it does not do

One person wrote promises and verdicts. Commands ran against a stand-in for GitHub. Three of the 60
were not decided: 6 needs Windows, 56 a repository that could not be read, 20 was taken back. Of
27, 29 and 51 only the skill's text was read, of 45 in part. The goals of finished plans and the
other 83 done items were not tried. The page shows one day; nothing keeps it true yet.

## Recommendation: split and land

1. **Now, a patch:** the crash. Two lines, and a test that calls the real `sleep` for no time.
2. Three more patches: findings 2, 3 and 5.
3. A minor release: the four commands of finding 6.
4. Review #455 to #462 and #464 to #473; they hold things you asked for.

**Proposal, not built: "how to try it".** Each item carries one line, a command and what one
should see, written when it is planned and shown on its card once done. One command runs the lines
on `main` and names those that no longer hold. Six of the seven failures fit such a line, but the
crash shows only on a test fork that has the Action. Before building it, run the two open checks:
if the fresh agent finds 80% of the failures with no more wrong names, the line is not needed.
