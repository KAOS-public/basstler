# Checking your plans

Plans age: what an item waits for lands, a module it names is renamed, a date passes.
`basstler plan-check` compares every plan on your personal-notes branch with the default
branch and GitHub, and prints what no longer fits. It changes no plan;
[`basstler plan-check fix`](#corrections-that-need-no-ones-word) corrects what has one
right correction.

```bash
basstler plan-check [--all] [--as-json] [--reading-list-length <number>]
```

## What it prints

- **Certain.** A field of the plan says so itself. It finds:
  - items whose pull request was closed without merging;
  - items whose `depends_on`, or a blocker that is only a name, points at work that merged,
    closed, is done or deferred, or that no plan holds. A blocker that several items, or
    only a merged branch, have as their name is to read;
  - items whose `waits_for` or `folded_into` points at such work, and a `due` day that
    passed while its items are open;
  - tracking issues that are closed, each with every plan that records it and has open
    items.
- **To read.** A text or a title seems to say so, and you decide. It finds:
  - sentences that wait for a pull request, issue or item that has ended, such as
    "Names #7, merged on 2030-06-30. Does this still hold?", and sentences that name an
    item no plan holds any more;
  - texts that name code the default branch does not hold any more;
  - dates that passed while their items are open;
  - items whose title landed as another change, items of one name in two plans, dropped
    items still listed, and open tracking issues without a plan.
- **Counted.** Sentences that name ended work without a word that says they wait for it,
  such as "As #7 shows". `--all` lists them, and `--as-json` always holds them.
- **To compare.** Items beside the landed change most like them. Whether the change did
  some of the item's work is for a reader to say.
- **Not checked.** What lands in another repository, numbers that may be another
  repository's, such as `owner/repository#5` or "#5 upstream", numbers GitHub does not
  know, names in a sentence that says another person's notes hold them ("in cook's
  notes"), and names of code where the item's own branch could not be read. A plan with an
  item without a title or with an unknown status is not checked either, and the others
  are.
- **Could not be read.** When git or GitHub did not answer, the report says what is
  missing, and the command ends with a status other than 0.

Each finding quotes the plan and gives the address of what it was compared with. The first
line counts the certain ones and the ones to read apart.

It reads each plan's description, waves, tracks, items and roadmap. It does not judge
whether a text still describes the code correctly, only the faults above. To see what an
item's own branch holds, it fetches that branch from GitHub without moving any of your
branches. Such copies lie under `refs/basstler/remote-branches/`; a run removes those of
branches the plans recorded once and do not any more.

### What it does not recognise

- **Dates.** It reads `2030-06-20`, `June 20`, `Jun 20`, `June 20, 2030`, `20 June` and
  ranges such as `Jun 2-20`. It does not read `June 20th`, `Sept 20`, `20.06.2030`,
  `2030-06` or "the end of June".
- **Items and branches.** In a sentence, a name without a hyphen or a plan's id before it,
  such as `rolls`, is taken for a plain word.
- **Broken YAML.** A `plan.yaml` that is no YAML ends the check with an error naming the
  file and the line.

## Corrections that need no one's word

```bash
basstler plan-check fix [--write]
```

Without `--write` it is a dry run: it prints the message and the change of every commit,
and every issue it would open or close, and makes none. It corrects only what a field of a
plan, or an issue's own past, says:

- An entry of `waits_for` is taken out once it landed: its pull request merged into the
  default branch and was not reverted, or its item is done. What was closed, deferred or
  merged into another branch keeps the item waiting and is reported instead.
- An item with `folded_into` leaves the plan once that item landed.
- The tracking issue of a plan with open items is opened again where a commit closed it.
  One a person closed is reported.
- The tracking issue of a plan is closed once a save removed the plan, unless someone
  closed or opened the issue before.

No sentence is read for it and no note's words change. Items whose own pull request merged
leave their plan at each session start and save already. Where the history, the pull
requests or the open issues could not be read, nothing is corrected. Each plan is one
commit on your personal-notes branch, whose message says why; `git revert <commit>` there
takes it back.

## Saying no to a report

Each finding, and each item to compare, has a fingerprint in brackets. A report you do not
want again is dismissed by it:

```bash
basstler plan-check dismiss <fingerprint> [<fingerprint>...]
```

It stays away until the text it quotes, what that was compared with, or how that ended
changes. The
dismissals are saved on your personal-notes branch. A fingerprint of no current report is
refused, and nothing is saved.
