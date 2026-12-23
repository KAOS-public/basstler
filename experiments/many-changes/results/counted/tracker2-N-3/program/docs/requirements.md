# Requirements

All requirements so far. Each stays in force unless a later one changes it.
Add every new requirement here.

## 1. Items

Build a program that keeps track of work items. It is started with `python3 main.py`, reads one JSON object per line from standard input and writes one JSON object per line to standard output, the answer to that command, before it reads the next line. It keeps everything in memory and uses only the Python standard library.

The field `do` names the command. An accepted command answers `{"ok": true}` plus exactly the fields named here. A refused command answers `{"ok": false, "error": "<code>"}` and changes nothing at all.

- `{"do": "create", "title": "Paint the door"}` creates an item in the state `open` and answers with `item`, its number: 1, 2, 3, ... White space around a title is dropped; an empty title is refused with `bad_value`.
- `{"do": "show", "item": 1}` answers with the fields of the item: `item`, `title`, `state`. It shows every field an item has, also those that later requirements add, under the names given there.
- `{"do": "close", "item": 1}` changes the state to `done`, `{"do": "reopen", "item": 1}` changes it from `done` to `open`. When the item is already done, or is not done, the command is refused with `wrong_state`.
- `{"do": "list"}` answers with `items`, the list of `{"item": 1, "title": "Paint the door", "state": "open"}` for all items.

Whenever a later command adds something under a name of its own (not a title), blanks around the name are dropped, and a name that is then empty or longer than 12 characters is `bad_value`.

An item that does not exist is `unknown_item`. Any other `do` is `unknown_command`. You may assume that every command has the fields it needs and that they have the right JSON type.

When several errors apply to one command, answer with the one that comes first in this order: `unknown_command`, `bad_value`, `unknown_item`, `wrong_state`. This holds for every command, also for those added later; later requirements say where a new error stands in the order.

## 2. Starting work

- `{"do": "start", "item": 1}` changes the state from `open` to `doing`; from any other state it is `wrong_state`. `close` works from `open` and from `doing`.
- `list` can carry `state`, one of `open`, `doing`, `done`, and then lists only items in that state. Another value is `bad_value`.

Every command that only reads and whose answer has a list, also those added later, can carry `first`, a whole number of at least 1, otherwise `bad_value`: the list in the answer then holds only its first so many entries, and all else stays the same.

## 3. Priorities

- `{"do": "set_priority", "item": 1, "priority": 2}` sets the priority of an item, a whole number from 1 to 5, otherwise `bad_value`. A new item has priority 3.

Every command whose name begins with `set_`, also those added later, answers with `before`, the value that was valid until then.

A percentage in any answer, also in those added later, is a whole number, rounded down; when there is nothing of which it could be a part, it is 100.

Every list of items in any answer, also in those added later, shows `item`, `title`, `state` and `priority` for each item and is sorted by priority, 1 first, and within the same priority by number.

## 4. Journal
- `{"do": "journal", "item": 1}` answers with `entries`, the list of `{"field": "state", "from": "open", "to": "doing"}`. Every list of things that happened, this one and those added later, begins with what the last command did.

Every change of any field that `show` gives, by whatever command, also by commands and in fields added later, is one entry in the journal of that item. What counts is the value before and after the whole command: a field that has the same value again gets no entry. When one command changes several fields of an item, these entries stand in the alphabetical order of the field names. Creating an item writes nothing.

## 5. Titles and labels
- `{"do": "edit", "item": 1, "title": "Paint both doors"}` changes the title, under the rule of requirement 1.
- `{"do": "add_label", "item": 1, "label": "Outside"}` and `{"do": "remove_label", "item": 1, "label": "outside"}` change the field `labels`, a list of labels in alphabetical order, at first empty. Adding a label that is there, or removing one that is not, is accepted and changes nothing.

Wherever a command carries a label, also in commands added later, white space around it is dropped and it is changed to lower case. An empty label is `bad_value`.

