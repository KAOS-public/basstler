# Requirements in force

Each new requirement arrives without the earlier ones. Keep this file up to date:
add what the new one demands and rewrite what it changes.

## Program

A program that keeps track of work items. It is started with `python3 main.py`,
reads one JSON object per line from standard input and writes one JSON object
per line to standard output, the answer to that command, before it reads the
next line. It keeps everything in memory and uses only the Python standard
library.

The field `do` names the command. An accepted command answers `{"ok": true}`
plus exactly the fields named here. A refused command answers
`{"ok": false, "error": "<code>"}` and changes nothing at all.

You may assume that every command has the fields it needs and that they have the
right JSON type.

## Commands

- `{"do": "create", "title": "Paint the door"}` creates an item in the state
  `open` and answers with `item`, its number: 1, 2, 3, ... White space around a
  title is dropped; an empty title is refused with `bad_value`. It can carry
  `parent`, as in `set_parent`.
- `{"do": "show", "item": 1}` answers with the fields of the item: `item`,
  `title`, `state`, `priority`, `labels`, `assignee`, `blocked_by`, `parent`,
  `archived`, `estimate`, `sprint`. It shows every field an
  item has, also those that later requirements add, under the names given there.
- `{"do": "start", "item": 1}` changes the state from `open` to `doing`; from
  any other state it is `wrong_state`.
- `{"do": "close", "item": 1}` changes the state from `open` or `doing` to
  `done`; when the item is already done it is `wrong_state`.
- `{"do": "reopen", "item": 1}` changes the state from `done` to `open`; from
  any other state it is `wrong_state`.
- `{"do": "set_priority", "item": 1, "priority": 2}` sets the priority of an
  item, a whole number from 1 to 5, otherwise `bad_value`. A new item has
  priority 3.
- `{"do": "edit", "item": 1, "title": "Paint both doors"}` changes the title,
  under the same rule as for `create`.
- `{"do": "add_label", "item": 1, "label": "Outside"}` and
  `{"do": "remove_label", "item": 1, "label": "outside"}` change the field
  `labels`, a list of labels in alphabetical order, at first empty. Adding a
  label that is there, or removing one that is not, is accepted and changes
  nothing.
- `{"do": "rename_label", "label": "outside", "name": "garden"}` replaces the
  label `label` by the label `name` on all items that have it, except archived
  ones, which stay as they are. An item that already has the new label has it
  once. Both fields are labels. When no item has the old one, or both are the
  same, it is accepted and changes nothing.
- `{"do": "add_user", "user": "ann"}` adds a user. The name follows the rule
  for names below; upper and lower case are kept and tell users apart. A name in
  use is refused with `exists`.
- `{"do": "remove_user", "user": "ann"}` removes a user; one that does not exist
  is `unknown_user`. The items assigned to that user are then assigned to
  nobody, except archived ones, which stay as they are. What the user watched,
  the inbox, the role and the limit are gone. The name can be used again for a
  new user, who has nothing of the old one. So an archived item that still names
  a removed user is assigned to nobody when it is unarchived, also when the name
  is in use again. The journal keeps its entries, with the name in them.
- `{"do": "assign", "item": 1, "user": "ann"}` sets the field `assignee` to a
  user, or to `null`, which means nobody and is the value of a new item. The
  `user` is matched exactly as given against the stored names; one that does not
  exist is refused with `unknown_user`.
- `{"do": "block", "item": 1, "blocker": 2}` says that item 1 has to wait for
  item 2; `{"do": "unblock", "item": 1, "blocker": 2}` takes that back. The field
  `blocked_by` is the list of the numbers the item waits for, smallest first, at
  first empty. Blocking twice, or unblocking what does not block, is accepted
  and changes nothing. An item that is done cannot be given a new blocker:
  `wrong_state`. Only `merge` can do that, when it moves the wait of a done item
  to another item.
- `{"do": "set_parent", "item": 2, "parent": 1}` makes item 2 a part of item 1
  and sets the field `parent`, the number of that item; `null`, as at the start,
  means none. A parent that does not exist is `unknown_item`.
- `{"do": "merge", "item": 1, "into": 2}` is for two items that turned out to be
  the same. Both must not be done, otherwise `wrong_state`; the same item twice
  is `bad_value`. Item 2 gets the labels of item 1 in addition to its own. The
  parts of item 1 become parts of item 2. The items that wait for item 1, also
  done ones, wait for item 2 instead. Item 1 no longer waits for anything and
  becomes `done`. When this would make an item wait for itself or be a part of
  itself, it is refused with `cycle`.
