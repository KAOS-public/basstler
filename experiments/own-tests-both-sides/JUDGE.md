# Own tests on both sides: what an independent judge found

**Verdict: "do not land it" holds, for one solid reason: the page tells a careful reader too little that is new.
"Misleads on half" is too harsh. Whether the page *shortens* a review was never measured.**

*Base* and *head* are the code before and after a pull request. The *side list* is the page's list "changed functions
none of these tests ran". Brackets are 95% intervals.

| Claim | Finding |
| --- | --- |
| Protocol kept | Holds: goals and sample unchanged, tool frozen before any held-out page was stored, the crash repair told. |
| Numbers of Plain | Hold, counted with my own script. |
| Numbers of Values | **Cannot be checked**: its pages, reader answers and 20 checked values are not in the branch. |
| Same result again | I ran the tool on 5 pull requests. Four gave every label again. **#671 changed 20 of 81**, all to "Not known": the time limit cut it elsewhere. |
| Labels are right | 8 more lines with plain pytest in clean checkouts, 5 of them Different: all right. |
| Useful 12% | Holds. Even counting confirmed useful claims on pages that also misled: 7 of 32, 22% (11% to 39%), under the goal of 40%. |
| Misleading 53% | **Too harsh.** 5 of the 17 are true words read strictly (#478, #614, #644, #434, #687). Firm: 12 of 32, 38% (23% to 55%). With the defects repaired 3 remain, 9% (3% to 24%), where the report says 8. Still over the goal of 5%. |
| Side list wrong because child processes are not followed | **Partly.** The tool follows them, but loses them when a test replaces `PYTHONPATH` (#597, #678, #684) or runs a *copy* of the project (#411, #418). |

I labelled 8 pages beside their diffs before reading the readers' answers, but after the report, so not blind: 2 useful
(#439, #614), 2 misleading (#418, #633; #633 only after the checker's proof), 4 nothing new. The builder counts 5 as misleading.

## What the report missed

- **The reader test does not test the purpose.** Each reader first studied the whole diff and wrote up to 12 points; only
  then could the page be "new". Nobody tried to read less, and no time was taken.
- **The counting leans one way.** "Misleading" needs one of two readers, "useful" needs both, and a page that is both
  counts as misleading. This was fixed before the reading, but the report does not say it.
- **"Two runs disagree" stands on 245 of 1,222 lines (20%)**, 239 of them on the six pull requests that hit the time limit.
- The child process fault was known: the report of `claims-from-runs`, where this code comes from, names it.

## The side list with an ordinary coverage tool (a small look, not a proof)

I ran the own tests of 13 pull requests on the head with coverage.py, following child processes and copies. Of 62 listed
functions 41 were right, 7 false, and 14 have no body to run (abstract methods). None was missing.

For the five wrong pages the right list has 0 (#411), 3 (#418), 7 (#597), 1 (#678) and 3 (#684) functions. I call it useful
on two, #418 and #597. It took 12 to 244 seconds, and about 7 to install. But "not run by these tests" is not "untested": on
six pull requests, older tests of the same packages run 13 of the 22 functions, all five of #439 among them.
Nothing on main gives this list: `basstler.affected_tests` knows files, not functions.

## Recommendation

Best supported: *a before-and-after page of the own tests adds little for someone who has read the diff*. Drop it and
split nothing off. If one more measurement is made: the side list alone, without abstract methods and marking what older
tests run, shown to fresh readers on the 19 pull requests I did not run, with a goal set first. That needs one short script
and no product code. I guess one in five would be useful, so it is not urgent.

## Not checked

Values; the tool again on the other 27; the builder's 77 hand-checked lines, beyond counting them; whether tests of
`packages/basstler` run the listed functions; people as readers. My labels are those of one language model.