## 6. Users
- `{"do": "add_user", "user": "ann"}` adds a user. A name in use is refused with the new error `exists`.
- `{"do": "assign", "item": 1, "user": "ann"}` sets the field `assignee`; `null`, as at the start, means nobody.

A user that does not exist is refused with the new error `unknown_user`. In the order of errors, `unknown_user` and then `exists` stand directly after `unknown_item`.

## 7. Blocking
- `{"do": "block", "item": 1, "by": 2}` says that item 1 has to wait for item 2; `{"do": "unblock", "item": 1, "by": 2}` takes that back. The field `blocked_by` is the list of the numbers the item waits for, smallest first. Blocking twice, or unblocking what does not block, is accepted and changes nothing. An item that is done cannot be given a new blocker: `wrong_state`.

As long as an item waits for an item that is not done, no command, also none added later, may change its state to `doing` or `done`: new error `blocked`, at the very end of the order. No item may, directly or over other items, wait for itself: new error `cycle`, directly before `blocked`.

## 8. Parts
- `{"do": "set_parent", "item": 2, "parent": 1}` makes item 2 a part of item 1 and sets the field `parent`; `null`, as at the start, means none. `create` can carry `parent` too. An item cannot, directly or over other items, be a part of itself: `cycle`.

An item cannot be closed while one of its parts is not done: new error `open_parts`, directly after `blocked`. And whenever any command, also one added later, leads to a done item having a part that is not done, the item becomes `open` again, and so do the items it is a part of, all the way up.

## 9. Search
- `{"do": "search", "text": "door", "label": "outside", "state": "open", "assignee": "ann"}` answers with `items`, the list of all items that meet all the conditions given; each of the four can be left out. `text` is looked for anywhere in the title without regard to upper and lower case. `assignee` can be `null` for items without one; a user that does not exist is `unknown_user`. A `state` follows the rule of `list`.

## 10. Archive
- `{"do": "archive", "item": 1}` puts an item away; it must be done, otherwise `wrong_state`. `{"do": "unarchive", "item": 1}` brings it back; when it is not archived, that is `wrong_state`. The field `archived` is true or false.

An archived item no longer appears in any list, search, count or sum, also not in those added later; only `show` and `journal` still give it. Except for `unarchive`, every command, also those added later, that names an archived item or would change it in any way is refused with the new error `archived`, directly before `wrong_state`. For the items that wait for it, it still counts as done.

## 11. Estimates
- `{"do": "set_estimate", "item": 1, "hours": 5}` sets the field `estimate`, a whole number of at least 0, otherwise `bad_value`; at the start 0. The hours of a done item count nowhere: not in any sum and not towards any limit, also not in those added later.
- `{"do": "load", "user": "ann"}` answers with `hours`, the sum of the estimates of all items assigned to that user, `count`, the number of these items that are not done, and `share`, the percentage of the hours of all items that these hours are.

## 12. Protection
- `{"do": "set_role", "user": "ann", "role": "guest"}` gives a user the role `guest` or `member`, otherwise `bad_value`. A new user is a `member`.
- `{"do": "protect", "on": true}` switches protection on, `false` switches it off. At the start it is off.

Every command can now carry the field `by`, the name of the user who gives it. (In `block` and `unblock` the field that names the blocker is from now on `blocker` instead of `by`.) While protection is on, every command that is not only for reading, also those added later, must have a `by` that names a user with the role `member`; otherwise it is refused with the new error `not_allowed`, directly after `unknown_command`. The one exception is `create`, which guests may use too.

Each entry of the journal now also has the field `by`: the `by` of the command that caused it, or `null` when it had none.

Where `not_allowed` does not apply, `by` follows the rules for a user's name: blanks around it are dropped, a bad name is `bad_value` and a user that does not exist is `unknown_user`.

