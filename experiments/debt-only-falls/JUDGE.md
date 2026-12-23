# Debt may only fall: what an independent judge found

The judge did not build the experiment. It read the code at `c1556343d` and measured with its own
scripts on 23 December 2026.

**Verdict: dropping it as a gate for new rules is right. The report overlooks a smaller option.**

| Claim | Judge |
| --- | --- |
| Protocol first, tool frozen before the held-out pull requests | Holds. Only four docstrings changed after the freeze. |
| The verdicts per pull request | Hold. Recomputed for 20 of the 51, all the same. |
| 14 additions from new rules, 3 worth fixing | Holds. The judge read them before the answers. Counting all 7 that break the rule as written gives 50%, still under 70%. |
| Failed wrongly: 3 of 51, limit 5% | Holds with a correction: narrowly missed, and it depends on the reading. #513 is clearly wrong. #505 and #544 are wrong by what the rule means, but match the checker's message. Without one of them it would be met. |
| Finds what a pull request adds | Holds with gaps. 20 of 22 planted breaks were found and none of 16 harmless edits was accused. When one `try` is removed and another added, it missed 2 of 4. The report does not say this. |
| The encoding checker reports methods named `open` | Holds, and is worse than said: all 63 reports on main are false. The fix removes 49 and leaves 14. |
| Checkers never run in CI | Holds with a correction. No workflow runs `code-rules check`, but CI does run the check of package boundaries, and a test applies one more checker. |

## The smaller option

Run the gate in CI only for the rules that **already have a checker**. In the held-out pull requests
it fails 10 of 51, with no wrong failure found.

What speaks against believing it yet: the idea came after the numbers were seen, a reader found only 9
of 26 such breaks worth fixing, and #523 would have been failed 49 times wrongly. So the encoding
checker is fixed first, and the gate is then tried on fresh pull requests, only reporting.
