# Requirements in force

Each new requirement arrives without the earlier ones, so this file records
everything required so far. Update it with every change.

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
  `open` with priority 3 and answers with `item`, its number: 1, 2, 3, ... White
  space around a title is dropped; an empty title is refused with `bad_value`.
- `{"do": "show", "item": 1}` answers with the fields of the item: `item`,
  `title`, `state`, `priority`, `labels`, `assignee`, `blocked_by`, `parent`, `archived`, `estimate`, `sprint`. It shows every field an
  item has, also those that later requirements add, under the names given there.
- `{"do": "start", "item": 1}` changes the state from `open` to `doing`.
- `{"do": "close", "item": 1}` changes the state from `open` or `doing` to
  `done`.
- `{"do": "reopen", "item": 1}` changes the state from `done` to `open`.
- A command that changes the state is refused with `wrong_state` from any state
  other than those named for it.
- `{"do": "set_priority", "item": 1, "priority": 2}` sets the priority of an
  item, a whole number from 1 to 5, otherwise `bad_value`. 5 is the most urgent
  and 1 the least.
- `{"do": "edit", "item": 1, "title": "Paint both doors"}` changes the title;
  the title is treated as by `create`.
- `{"do": "add_label", "item": 1, "label": "Outside"}` and
  `{"do": "remove_label", "item": 1, "label": "outside"}` change the field
  `labels`, a list of labels in alphabetical order, at first empty (see
  "Labels"). Adding a label that is there, or removing one that is not, is
  accepted and changes nothing.