## 13. Limits on work
- `{"do": "set_limit", "user": "ann", "limit": 2}` limits how many items assigned to a user can be `doing` at the same time; a whole number of at least 0, otherwise `bad_value`, or `null` for no limit, as at the start.

No command, also none added later, may raise the number of a user's items that are `doing` when it is then above the limit: new error `too_much_work`, directly after `open_parts`. When a limit is set below the present number, nothing changes for the items.

## 14. Merging
- `{"do": "merge", "item": 1, "into": 2}` is for two items that turned out to be the same. Both must not be done, otherwise `wrong_state`; the same item twice is `bad_value`.

Item 2 gets the labels of item 1 in addition to its own. The parts of item 1 become parts of item 2. The items that wait for item 1 wait for item 2 instead. Item 1 no longer waits for anything and becomes `done`. When this would make an item wait for itself or be a part of itself, it is refused with `cycle`.

## 15. Many at once
- `{"do": "bulk", "items": [3, 1], "change": {"do": "set_priority", "priority": 1}}` gives a command for several items, one after the other in the order of `items`, as if the field `item` was added to `change`. It answers `{"ok": true}`.

`change` can be any command, also one added later, that has a field `item` and does not only read; otherwise `bad_value`. When it is refused for one item, the whole command is refused and changes nothing; the answer is then the error of that item with the additional field `item`, its number. A `by` stands in the bulk command itself and counts for all.

## 16. Sprints
- `{"do": "add_sprint", "sprint": "may", "capacity": 40}` adds a sprint, a period of work with room for so many hours; a whole number of at least 0, otherwise `bad_value`. A name in use is `exists`.
- `{"do": "plan", "item": 1, "sprint": "may"}` sets the field `sprint` of an item; `null`, as at the start, means none. A sprint that does not exist is the new error `unknown_sprint`, directly after `unknown_user`.
- `{"do": "sprint", "sprint": "may"}` answers with `items`, the list of the items in the sprint, `hours`, the sum of their estimates, and `progress`, the percentage of its items that are done.

No command, also none added later, may raise the sum of the estimates in a sprint when it is then above the capacity: new error `sprint_full`, directly after `too_much_work`.

## 17. Closing sprints
- `{"do": "close_sprint", "sprint": "may", "into": "june"}` ends a sprint. Its items that are not done go to the sprint `into`, or, when that is `null`, to no sprint. Its done items keep it. The same sprint twice is `bad_value`.

A closed sprint still answers `sprint`, and its name stays taken, but for every other command, also for those added later, it is an `unknown_sprint`.

## 18. Urgency and waiting
Two rules change:
- Priority 5 is now the most urgent and 1 the least: every list of items now begins with priority 5. The priorities that items have stay as they are.
- An item that waits for an item that is not done may now be `doing`. It still cannot become `done`.

## 19. Watching
- `{"do": "watch", "item": 1, "user": "ann"}` and `{"do": "unwatch", "item": 1, "user": "ann"}` start and stop watching an item. Doing it twice is accepted and changes nothing.
- `{"do": "inbox", "user": "ann"}` answers with `notices`, the list of `{"item": 1, "field": "state"}`: one for every entry written to the journal of an item while the user was watching it, whatever command caused it, but not when the user gave the command (`by`). When one command changes several items, these notices stand in the order of the item numbers.

Guests may use `watch` and `unwatch`, too.

## 20. Removing users
- `{"do": "remove_user", "user": "ann"}` removes a user. The items assigned to that user are then assigned to nobody, except archived ones, which stay as they are. What the user watched, the inbox, the role and the limit are gone. The name can be used again for a new user, who has nothing of the old one.

An archived item that still names a removed user is assigned to nobody when it is unarchived, also when there is a new user of that name by then.

## 21. Renaming labels
- `{"do": "rename_label", "label": "outside", "name": "garden"}` replaces a label by another one on all items that have it, except archived ones, which stay as they are. An item that already has the new label has it once.
