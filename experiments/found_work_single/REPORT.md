# One agent in one go, told what the loop knew: report

2026-12-25. What was claimed is in [HYPOTHESIS.md](HYPOTHESIS.md), pushed before the agent was
started; the raw data is in `data/`; the changes are on `experiment/found-work-single-changes`.

**In short:** three of the four numbers hold, **one is missed: worth is 1.95, claimed was at least 2.2**.
All 10 changes are new, all 5 read closely are fit to land, at 134,000 tokens each, less than a
third of the loop's price. By the rule written down before, this is **not** a standing way of
working yet. It is also far from what would drop it.

**Added the same day, after the report:** three of the five changes not read closely then have now been
read closely, and **all three were not fit**. Saves at the same moment (`97db408d`) could silently overwrite
another session's settings; the plan site check (`f86f8e0c`) hid a build that hangs until its time
limit; the install error (`b215ca1b`) dropped the real cause. So 5 of 8 were fit, not 5 of 5. These
readers had a stricter text: look for what somebody can lose, and run it. Number N3 still holds
as it was written, but it says less than it seems to: do not land a change of this kind on a FIT
from the milder text alone. The three are being repaired on branches of their own.

## Results against the numbers

| | claimed | result | |
|---|---|---|---|
| N1: not new | at most 1 | **0 of 10**; could not check: 0 | holds |
| N2: mean worth, 0 to 3 | at least 2.2 | **1.95** | **missed** |
| N3: fit after a close read | at least 3 of 5 | **5 of 5** | holds |
| N4: tokens for each new change | at most 200,000 | **134,000** (143,000 with its last search) | holds |

The whole number: 1,344,486 tokens and 63 minutes up to the last change, 1,433,480 with the search
after it that found nothing.

| | this run | loop | old single agent |
|---|---|---|---|
| changes | 10 | 11 | 11 |
| new | 10 | 11 | 6 |
| both quick readers would merge | 10 | 10 | 11 |
| mean worth, then | - | 2.27 | 1.73 (new ones 1.50) |
| mean worth, today's readers | 1.95 | 2.23 | not read again |
| tokens for each new change | 134,000 | 472,000 | 135,000 |
| tokens for each new change both would merge | 134,000 | 519,000 | 135,000 |

- **The miss is real, not a stricter reader**: the same readers gave the loop's old changes, mixed in
  unmarked, 2.23, about what they got before.
- **Where the worth is missing**: only one change got a 3; the loop has two that both readers gave a 3
  and one that one of them did. The three missing capabilities average 1.67, the seven bugs 2.07:
  asking for a capability every third time cost worth, but without them the claim fails too.
- **It said "nothing"** after 10 changes, for the first time in these experiments.
- Against the old single agent, waste fell from 5 of 11 to 0 of 10; worth rose only from 1.73 to 1.95.
- **What the agent's price leaves out**: a close read cost 96,000 tokens for each change (five:
  481,000), the quick readers 447,000 for 21 changes. An agent plus a close read of everything is
  about 231,000 for each change, above the 200,000 that was claimed for the agent alone.

## The changes, in order of worth

Equal scores are ordered by the session that led the run. All are new; each applies to main alone.

1. **Save notes and progress even when another session saves at the same moment** (`97db408d`, 3.0,
   not read closely). Whoever runs two sessions at once can have a save refused, and nothing of
   it is kept unless somebody notices and runs it again.
2. **Judge the plan site by a run that ended** (`f86f8e0c`, 2.0, not read closely). Whoever starts a
   session just after a plan save is told the site is broken and to replace a token that works.
3. **Offer a private repository the local plan site first** (`1ac9403c`, 2.0, FIT). Owners of a private
   repository are sent to publish a site that will never show their plans (issue #425, half of it).
4. **Name the error, not the hint after it, when a session start cannot install** (`b215ca1b`, 2.0, not
   read closely). A person whose session runs without basstler reads a hint that does not say why.
5. **Remove a handed-over plan without naming the plans it depends on** (`b7fbd78e`, 2.0, FIT). Whoever
   hands over one of the 30 of 56 plans that depend on another is refused; nobody has met it yet.
6. **Open the local plan site on the port its service serves** (`9e6f60d9`, 2.0, FIT). Whoever installed
   it on another port and types the command it prints gets a page that does not open.
7. **Print what to do next with `basstler recommender next`** (`a0fa7a59`, 2.0, not read closely). A
   person or session in a terminal has to open the site to learn what the ranking says.
8. **Remove the local site's service with `plan-site uninstall-service`** (`5a15aeea`, 2.0, FIT, see
   below). Whoever stops using it has to find the unit, launcher and files by hand.
9. **Stop recommending tracking issues of plans that are gone** (`60bf7f5d`, 1.5, FIT). Readers of the
   ranking are offered 4 issues out of 18 that are no work.
10. **Size a plan item with `--size`** (`51231490`, 1.0, not read closely). Whoever records items edits
    the plan by hand to size them; 80 of 443 open items have none.

The new tests of the five not read closely fail without the change and pass with it. For `a0fa7a59`
the whole file does not load without it, and 16 browser tests could not run here. One
session-start test fails here with and without `b215ca1b`, and on main.

## What it does not show

- **One run, 10 changes, 5 read closely.** 0 of 10 not new allows a true share of up to about 30%; 5
  of 5 fit allows a true share as low as about half.
- **5 of 5 is not proven better than the loop's 2 of 5.** Other readers with another text read those.
  No change known to be unfit was among today's five, so whether these readers would have
  caught one is not known. `5a15aeea` shows the edge: its reader found that no test notices when the
  Windows server is not stopped, and that one sentence is not so on Windows, and called both
  remarks. A stricter reader could say NOT FIT; N3 would hold at 4 of 5.
- **Which part of the prompt helped**: text, record, titles and the branch list were given together. It
  was told to stop at 11, the old one was not; the old one's model and effort are not on record.
- Whether a second run would find as much, and what the owner thinks: all scores are agents'.

## Recommendation

1. **Do not go back to the loop**: at 3.5 times the price it brought 0.28 more worth for each change.
2. **Not a standing way of working yet**: worth was missed, and the rule was written before.
3. **Land the five read closely**, one pull request each, `5a15aeea` after a Windows test that sees the
   server stopped and a corrected sentence. **Read the other five closely first**, `97db408d` before
   all others: it is worth most and changes how four scripts save.
4. **One further run**, when main has moved on, with one thing changed: no quota for missing
   capabilities, and before each commit the agent says who loses work or gets a wrong answer,
   leaving out what only saves an edit by hand. It counts only if worth reaches 2.2 with the other
   three numbers held, with one change known to be unfit put among those read closely.

Refused: reading a repository that is not attached (403), by the agent and by a close reader.
