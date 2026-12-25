# Checking your plans

Plans age: what an item waits for lands, a module it names is renamed, a date passes.
`basstler plan-check` compares every plan on your personal-notes branch with the default
branch and GitHub, and prints what no longer fits. It changes no plan.

```bash
basstler plan-check [--as-json] [--reading-list-length <number>]
```

## What it prints

- **Certain.** A field of the plan says so itself. It finds:
  - items whose pull request was closed without merging;
  - items whose `depends_on`, or a blocker that is only a name, points at work that merged,
    closed, is done or deferred, or that no plan holds;
  - plans whose tracking issue is closed.
- **To read.** A text or a title seems to say so, and you decide. It finds:
  - sentences that wait for a pull request, issue or item that has ended, such as
    "Names #7, merged on 2030-06-30. Does this still hold?", and sentences that name an
    item no plan holds any more;
  - texts that name code the default branch does not hold any more;
  - dates that passed while their items are open;
  - items whose title landed as another change, items of one name in two plans, dropped
    items still listed, and open tracking issues without a plan.
- **To compare.** Items beside the landed change most like them. Whether the change did
  some of the item's work is for a reader to say.
- **Not checked.** What lands in another repository, numbers that may be another
  repository's, such as `owner/repository#5` or "#5 upstream", numbers GitHub does not
  know, and names of code where the item's own branch could not be read.
- **Could not be read.** When git or GitHub did not answer, the report says what is
  missing, and the command ends with a status other than 0.

Each finding quotes the plan and gives the address of what it was compared with. The first
line counts the certain ones and the ones to read apart.

It reads each plan's description, waves, tracks, items and roadmap. It does not judge
whether a text still describes the code correctly, only the faults above. To see what an
item's own branch holds, it fetches that branch from GitHub without moving any of your
branches.

### What it does not recognise

- **Dates.** It reads `2030-06-20`, `June 20`, `Jun 20`, `June 20, 2030`, `20 June` and
  ranges such as `Jun 2-20`. It does not read `June 20th`, `Sept 20`, `20.06.2030`,
  `2030-06` or "the end of June".
- **Items and branches.** In a sentence, a name without a hyphen or a plan's id before it,
  such as `rolls`, is taken for a plain word.

## Saying no to a report

Each finding, and each item to compare, has a fingerprint in brackets. A report you do not
want again is dismissed by it:

```bash
basstler plan-check dismiss <fingerprint> [<fingerprint>...]
```

It stays away until the text it quotes, or what that was compared with, changes. The
dismissals are saved on your personal-notes branch. A fingerprint of no current report is
refused, and nothing is saved.
