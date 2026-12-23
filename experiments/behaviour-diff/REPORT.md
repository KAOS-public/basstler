# Behaviour diff: what changed code now does

## The problem

A diff shows how the text of a function changed. A reviewer wants to know what the function
now does differently, and for which inputs. Today they work it out in their head, or trust the
tests, which say nothing about a change that no test checks.

## The idea

Run the same real calls against each changed function before and after the pull request, and
show what came out: this input, result before, result after; or "same on 14 calls"; or "no
call to compare". No language model decides anything.

The calls come from three places:

- **A, both runs**: the same tests run on both commits, and every call of a changed function
  is recorded and matched with its twin on the other side.
- **B, replay**: a recorded call is made again by itself, outside its test, on both versions.
- **C, made-up inputs**: inputs close to the recorded ones. Calls that would write a file or
  start a program are refused in B and C.

**Noise** is what differs although nothing changed, such as a time. Each commit is run twice.
What differs between two runs of the *same* commit is hidden. Folder names of the run and
memory addresses are taken out first.

## How to try it

    basstler behaviour-diff 525

In a checkout of basstler, with this branch installed. It writes one page and one JSON file.

## What was measured

Built and tuned on pull requests #498 to #520 only. Measured on #521 to #560: @@PRS@@ merged pull
requests, @@WITH@@ of which change a function, @@N1@@ functions in all. The ranges are 95% intervals:
the true share is very likely inside.

| Fixed beforehand | Result | |
| --- | --- | --- |
| 1. The page says something (a difference, or the same on 3 calls or more) for at least 50% of the changed functions | @@M1@@ | @@V1@@ |
| 2. At least 80% of 60 or more planted changes are shown | @@M2@@ | @@V2@@ |
| 3. At most 5% of the functions edited without effect show a difference | @@M3@@ | @@V3@@ |
| 4. Under 10 minutes for each pull request | @@M4@@ | @@V4@@ |

@@DETAILS@@
