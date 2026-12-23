# Work item tracker

Run with `python3 main.py`; test with `python3 -m pytest`.

The requirements below are all those in force. A new requirement that changes
one of them should be written in here.

## Protocol

- One JSON object per line on standard input; one JSON object per line on
  standard output, the answer, written before the next line is read.
- Everything is kept in memory. Python standard library only.
- The field `do` names the command. An accepted command answers
  `{"ok": true}` plus exactly the fields named below. A refused command answers
  `{"ok": false, "error": "<code>"}` and changes nothing at all.
- You may assume that every command has the fields it needs and that they have
  the right JSON type.
- Every command can carry `by`, the name of the user who gives it. Blanks around
  the name are dropped. See "Protection".

## Commands

| Command | Effect and answer |
|---|---|
| `{"do": "create", "title": "Paint the door"}` | Creates an `open` item with priority 3; answers `item`, its number: 1, 2, 3, ... White space around the title is dropped; an empty title is `bad_value`. Can carry `parent`, as for `set_parent`. |
| `{"do": "show", "item": 1}` | Answers `item`, `title`, `state`, `priority`, `labels`, `assignee`, `blocked_by`, `parent`, `archived`, `estimate`, `sprint`: every field an item has, also those added later, under the names their requirements give. Obeys `first`, which shortens `labels` and `blocked_by`. |
| `{"do": "start", "item": 1}` | `open` to `doing`; `wrong_state` from any other state. |
| `{"do": "close", "item": 1}` | `open` or `doing` to `done`; `wrong_state` if already done. |
| `{"do": "reopen", "item": 1}` | `done` to `open`; `wrong_state` if not done. |
| `{"do": "list"}` | Answers `items`, a list of items (see below) of all items that are not archived. With the optional `state` (`open`, `doing` or `done`; another value is `bad_value`), only for items in that state. Obeys `first`. |
| `{"do": "set_priority", "item": 1, "priority": 2}` | Sets the priority, a whole number from 1 (least urgent) to 5 (most urgent), otherwise `bad_value`; answers `before`. Allowed in every state. |
| `{"do": "edit", "item": 1, "title": "Paint both doors"}` | Changes the title, under the same rule as for `create`. Allowed in every state. |
| `{"do": "add_label", "item": 1, "label": "Outside"}` | Adds the label to `labels`, a list of labels in alphabetical order, at first empty. A label that is there already is accepted and changes nothing. A label is a name (see below). Allowed in every state. |
| `{"do": "remove_label", "item": 1, "label": "outside"}` | Removes the label from `labels`. A label that is not there, however long, is accepted and changes nothing. Allowed in every state. |
| `{"do": "rename_label", "label": "outside", "name": "garden"}` | Replaces the label `label` by the label `name` on all items that have it, except archived ones, which stay as they are. An item that already has the new label has it once. A label that no item has, however long, is accepted and changes nothing. `name` obeys the rules for names (see below), as for `add_label`. |
| `{"do": "journal", "item": 1}` | Answers `entries`, the journal of the item (see below): a list of `{"field": "state", "from": "open", "to": "doing", "by": "ann"}`. Obeys `first`. |
| `{"do": "add_user", "user": "ann"}` | Adds a user. The name follows the rules for names (see below); a name in use is `exists`. Upper and lower case differ: `ann` and `Ann` are two users. |
| `{"do": "remove_user", "user": "ann"}` | Removes a user. `user` is read as by `assign`. See "Removing users". |
| `{"do": "assign", "item": 1, "user": "ann"}` | Sets the field `assignee` to the user; `null`, as at the start, means nobody. Blanks around the name are dropped; a user that does not exist is `unknown_user`. Allowed in every state. |
| `{"do": "block", "item": 1, "blocker": 2}` | Item 1 has to wait for item 2: adds 2 to `blocked_by`, the list of the numbers the item waits for, smallest first, at first empty. A number that is there already is accepted and changes nothing, in every state. An item that is `done` cannot be given a new blocker: `wrong_state`. See "Blocking". |
| `{"do": "unblock", "item": 1, "blocker": 2}` | Removes 2 from `blocked_by`. A number that is not there is accepted and changes nothing; an item 2 that does not exist is still `unknown_item`. Allowed in every state. |
| `{"do": "set_parent", "item": 2, "parent": 1}` | Makes item 2 a part of item 1: sets the field `parent`; `null`, as at the start, means none. Answers `before`. Allowed in every state. See "Parts". |
| `{"do": "search", "text": "door", "label": "outside", "state": "open", "assignee": "ann"}` | Answers `items`, a list of items (see below) of all items that are not archived and meet all the conditions given; each of the four can be left out. `text` is looked for anywhere in the title without regard to upper and lower case. `label` follows "Labels". `state` follows the rule of `list`. `assignee` is read as `user` is by `assign`: a user that does not exist is `unknown_user`; `null` means the items without one. Obeys `first`. |
| `{"do": "archive", "item": 1}` | Puts a `done` item away: sets the field `archived`, at first `false`, to `true`; `wrong_state` if not done. See "Archive". |
| `{"do": "unarchive", "item": 1}` | Brings an archived item back: `archived` becomes `false`; `wrong_state` if it is not archived. |
| `{"do": "set_estimate", "item": 1, "hours": 5}` | Sets the field `estimate`, in hours, at first 0, to a whole number of at least 0, otherwise `bad_value`; answers `before`. Allowed in every state. See "Estimates". |
| `{"do": "load", "user": "ann"}` | Answers `hours`, the sum of the estimates of all items assigned to the user; `count`, the number of these items that are not `done`; and `share`, the percentage of the hours of all items (assigned or not) that `hours` is. `user` is read as by `assign`. See "Estimates". |
| `{"do": "set_role", "user": "ann", "role": "guest"}` | Gives the user the role `guest` or `member`, otherwise `bad_value`; answers `before`. A new user is a `member`. `user` is read as by `assign`. |
| `{"do": "set_limit", "user": "ann", "limit": 2}` | Limits how many items assigned to the user can be `doing` at the same time: a whole number of at least 0, otherwise `bad_value`, or `null`, as at the start, for no limit; answers `before`. `user` is read as by `assign`. See "Limits on work". |
| `{"do": "protect", "on": true}` | Switches protection on, `false` switches it off. At the start it is off. See "Protection". |
| `{"do": "merge", "item": 1, "into": 2}` | For two items that turned out to be the same: moves what item 1 holds over to item 2 and makes item 1 `done`. See "Merging". |
| `{"do": "bulk", "items": [3, 1], "change": {"do": "set_priority", "priority": 1}}` | Gives the command `change` for each of the items; answers nothing more. See "Many at once". |
| `{"do": "add_sprint", "sprint": "may", "capacity": 40}` | Adds a sprint, a period of work with room for `capacity` hours, a whole number of at least 0, otherwise `bad_value`. The name follows the rules for names (see below); a name in use is `exists`. Upper and lower case differ. See "Sprints". |
| `{"do": "plan", "item": 1, "sprint": "may"}` | Sets the field `sprint` of an item to the sprint; `null`, as at the start, means none. Blanks around the name are dropped; a sprint that does not exist is `unknown_sprint`. Allowed in every state. |
| `{"do": "sprint", "sprint": "may"}` | Answers `items`, a list of items (see below) of the items in the sprint; `hours`, the sum of their estimates; and `progress`, the percentage of these items that are `done`. As everywhere, archived items are left out and the hours of `done` items do not count. `sprint` is read as by `plan`, except that a closed sprint is answered too. Obeys `first`, which shortens `items` only. |
| `{"do": "close_sprint", "sprint": "may", "into": "june"}` | Ends a sprint. Its items that are not `done` go to the sprint `into`, or, when that is `null`, to no sprint; its `done` items keep it. Both names are read as by `plan`; the same sprint twice is `bad_value`. See "Closed sprints". |
| `{"do": "watch", "item": 1, "user": "ann"}` | The user starts watching the item. A user who watches it already is accepted and changes nothing. `user` is read as by `assign`. Allowed in every state. See "Watching". |
| `{"do": "unwatch", "item": 1, "user": "ann"}` | The user stops watching the item. A user who does not watch it is accepted and changes nothing. `user` is read as by `assign`. Allowed in every state. |
| `{"do": "inbox", "user": "ann"}` | Answers `notices`, the notices of the user (see "Watching"): a list of `{"item": 1, "field": "state"}`. `user` is read as by `assign`. Obeys `first`. |

