# Asked and there: is what was called done usable today?

Written on 23 December 2026, before any item was tried.

## The problem

> always we find things that we want ... that aren't there

basstler's plans call an item *done* when its pull request merged. Nobody checked whether what
the item promised can be used on `main` today. It may be missing, half there, broken since,
hidden behind a setting nobody knows, or out of reach of the place a user looks.

## What was read before writing this

Only the plans' history, the list of merged pull requests, the titles of the drawn items,
the six issues and the top-level `basstler --help`. No item was tried.

A finished item leaves its plan at the next save, so today's plans name none. `draw_sample.py`
reads every plan saved on the public notes branch up to `873e49685` and keeps an item when the
pull request it names (same number and branch) is merged, or when a person marked it done.
The repository moved between owners; its earlier names are the same repository. That gives
**143 done items**, not hundreds. 15 items of other repositories are left out.

**The sample.** 60 of the 143, drawn with seed 20261223: cases 1 to 30 settle the method
(the *method half*), cases 31 to 60 are counted once with that method (the *count half*).

## How an item is tried

1. The promise of all 60 is written as one sentence, from the item's saved title and notes
   only, and committed before the first try.
2. It is done as a user would on `main` at `1fe7a39d6`, in a scratch checkout with scratch
   repositories; the call and its output are recorded. Merged code, a passing test or reading
   the source is no proof that it works. Nothing is written to GitHub, the notes or the site.
3. One verdict:
   - **works**: the promise holds, also when a successor under another name does it and the
     place a user looks leads there;
   - **in part**: a named part of the promise is missing, wrong or cannot be found from the
     help, the documents or the skill;
   - **not there**: the main thing promised does not happen;
   - **taken back**: a later decision removed it on purpose. Counted apart;
   - **cannot be tried here**: it needs a write to GitHub, Windows, a live cloud session or a
     credential. The part that can be tried is tried; it says what was not.
4. An item that changes only the code's inside promises the developer something. It is tried
   by the shortest command that shows the promised state, and marked *inside*.

## Hypotheses

The *failure share* is (in part + not there) / (all cases - taken back - cannot be tried).

| | Claim | Confirmed when | Refuted when |
|---|---|---|---|
| a | Many done items do not hold | failure share of the count half is at least 15% | below 5%: the status can be trusted, and that is the result |
| b | The verdicts do not depend on who tries | a fresh reader with the item and `main`, without the verdict, agrees on holds or does not hold in at least 17 of 20 cases | fewer than 17 |
| c | Few causes explain most failures | the causes named on the method half, at most four, cover at least 70% of the count half's failures | less |

Between 5% and 15%, (a) is open: the findings are reported and no command is built.
With 30 cases the count is rough: 5 of 30 means between about 6% and 35% (95% interval).
Every share is reported with its interval.

The 20 cases of (b): every failure of both halves up to 10, the rest drawn at random from the
cases that hold, in random order.

## The simplest rivals

Each is asked how many of the failures it finds, and how many sound items it names wrongly.

1. **Trust the status.** Finds none by definition.
2. **"A test calls the command line."** An item is fine when its pull request added a test that
   runs a command as a user would; the others are suspect. The text pattern that decides this
   is settled on the method half.
3. **"Older than a month."** Merged before 23 November 2026 is suspect.
4. **One fresh agent**, given `main` and the 60 titles and asked which do not hold.

## What is built, and only when

- **Always:** a page answering "what did I ask for, and can I use it now?", and each missing
  thing as a finding with a check that fails today, looked up in the open pull requests first.
- **Only when (a) is confirmed, and no rival finds at least 80% of the failures with at most as
  many wrong names:** an item carries one line, a call and what one should see, and a command
  runs those lines on `main`. It succeeds when it reports every failure of the count half whose
  promise can be written as such a line, and no item that holds.

The page succeeds when a reader who has not seen this work says within one look which things
called done are not there and how to try one that is (three questions, all right).

## Reported without a threshold

- Issues 446, 447, 448, 452, 463 and 475: of the things each asks for, how many are there.
- The goals of the plans that finished and were removed, tried in the same way.

## What would make the numbers wrong

- One person writes the promises and the verdicts; (b) is the check on that.
- A promise tried in a scratch repository can still fail against the real GitHub.
- Items a plan never named are not in the 143.

## Notes added later

**23 December 2026, after the method half, before the count half is counted.**

- Of cases 1 to 30, 26 work, 2 hold in part (21, 28), 1 was taken back (20) and 1 needs Windows (6).
- The causes for (c), named with only those two failures and three smaller leftovers to go by:
  1. *left over*: cut from the item while it was being built, and never taken up again;
  2. *nothing keeps it*: no check fails when later code breaks it;
  3. *outdated words*: a help text, message or document still describes what was before;
  4. *no way in*: it is there, but the place a user looks does not lead there. This one was
     not met yet; it is a guess.
- Rival 2's pattern: the pull request adds, in a test file, a line matching
  `\bmain\(|sys\.executable|"sh", "-c"|"-m",`. An item without a pull request is suspect.
- Cases 44, 49 and 52 of the count half were tried by chance with the method half, on pages
  and passes they share. The method did not change after that.
- How a try is carried out: basstler from `main` in an empty home folder, with scratch
  repositories behind a stand-in for GitHub that answers its addresses and serves git, so the
  real commands run and nothing leaves the machine.
- A smaller fault met on the way, outside the promise, is a *finding*, not a failure.

**23 December 2026, after the count half was counted.**

- Of cases 31 to 60, 24 work, 4 hold in part (33, 37, 42, 52), 1 is not there (40) and 1 could
  not be tried (56). That is 5 of 29, 17% (95% interval: 8% to 35%), so (a) is confirmed by the
  letter, one failure above the line.
- Two of the five are arguable. 37 called itself the first of several steps; 52 was changed on
  purpose inside its own pull request. Without either, the share is 3 of 27, 11%, and (a) is open.
- Cases 33 and 40 fail by one and the same fault.
- One failure (42) has a cause not named before, *narrower than its words*. The four named
  causes cover 4 of 5.
- `measure.py` computes the numbers; `data/numbers.txt` holds what it printed.
- The command (a) would allow is left as a proposal in the report.

**23 December 2026, after a second reader, a titles-only rival, a page reader and a judge.**

- The promises above were read from title and notes, but three verdicts went against the notes:
  21 (a first slice that does not list the file), 28 (narrowed, the rest left to later items)
  and 37 ("no bash changes"). They hold. 52 was changed on purpose inside its own pull request
  and is *taken back*. `data/promises.yaml` shows the deciding words. 5 holds, but what was
  recorded about its links was wrong. 54 is being looked at again and not counted.
- **(a) is open:** 3 of 27 counted, 11% (4% to 28%); both halves 3 of 55, 5% (2% to 15%). 33 and
  40 are one fault, so there are two distinct ones.
- **(b) is refuted, by one:** the second reader agreed in 16 of 20 cases, 17 were needed. This
  is not counted again after the corrections. A verdict depends on how its promise is read, so
  every share here is soft.
- **(c) is not decided:** two faults, one cause each, and none left in the half that named the
  causes. The "4 of 5" of the note above rested on verdicts corrected here.
- **Rival 4** named 20, 21, 25, 28 and 60: 2 of the 7 failures first recorded, 2 sound items
  wrongly, and not the crash. Of the 3 failures left it found none.
- The page reader answered all three questions right; what was unclear is in `data/readers.yaml`
  and was changed on the page.
- As (a) is open, no command is built.