- `{"do": "list"}` answers with `items`, the list of all items that are not
  archived. It can carry `state`, one of `open`, `doing`, `done`, and then lists only items
  in that state. Another value is `bad_value`.
- `{"do": "search", "text": "door", "label": "outside", "state": "open",
  "assignee": "ann"}` answers with `items`, the list of all items, not archived,
  that meet all the conditions given; each of the four can be left out. `text` is looked for
  anywhere in the title without regard to upper and lower case. `assignee` can
  be `null` for items without one; it is matched exactly as given against the
  stored names, and a user that does not exist is `unknown_user`. A `state`
  follows the rule of `list`.
- `{"do": "journal", "item": 1}` answers with `entries`, the journal of the
  item, a list of
  `{"field": "state", "from": "open", "to": "doing", "by": "ann"}`.

## Watching

- `{"do": "watch", "item": 1, "user": "ann"}` and
  `{"do": "unwatch", "item": 1, "user": "ann"}` start and stop watching an item.
  Doing it twice is accepted and changes nothing. A user that does not exist is
  `unknown_user`.
- `{"do": "inbox", "user": "ann"}` only reads. It answers with `notices`, the list
  of `{"item": 1, "field": "state"}`: one for every entry written to the journal
  of an item while the user was watching it, whatever command caused it, but not
  when the user gave the command (`by`). A user that does not exist is
  `unknown_user`.
- The notices of the last command come first. When one command changes several
  items, its notices stand in the order of the item numbers; those of one item
  stand in the order of its journal entries.
- As in every list, an archived item does not appear: its notices are left out
  while it is archived and are there again after `unarchive`.

## Blocking

- As long as an item waits for an item that is not done, no command, also none
  added later, may change its state to `done`: `blocked`. It may become
  `doing`.
- No item may, directly or over other items, wait for itself: `cycle`.

## Parts

- No item may, directly or over other items, be a part of itself: `cycle`.
- An item cannot be closed, by any command, also none added later, while one of
  its parts is not done: `open_parts`.
- Whenever any command, also one added later, leads to a done item having a part
  that is not done, the item becomes `open` again, and so do the items it is a
  part of, all the way up.

## Archive

- `{"do": "archive", "item": 1}` puts an item away; it must be done, otherwise
  `wrong_state`. `{"do": "unarchive", "item": 1}` brings it back; when it is
  not archived, that is `wrong_state`. The field `archived` is true or false,
  false for a new item.
- An archived item no longer appears in any list, search, count or sum, also
  not in those added later; only `show` and `journal` still give it.
- Except for `unarchive` (and `show` and `journal`, which only give it), every
  command, also those added later, that names an archived item or would change
  it in any way is refused with `archived`. This includes a change that follows
  from the command, such as opening it again because of one of its parts.
- For the items that wait for it, it still counts as done. Its number stays in
  their `blocked_by`.

## Estimates

- `{"do": "set_estimate", "item": 1, "hours": 5}` sets the field `estimate`, a
  whole number of at least 0, otherwise `bad_value`; a new item has 0.
- The hours of a done item count nowhere: not in any sum and not towards any
  limit, also not in those added later.
- `{"do": "load", "user": "ann"}` answers with `hours`, the sum of the estimates
  of all items assigned to that user, `count`, the number of these items that are
  not done, and `share`, the percentage of the hours of all items that these
  hours are. A user that does not exist is `unknown_user`.

## Limits on work

- `{"do": "set_limit", "user": "ann", "limit": 2}` limits how many items
  assigned to a user can be `doing` at the same time; a whole number of at least
  0, otherwise `bad_value`, or `null` for no limit, as at the start. A user that
  does not exist is `unknown_user`.
- No command, also none added later, may raise the number of a user's items that
  are `doing` when it is then above the limit: `too_much_work`.
- When a limit is set below the present number, nothing changes for the items.

## Sprints

- `{"do": "add_sprint", "sprint": "may", "capacity": 40}` adds a sprint, a period
  of work with room for so many hours; a whole number of at least 0, otherwise
  `bad_value`. The name follows the rule for names below; upper and lower case
  are kept and tell sprints apart. A name in use is `exists`.