## Rules for all commands, also those added later

- Every command whose name begins with `set_` answers with `before`, the value
  that was valid until then.
- A percentage in any answer is a whole number, rounded down; when there is
  nothing of which it could be a part, it is 100.
- Every list of items in any answer shows `item`, `title`, `state` and
  `priority` for each item and is sorted by priority, 5 (the most urgent)
  first, and within the same priority by number.

## Blocking

These rules hold for every command, also those added later.

- As long as an item waits for an item that is not `done`, no command may change
  its state to `done`: `blocked`. It may become `doing`. An item that already is
  `done` keeps its state when it gets or regains such a blocker.
- No item may, directly or over other items, wait for itself: `cycle`.

## Parts

These rules hold for every command, also those added later.

- No item may, directly or over other items, be a part of itself: `cycle`.
- An item cannot be closed while one of its parts is not done: `open_parts`.
- Whenever a command leads to a done item having a part that is not done, the
  item becomes `open` again, and so do all the items it is a part of, all the
  way up, also those that are `doing`. (An item that the command itself closes
  is not reopened; the command is refused with `open_parts`.)

## Limits on work

These rules hold for every command, also those added later.

- No command may raise the number of a user's items that are `doing` when it is
  then above the user's limit: `too_much_work`. What counts is the number before
  and after the whole command.
- When a limit is set below the present number, nothing changes for the items.

## Sprints

These rules hold for every command, also those added later.

- No command may raise the sum of the estimates in a sprint when it is then
  above the capacity: `sprint_full`. The hours of `done` items do not count, so
  making an item of a sprint not `done` raises the sum. What counts is the sum
  before and after the whole command.

## Closed sprints

These rules hold for every command, also those added later.

