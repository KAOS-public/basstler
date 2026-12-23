# A fixer learned from one example: what an independent judge found

The judge did not build the experiment. It read the code at `dfeacaa16`, counted the main table again and
tried the learner on six corrections of its own, on 23 December 2026.

**Verdict: the measurements can be repeated. "Split and land" is not right yet.** In the report, A is the
program that learns by comparing two versions, and B is the language model that writes the rule.

| Claim | Judge |
| --- | --- |
| Protocol, then freeze, then measurement | Holds, by the times GitHub received the commits. |
| Goal 1: 5 of 6 hand-written fixers matched | Holds, but it counts either way of learning. **Alone, A matches 2 of 6 and fails; B matches 4 of 6 and passes.** |
| B saw only the examples | Rests on the code that ran it. The prompts and raw answers were not kept. |
| Goal 2 refuted: a rule can break tests and say nothing | Holds, from the stored results. |
| The mistake in the file address fixer on main | Holds, reproduced. It does harm only when `fix` is run on `packages/hub/tests/plan_site/test_plans_checkout.py`. |
| Goal 3: five new rules accepted | By the letter only. It is one rule, from one commit. |

## What the report missed

**The only two places outside the tests are both wrong.** `"--quiet"` is an option of `systemd-run` in
`user_service.py`, and of `ruff` in `scripts/format_docstrings.py`, not of git. The readers' sample held
neither. Of 15 other places, 14 are git calls in tests: harmless, but cosmetic.

## Six new corrections, given to A

| Correction | What A learned |
| --- | --- |
| A `git init` call | Right, 2 places. |
| The text `"origin"` | Partly right: 65 places in tests are plausible, 20 in the packages would import test code. |
| `returncode == 0` | Wrong: every `0` in 851 places, even `items[0]`. |
| Leaving out `.keys()` | Wrong: all 5 places would raise an error. |
| `split("\n")` | The run stops with an error on `manifest_text.py`. |
| `mkdir` | Wrong: 35 places nobody wanted. |

A's own check said nothing about four of these.

## Smaller forms

1. Repair the file address fixer on main now.
2. If git's options matter, write one rule by hand that looks at git calls only.
3. Try B, with the form its rules have and the page that shows each place, on future pull requests.
4. Do not land A's learner. The packages hold about 4,100 lines of it, and about 700 lines of tests and
   samples; nothing shows yet that a rule helps a later pull request.

**Not checked:** the test runs behind goal 2, B's runs themselves, and the full test suite.
