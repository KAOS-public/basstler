# Choosing an item's difficulty

The skill that creates an item sets its `difficulty` from how hard the task is:

- `mechanical` - well-specified edits that follow a pattern already in the code.
- `routine` - an ordinary feature or fix whose design the item's `notes` already settle.
- `intricate` - a settled design that is hard to carry out: it spans several modules, or
  many cases that interact.
- `design` - the item must decide how something is built.
- `open-ended` - the item must first find out what to build.

A *model scale* turns the difficulty into the model and effort to work the item with, and
the plan site shows it on the item's action buttons:

| difficulty | `standard` | `max` |
| --- | --- | --- |
| `mechanical` | Haiku, medium effort | Sonnet, medium effort |
| `routine` | Sonnet, medium effort | Opus, medium effort |
| `intricate` | Sonnet, high effort | Opus, high effort |
| `design` | Opus, medium effort | Opus, xhigh effort |
| `open-ended` | Opus, high effort | Fable, medium effort |

The scale is each person's own, and `standard` is in force until they pick another:
`basstler model-scale show` prints yours with what it chooses, and `basstler model-scale set
max` picks the scale meant for a Claude Max subscription, which runs only `open-ended`
items on Fable, at medium effort. Your pick is the file
`_model-scale/<your GitHub login>.yaml` beside the plans on your notes branch, so people
sharing the branch on different subscriptions do not overwrite each other. A branch's
`_model-scale.yaml` is the default for people who picked none; `set` also writes it when
you own the notes repository, or when GitHub does not name you. A plan page preselects the
choice of the scale of the person who built the site, else the branch default, and lists
every other scale's, so a reader on another subscription picks theirs.

Every new item carries a difficulty: `save-plan.sh` refuses an item the saved plan does not
hold yet unless it has one, `item_bootstrap record` refuses a new item without
`--difficulty`, and `/plan-create` and `/add-plan-item` set it from the task. Nothing fills
in a default for an item that has none. Session start names the branch's plan's items that
have none, or whose rewritten note left the difficulty or kind stale (the `recommended
models` line): judge each and set it with `item_bootstrap update --difficulty`.

An item saved before items had a difficulty holds a `recommended_model` instead, which
still reads as the difficulty that model stood for: `haiku` as `mechanical`, `sonnet` as
`routine`, `opus` as `design`. Judging it again on the five levels and setting its
`difficulty` replaces that reading.

## Stale judgements

`difficulty` and `kind` are judged from what an item is. `item_bootstrap update --notes`
replaces the note, which can change what the item is, so it lists both under the item's
`stale_judgements`; a field set in the same call, or by a later `update --difficulty` or
`--kind`, leaves the list, and the key goes once it is empty. `--append-notes` marks
nothing.
