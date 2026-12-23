# Step 2: how often is something rebuilt that already existed?

**Answer: in 8 of 50 merged pull requests that add functions (16%, 95% interval 8 to 28%). It is mostly a few lines, seldom a whole function.** The 50 were found by drawing 260 merged pull requests at random; the rest add no new function of five lines or more, so of *all* merged pull requests it is about 3% (8 of 260, assuming none in the others, which were not judged).

In at most 3 of the 50 (6%, interval 2 to 16%) the existing code was in another file and nothing shows the author knew it: icalendar-1472, packaging-1267 and, weakly, basstler-413. Only there could a better way of *asking* have helped. In the other 5 it was in the same file or class, or the author had just replaced it. (Corrected after the independent check in `../judge/REPORT.md`: sqlfluff-9606 was counted here first, but it copies a method of its own class. That check finds 4 of the 8 solid, 1 partial and 3 weak or misplaced.)

## How it was counted

1. `scripts/sample_pull_requests.py` drew merged pull requests at random (seed 20261223) from five public Python projects: basstler (written with agents), pypdf, icalendar, packaging and sqlfluff, ten each.
2. A judge agent read each project as it was before the pull request and named existing code the new functions repeat. A second agent tried to refute each claim. The whole was done twice, the second time with a larger judge model.
3. The author of this report read every claim that survived. One was dropped: in icalendar-1450 the old method calls the new one afterwards, so nothing was duplicated.

`make_findings.py` recomputes the numbers from `judgements*/`, `refutations*/` and the hand check it contains.

## What a developer would have had to ask

All ten questions are about **purpose**, none about a name, and seven of ten hang on a **condition**: "a separator *not inside quotes*", "an address *ignoring case and mailto:*", "a missing branch *apart from an unreadable remote*". A type alone would not have found them: text to number, or item list to item list, fits many functions.

## Limits

- Each pass found 7 and 6 of the 8; five were found by both. That overlap suggests few were missed, but both passes may be blind to the same thing.
- The judges could read files outside their folder. One refuter read a later version of icalendar this way (disclosed in its reason). The counted runs of step 3 are confined.
- "Rebuilt" is a judgement. For five of the eight, only a block inside a new function repeats existing code.
- The sample leans on small additions: draws with more than 60 changed files were skipped.
