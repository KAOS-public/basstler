# State

- Done: protocol; way A (`packages/rules/src/basstler/code_learning`), frozen at `e984c84a4`
  before it met the two trees; way B's words, frozen at `3db4ef134`, and its 31 rules under
  `learned/B`; the commands `basstler code-rules learn` and `basstler code-rules places`.
- A later version of A (from `eff105de2`) fixes five faults that real files showed; it decides
  nothing in part one, which runs the frozen one.
- Running: `harness/places.py` for every rule on both trees, then `harness/compare.py`;
  `harness/mine.py` for part two.
- Next: applying each deciding rule and running the suite (success 2), the blind readers
  (success 3), the report and the page.
