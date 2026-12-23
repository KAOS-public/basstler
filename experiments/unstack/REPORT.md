# Unstack: can the waiting pull requests go to main on their own?

**Recommendation: drop the plan of unstacking the pile. Land a small part of the code.** Almost none of the waiting
pull requests can go to `main` alone. What holds them is not mainly the ones below: it is that `main` moved on, and
the few bottom pull requests no longer apply to it themselves.

## The problem

Of 119 open pull requests, 70 were **stacked** when this was recorded (23 December 2026, 10:37 UTC): each is opened
on the branch of another open one, so it cannot merge first. Nobody knew how many really need what lies below them.

## The idea

Take a stacked pull request's **own change** (what its branch adds to the one below), put it alone on today's `main`,
and ask three questions: does git apply it; does it use a name that `main` lacks; do the project's checks and the
tests of the packages it changes pass, with its own tests failing once the change is taken away (**proven**)?

## How to try it

```
basstler stack stands-alone                         # every stacked pull request, steps 1 and 2 (about 2 minutes)
basstler stack stands-alone --pull-request 603      # one of them
basstler stack stands-alone --prove --page out.html # with checks and tests (about 10 minutes for each that applies)
```

`unstack.html` beside this file is the page for the recorded pull requests. Open it in a browser.

@@PROVEN@@

To look at one, on a new branch of your own (`40e16e1b5` is the `main` they were proven on):

```
git switch -c look-at-602 40e16e1b5 && git apply --index experiments/unstack/changes/602.patch
```

(Take the patch from this branch first: `git show origin/experiment/unstack:experiments/unstack/changes/602.patch`.)

## What was measured, against the numbers committed first

@@TABLE@@