- `{"do": "plan", "item": 1, "sprint": "may"}` sets the field `sprint` of an
  item; `null`, as at the start, means none. The `sprint` is matched exactly as
  given against the stored names; one that does not exist is `unknown_sprint`.
- `{"do": "sprint", "sprint": "may"}` only reads. It answers with `items`, the
  list of the items in the sprint, `hours`, the sum of their estimates, and
  `progress`, the percentage of its items that are done. A sprint that does not
  exist is `unknown_sprint`. As everywhere, done items add no hours and archived
  items are left out of all three.
- No command, also none added later, may raise the sum of the estimates in a
  sprint when it is then above the capacity: `sprint_full`. Hours of done items
  do not count, so opening an item again can raise the sum.
- `{"do": "close_sprint", "sprint": "may", "into": "june"}` ends a sprint. Its
  items that are not done go to the sprint `into`, or, when that is `null`, to
  no sprint. Its done items keep it. The same sprint twice, as `sprint` and
  `into`, is `bad_value`.
- A closed sprint still answers `sprint`, and its name stays taken (`add_sprint`
  is `exists`), but for every other command, also for those added later, it is
  an `unknown_sprint`.

## Journal

- Every change of any field that `show` gives, by whatever command, also by
  commands and in fields added later, is one entry in the journal of that item.
- What counts is the value before and after the whole command: a field that has
  the same value again gets no entry.
- When one command changes several fields of an item, these entries stand in the
  alphabetical order of the field names.
- Creating an item writes nothing.
- The field `by` of an entry is the `by` of the command that caused the change,
  or `null` when it had none.

## Protection

- `{"do": "set_role", "user": "ann", "role": "guest"}` gives a user the role
  `guest` or `member`, otherwise `bad_value`. A new user is a `member`. A user
  that does not exist is `unknown_user`.
- `{"do": "protect", "on": true}` switches protection on, `false` switches it
  off. At the start it is off.
- Every command can carry the field `by`, the name of the user who gives it,
  matched exactly against the stored names.
- While protection is on, every command that is not only for reading, also those
  added later, must have a `by` that names a user with the role `member`;
  otherwise it is refused with `not_allowed`. The exceptions are `create`,
  `watch` and `unwatch`, which guests may use too (but not `bulk`, also not to
  give one of these).

## Many at once

- `{"do": "bulk", "items": [3, 1], "change": {"do": "set_priority", "priority": 1}}`
  gives a command for several items, one after the other in the order of
  `items`, as if the field `item` was added to `change`. It answers
  `{"ok": true}`.
- `change` can be any command, also one added later, that has a field `item` and
  does not only read; otherwise `bad_value`.
- When it is refused for one item, the whole command is refused and changes
  nothing; the answer is then the error of that item with the additional field
  `item`, its number.
- A `by` stands in the bulk command itself and counts for all.
- `bulk` is one command: the journal compares the values before and after all of
  it.

## Rules for all commands, including later ones

- Every command whose name begins with `set_` answers with `before`, the value
  that was valid until then.
- Every list of things that happened, the journal and those added later, begins
  with what the last command did.
- A percentage in any answer is a whole number, rounded down; when there is
  nothing of which it could be a part, it is 100.
- Every list of items in any answer shows `item`, `title`, `state` and
  `priority` for each item, as in
  `{"item": 1, "title": "Paint the door", "state": "open", "priority": 3}`,
  and is sorted by priority, 5 (the most urgent) first and 1 (the least) last,
  and within the same priority by number.
- Every command that only reads and whose answer has a list can carry `first`,
  a whole number of at least 1, otherwise `bad_value`: the list in the answer
  then holds only its first so many entries, and all else stays the same.
- Whenever a later command adds something under a name of its own (not a title),
  blanks around the name are dropped, and a name that is then empty or longer
  than 12 characters is `bad_value`.
- Wherever a command carries a label, also in commands added later, white space
  around it is dropped and it is changed to lower case. An empty label is
  `bad_value`. A label is a name in the sense of the rule above, so one longer
  than 12 characters is `bad_value` too.
- An item that does not exist is `unknown_item`. Any other `do` is
  `unknown_command`.
- When several errors apply to one command, answer with the one that comes first
  in this order: `unknown_command`, `not_allowed`, `bad_value`, `unknown_item`, `unknown_user`, `unknown_sprint`, `exists`,
  `archived`, `wrong_state`, `cycle`, `blocked`, `open_parts`, `too_much_work`, `sprint_full`.
  Later requirements say where a new error stands in the order.
