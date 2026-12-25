# Checking your plans

Plans age: what an item waits for lands, a module it names is renamed, a date passes.
`basstler plan-check` compares every plan on your personal-notes branch with the default
branch and GitHub, and prints what no longer fits. It changes no plan.

```bash
basstler plan-check [--as-json] [--reading-list-length <number>]
```

## What it prints

- **Findings.** Each names the part of the plan, quotes it, gives the address of what it
  was compared with, and proposes what to do. *Exact* means that what was read says so
  itself; *likely* means that you decide. It finds:
  - items whose pull request was closed without merging, whose title landed as another
    change, or that were folded into work that landed;
  - texts that wait for something that landed, and texts that name code or an item that is
    gone;
  - dates that passed while their items are open;
  - items of one name in two plans, and dropped items still listed;
  - plans whose tracking issue is closed, and open tracking issues without a plan.
- **To read.** Items beside the landed change most like them. Whether the change did some
  of the item's work is for a reader to say.
- **Not checked.** What lands in another repository, and numbers that may be another
  repository's, such as `owner/repository#5`.
- **Could not be read.** When git or GitHub did not answer, the report says what is
  missing, and the command ends with a status other than 0.

It reads each plan's description, waves, tracks, items and roadmap. It does not judge
whether a text still describes the code correctly, only the faults above.

## Saying no to a report

Each finding, and each item to read, has a fingerprint in brackets. A report you do not
want again is dismissed by it:

```bash
basstler plan-check dismiss <fingerprint> [<fingerprint>...]
```

It stays away until its evidence changes. The dismissals are saved on your personal-notes
branch. A fingerprint of no current report is refused, and nothing is saved.