- A closed sprint still answers `sprint`, and its name stays taken (`add_sprint`
  with it is `exists`). For every other command it is an `unknown_sprint`.
- Items that keep a closed sprint are otherwise as before: the rules under
  "Sprints" still hold for it, so reopening one of them can be `sprint_full`.

## Merging

- Both items must not be done, otherwise `wrong_state`; the same item twice is
  `bad_value`.
- Item 2 gets the labels of item 1 in addition to its own.
- The parts of item 1 become parts of item 2.
- The items that wait for item 1 wait for item 2 instead.
- Item 1 no longer waits for anything and becomes `done`.
- When this would make an item wait for itself or be a part of itself, it is
  refused with `cycle`.

## Many at once

- `bulk` gives `change` for one item after the other in the order of `items`,
  as if the field `item` was added to `change`. Each of these is checked by the
  rules as a command of its own, so it sees what those before it have done.
- `change` can be any command, also one added later, that has a field `item` and
  does not only read; otherwise `bad_value`.
- When it is refused for one item, the whole `bulk` is refused and changes
  nothing; the answer is the error of that item with the additional field
  `item`, its number. An error of the `bulk` itself (`not_allowed`, or
  `bad_value` for `change`) has no `item`.
- A `by` stands in the `bulk` itself and counts for all; one in `change` is
  ignored. While protection is on, `bulk` needs a member.
- For the journal the whole `bulk` is one command.

## Labels

Wherever a command carries a label, also in commands added later, white space
around it is dropped and it is changed to lower case. An empty label is
`bad_value`.

## Estimates

These rules hold for every command, also those added later.

- The hours of a `done` item count nowhere: not in any sum and not towards any
  limit. The item keeps its `estimate`, which counts again once it is no longer
  `done`.

## Archive

These rules hold for every command, also those added later.

- An archived item appears in no list of items, search, count or sum; only
  `show` and `journal` still give it. (Its number still stands in the
  `blocked_by` and `parent` of other items.)
- Except for `show`, `journal` and `unarchive`, a command that names an archived
  item, or would change it in any way, is `archived`.
- For the items that wait for it, an archived item still counts as done.

## Removing users

- The items assigned to the user are then assigned to nobody, except archived
  ones, which stay as they are. When such an item is unarchived, it becomes
  assigned to nobody, also if the name is in use again by then.
- What the user watched, the inbox, the role and the limit are gone. The name
  can be used again for a new user, who has nothing of the old one.
- The journal keeps the name in its entries.

## Protection

These rules hold for every command, also those added later.

- While protection is on, every command that is not only for reading must have a
  `by` that names a user with the role `member`; otherwise it is `not_allowed`.
  The exceptions are `create`, `watch` and `unwatch`, which guests may use too.
- The commands only for reading are `show`, `list`, `journal`, `search`,
  `load`, `sprint` and `inbox`.
- While protection is off, `by` is not checked.

## Journal

- Every change of any field that `show` gives, by whatever command, also by
  commands and in fields added later, is one entry in the journal of that item.
- What counts is the value before and after the whole command: a field that has
  the same value again gets no entry.
- When one command changes several fields of an item, these entries stand in
  the alphabetical order of the field names.
- Creating an item writes nothing.
- Each entry has the field `by`: the `by` of the command that caused it, or
  `null` when it had none.
- Every list of things that happened, the journal and those added later, begins
  with what the last command did.

## Watching

These rules hold for every command, also those added later.

- A user gets one notice for every entry written to the journal of an item while
  the user is watching it, whatever command caused it, but not when the user
  gave the command (`by`).
- The notices begin with what the last command did. When one command changes
  several items, its notices stand in the order of the item numbers; those of
  one item stand in the order of its journal entries.
- Notices stay after `unwatch`, and when the item is archived; they are gone
  when the user is removed.
- Who watches an item is not a field of the item: `show` does not give it,
  `watch` and `unwatch` write nothing in the journal, and `merge` leaves it as
  it is.

## Shortening lists

Every command that only reads and whose answer has a list, also those added
later, can carry `first`, a whole number of at least 1, otherwise `bad_value`.
The list in the answer then holds only its first so many entries; all else
stays the same.

## Rules for names

Whenever a later command adds something under a name of its own (not a title),
blanks around the name are dropped, and a name that is then empty or longer
than 12 characters is `bad_value`. Users are such names. So are labels:
`add_label` and the `name` of `rename_label` obey this rule, with the length counted after the label has been changed to lower case.

## Errors

An item that does not exist is `unknown_item`, a user that does not exist is
`unknown_user`, a sprint that does not exist is `unknown_sprint`, and adding a
name in use is `exists`. Any other `do` is
`unknown_command`. When several errors apply to one command, the answer is the
first in this order:

1. `unknown_command`
2. `not_allowed`
3. `bad_value`
4. `unknown_item`
5. `unknown_user`
6. `unknown_sprint`
7. `exists`
8. `archived`
9. `wrong_state`
10. `cycle`
11. `blocked`
12. `open_parts`
13. `too_much_work`
14. `sprint_full`

This holds for every command, also those added later; later requirements say
where a new error stands in the order.