- `{"do": "rename_label", "label": "outside", "name": "garden"}` (see "Renaming
  labels").
- `{"do": "add_user", "user": "ann"}` adds a user. The user name is a name (see
  "Names"). A name in use is refused with `exists`.
- `{"do": "remove_user", "user": "ann"}` removes a user (see "Removing users").
- `{"do": "assign", "item": 1, "user": "ann"}` sets the field `assignee` to a
  user; `null`, as at the start, means nobody. White space around the user name
  is dropped, and upper and lower case differ. A user that does not exist is
  refused with `unknown_user`.
- `{"do": "block", "item": 1, "blocker": 2}` says that item 1 has to wait for item 2,
  and `{"do": "unblock", "item": 1, "blocker": 2}` takes that back (see "Blocking").
- `{"do": "set_parent", "item": 2, "parent": 1}` makes item 2 a part of item 1
  (see "Parts"). `create` can carry `parent` too.
- `{"do": "archive", "item": 1}` puts an item away and
  `{"do": "unarchive", "item": 1}` brings it back (see "Archive").
- `{"do": "set_estimate", "item": 1, "hours": 5}` sets the field `estimate` (see
  "Estimates").
- `{"do": "load", "user": "ann"}` answers with `hours`, `count` and `share` of a
  user (see "Estimates").
- `{"do": "set_role", "user": "ann", "role": "guest"}` and
  `{"do": "protect", "on": true}` (see "Protection").
- `{"do": "set_limit", "user": "ann", "limit": 2}` (see "Limits on work").
- `{"do": "merge", "item": 1, "into": 2}` merges item 1 into item 2 (see
  "Merging").
- `{"do": "bulk", "items": [3, 1], "change": {...}}` gives a command for several
  items (see "Many at once").
- `{"do": "add_sprint", "sprint": "may", "capacity": 40}`,
  `{"do": "plan", "item": 1, "sprint": "may"}` and
  `{"do": "sprint", "sprint": "may"}` (see "Sprints").
- `{"do": "close_sprint", "sprint": "may", "into": "june"}` (see "Closing
  sprints").
- `{"do": "list"}` answers with `items`, the list of all items (see "Lists of
  items"). It can carry `state`, one of `open`, `doing`, `done`, and then lists only
  items in that state. Another value is `bad_value`.
- `{"do": "search", "text": "door", "label": "outside", "state": "open",
  "assignee": "ann"}` answers with `items`, the list of all items that meet all
  the conditions given (see "Lists of items"); each of the four can be left out.
  `text` is looked for anywhere in the title without regard to upper and lower
  case. `assignee` can be `null` for items without one; the user name is treated
  as by `assign`, and a user that does not exist is `unknown_user`. A `state`
  follows the rule of `list`. It only reads, so it can carry `first` (see
  "Shortened lists").
- `{"do": "journal", "item": 1}` answers with `entries`, the journal of that
  item (see "Journal"). It only reads, so it can carry `first` (see "Shortened
  lists").

- `{"do": "watch", "item": 1, "user": "ann"}`,
  `{"do": "unwatch", "item": 1, "user": "ann"}` and
  `{"do": "inbox", "user": "ann"}` (see "Watching").

Every command can carry `by`, the name of the user who gives it (see
"Protection" and "Journal").

## Many at once

`{"do": "bulk", "items": [3, 1], "change": {"do": "set_priority", "priority": 1}}`
gives the command in `change` for each of the items, one after the other in the
order of `items`, as if the field `item` was added to `change`. It answers
`{"ok": true}`.

`change` can be any command, also one added later, that has a field `item` and
does not only read; otherwise `bad_value` (also for an unknown `do` in
`change`). When it is refused for one item, the whole command is refused and
changes nothing; the answer is then the error of that item with the additional
field `item`, its number. A `by` stands in the bulk command itself and counts
for all.

The bulk command is one command for the journal: what counts is the value before
and after all of it.

## Removing users

`remove_user` removes a user. The user name is treated as by `assign`, and a
user that does not exist is `unknown_user`. The items assigned to the user are
then assigned to nobody, except archived ones, which stay as they are. When such
an archived item is unarchived, it is assigned to nobody too, also if there is a
new user of that name by then. What the user watched, the inbox, the role and
the limit are gone. The name can be used again for a new user, who has nothing
of the old one. Journal entries keep the name.

## Protection

`set_role` gives a user the role `guest` or `member`, otherwise `bad_value`. A
new user is a `member`. The user name is treated as by `assign`, and a user that
does not exist is `unknown_user`. As a `set_` command it answers with `before`.

`protect` with `on` true switches protection on, false switches it off. At the
start it is off.

While protection is on, every command that is not only for reading, also those
added later, must have a `by` that names a user with the role `member`;
otherwise it is refused with `not_allowed`. The exceptions are `create`, `watch`
and `unwatch`, which guests may use too (but not `bulk`, whatever it gives). White space around the name in `by` is dropped. While
protection is off, `by` need not name a user.

## Blocking

The field `blocked_by` is the list of the numbers of the items the item waits
for, smallest first, at first empty. Blocking twice, or unblocking what does not
block, is accepted and changes nothing. An item that is done cannot be given a
new blocker (`wrong_state`).

As long as an item waits for an item that is not done, no command, also none
added later, may change its state to `done` (`blocked`). It may become `doing`.

No item may, directly or over other items, wait for itself (`cycle`).

## Parts

The field `parent` is the number of the item that an item is a part of; `null`,
as at the start, means none. No item may, directly or over other items, be a
part of itself (`cycle`).

An item cannot be closed while one of its parts is not done (`open_parts`).

Whenever any command, also one added later, leads to a done item having a part
that is not done, the item becomes `open` again, and so do the items it is a
part of, all the way up, whether they are `done` or `doing`.

## Merging

`merge` is for two items that turned out to be the same. Both must not be done,
otherwise `wrong_state`; the same item twice is `bad_value`.

Item 2 gets the labels of item 1 in addition to its own. The parts of item 1
become parts of item 2. The items that wait for item 1 wait for item 2 instead.
Item 1 no longer waits for anything and becomes `done`. When this would make an
item wait for itself or be a part of itself, it is refused with `cycle`.

## Archive

The field `archived` is true or false, at first false. `archive` needs an item
that is done, and `unarchive` one that is archived, otherwise `wrong_state`.

An archived item no longer appears in any list, search, count or sum, also not
in those added later; only `show` and `journal` still give it. Except for
`unarchive`, every command, also those added later, that names an archived item
or would change it in any way is refused with `archived`. For the items that
wait for it, it still counts as done.

## Estimates

The field `estimate` is a number of hours, a whole number of at least 0,
otherwise `bad_value`; at first 0. The hours of a done item count nowhere: not
in any sum and not towards any limit, also not in those added later.

`load` answers with `hours`, the sum of the estimates of all items assigned to
the user, `count`, the number of these items that are not done, and `share`, the
percentage of the hours of all items that these hours are. The user name is
treated as by `assign`, and a user that does not exist is `unknown_user`.

## Limits on work

`set_limit` limits how many items assigned to a user can be `doing` at the same
time: `limit` is a whole number of at least 0, otherwise `bad_value`, or `null`
for no limit, as at the start. The user name is treated as by `assign`, and a
user that does not exist is `unknown_user`. As a `set_` command it answers with
`before`.

No command, also none added later, may raise the number of a user's items that
are `doing` when it is then above the limit (`too_much_work`). When a limit is
set below the present number, nothing changes for the items.

## Sprints

A sprint is a period of work with room for so many hours. `add_sprint` adds one:
the sprint name is a name (see "Names"), and a name in use is `exists`;
`capacity` is a whole number of at least 0, otherwise `bad_value`.

`plan` sets the field `sprint` of an item to a sprint; `null`, as at the start,
means none. `sprint` answers with `items`, the list of the items in the sprint
(see "Lists of items"), `hours`, the sum of their estimates (done items count
nowhere, see "Estimates"), and `progress`, the percentage of its items that are
done. It only reads, so it can carry `first` (see "Shortened lists"). In `plan`
and `sprint`, white space around the sprint name is dropped, upper and lower
case differ, and a sprint that does not exist is `unknown_sprint`.

No command, also none added later, may raise the sum of the estimates in a
sprint when it is then above the capacity (`sprint_full`).

## Closing sprints

`close_sprint` ends a sprint. Its items that are not done go to the sprint
`into`, or, when that is `null`, to no sprint. Its done items keep it. The same
sprint twice, as `sprint` and `into`, is `bad_value`. White space around both
names is dropped, as by `plan`.

A closed sprint still answers `sprint`, and its name stays taken (`exists`), but
for every other command, also for those added later, it is an `unknown_sprint`.

## Journal

Every change of any field that `show` gives, by whatever command, also by
commands and in fields added later, is one entry in the journal of that item, as
in `{"field": "state", "from": "open", "to": "doing", "by": "ann"}`, where `by`
is the `by` of the command that caused the change, or `null` when it had none.
What counts is the value
before and after the whole command: a field that has the same value again gets
no entry. When one command changes several fields of an item, these entries
stand in the alphabetical order of the field names. Creating an item writes
nothing.

## Lists of things that happened

Every list of things that happened, the journal and those added later, begins
with what the last command did.

## Watching

`watch` and `unwatch` start and stop watching an item. Doing it twice is
accepted and changes nothing. The user name is treated as by `assign`, and a
user that does not exist is `unknown_user`. Who watches is not a field of the
item: `show` does not give it, and it is not journalled.

`inbox` answers with `notices`, a list as in
`{"item": 1, "field": "state"}`: one for every entry written to the journal of
an item while the user was watching it, whatever command caused it, but not when
the user gave the command (`by`). It is a list of things that happened (see
below). When one command changes several items, its notices stand in the order
of the item numbers, and those of one item in the order of its journal entries.
As for every list, notices of an item are left out while it is archived. The
user name is treated as by `assign` (`unknown_user`). It only reads, so it can
carry `first` (see "Shortened lists").

## Setting values

Every command whose name begins with `set_`, also those added later, answers
with `before`, the value that was valid until then.

## Percentages

A percentage in any answer, also in those added later, is a whole number,
rounded down; when there is nothing of which it could be a part, it is 100.

## Lists of items

Every list of items in any answer, also in those added later, shows `item`,
`title`, `state` and `priority` for each item, as in
`{"item": 1, "title": "Paint the door", "state": "open", "priority": 3}`, and is
sorted by priority, 5 first, and within the same priority by number.

## Shortened lists

Every command that only reads and whose answer has a list, also those added
later, can carry `first`, a whole number of at least 1, otherwise `bad_value`:
the list in the answer then holds only its first so many entries, and all else
stays the same.

## Names

Whenever a later command adds something under a name of its own (not a title),
blanks around the name are dropped, and a name that is then empty or longer than
12 characters is `bad_value`.

## Labels

Wherever a command carries a label, also in commands added later, white space
around it is dropped and it is changed to lower case. An empty label is
`bad_value`. A label is a name (see "Names"), so a command that adds one refuses
more than 12 characters. `remove_label` adds nothing: a longer label is simply
not there.

## Renaming labels

`rename_label` replaces the label `label` by the label `name` on all items that
have it, except archived ones, which stay as they are. An item that already has
the new label has it once. Both are labels (see "Labels"); `name` is the one that
is added, so it may have at most 12 characters. When no item has `label`, or
both are the same label, it is accepted and changes nothing.

## Errors

- An item that does not exist is `unknown_item`.
- A user that does not exist is `unknown_user`.
- A sprint that does not exist is `unknown_sprint`.
- Adding under a name that is in use is `exists`.
- Any other `do` is `unknown_command`.

When several errors apply to one command, answer with the one that comes first
in this order: `unknown_command`, `not_allowed`, `bad_value`, `unknown_item`, `unknown_user`,
`unknown_sprint`, `exists`, `archived`, `wrong_state`, `cycle`, `blocked`, `open_parts`,
`too_much_work`, `sprint_full`.
This holds for every command, also for those added later; later requirements say
where a new error stands in the order.
