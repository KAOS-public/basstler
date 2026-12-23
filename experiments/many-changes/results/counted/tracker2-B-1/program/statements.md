# Statements

## The program

### started
The program is started with `python3 main.py`. It uses Python 3 and only the standard library.

### one-line-each (standing)
It reads one JSON object per line from standard input and writes the answer to it, one JSON object on one line of standard output, before it reads the next line.
- create, show, start, close, reopen, list, set_priority, journal, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, search, archive, unarchive, set_estimate, load, set_role, protect, set_limit, merge, bulk: one line in, one answer line out
- add_sprint, plan, sprint: one line in, one answer line out
- close_sprint: one line in, one answer line out
- watch, unwatch, inbox: one line in, one answer line out
- remove_user: one line in, one answer line out
- rename_label: one line in, one answer line out

### in-memory (standing)
Everything is kept in memory only; a new start has no items and no users, no user has a limit, there are no sprints, nobody watches any item, there are no notices, and protection is off. (Limits added by "Limits on work", users added by "Users", sprints by "Sprints", protection by "Protection", watching and notices by "Watching".)
- create, start, close, reopen, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, archive, unarchive, set_estimate, set_role, protect, set_limit, merge: change only memory
- show, list, journal, search, load: read only memory
- bulk: changes only memory
- add_sprint, plan: change only memory
- sprint: reads only memory
- close_sprint: changes only memory; a new start has no closed sprint
- watch, unwatch: change only memory
- inbox: reads only memory
- remove_user: changes only memory
- rename_label: changes only memory

### command-field (standing)
The field `do` names the command. The commands are `create`, `show`, `start`, `close`, `reopen`, `list`, `set_priority`, `journal`, `edit`, `add_label`, `remove_label`, `rename_label`, `add_user`, `remove_user`, `assign`, `block`, `unblock`, `set_parent`, `search`, `archive`, `unarchive`, `set_estimate`, `load`, `set_role`, `protect`, `set_limit`, `merge`, `bulk`, `add_sprint`, `plan`, `sprint`, `close_sprint`, `watch`, `unwatch` and `inbox`. (`start` was added by the requirement "Starting work", `set_priority` by "Priorities", `journal` by "Journal", `edit`, `add_label` and `remove_label` by "Titles and labels", `add_user` and `assign` by "Users", `block` and `unblock` by "Blocking", `set_parent` by "Parts", `search` by "Search", `archive` and `unarchive` by "Archive", `set_estimate` and `load` by "Estimates", `set_role` and `protect` by "Protection", `set_limit` by "Limits on work", `merge` by "Merging", `bulk` by "Many at once", `add_sprint`, `plan` and `sprint` by "Sprints", `close_sprint` by "Closing sprints", `watch`, `unwatch` and `inbox` by "Watching", `remove_user` by "Removing users", `rename_label` by "Renaming labels".)
- create, show, start, close, reopen, list, set_priority, journal, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, search, archive, unarchive, set_estimate, load, set_role, protect, set_limit, merge, bulk: chosen by their name in `do`
- add_sprint, plan, sprint: chosen by their name in `do`
- close_sprint: chosen by its name in `do`
- watch, unwatch, inbox: chosen by their name in `do`
- remove_user: chosen by its name in `do`
- rename_label: chosen by its name in `do`

### input-assumed (standing)
It may be assumed that every command has the fields it needs and that they have the right JSON type. Nothing else about malformed input is required. Optional fields (`by` of every command, `state` of `list`, `first` of `show`, `list`, `journal`, `sprint` and `inbox`, `parent` of `create`, and `text`, `label`, `state`, `assignee` and `first` of `search`) need not be there. (Optional fields exist since "Starting work"; "Parts" added `parent`, "Search" its fields, "Protection" `by`.) Every command can carry `by` (a string or `null`, see `by-field`).
- create: `title` is a string; can carry `parent` (an integer or `null`)
- start, close, reopen, archive, unarchive: `item` is an integer
- show, journal: `item` is an integer; can carry `first` (a number)
- edit: `item` is an integer, `title` a string
- add_label, remove_label: `item` is an integer, `label` a string
- set_priority: `item` is an integer, `priority` a number (other values are refused all the same, see `set-priority`)
- list: needs no field besides `do`; can carry `state` (a string) and `first` (a number)
- add_user: `user` is a string
- search: needs no field besides `do`; can carry `text`, `label`, `state` (strings), `assignee` (a string or `null`) and `first` (a number)
- assign: `item` is an integer, `user` a string or `null`
- block, unblock: `item` and `blocker` are integers (the field `blocker` was called `by` until "Protection" gave `by` to every command)
- set_parent: `item` is an integer, `parent` an integer or `null`
- set_estimate: `item` is an integer, `hours` a number (other values are refused all the same, see `set-estimate`)
- load: `user` is a string
- set_role: `user` and `role` are strings
- protect: `on` is true or false
- set_limit: `user` is a string, `limit` a number or `null` (other values are refused all the same, see `set-limit`)
- merge: `item` and `into` are integers
- bulk: `items` is a list of integers, `change` an object with a string `do` and the fields that command needs besides `item`
- add_sprint: `sprint` is a string, `capacity` a number (other values are refused all the same, see `add-sprint`)
- plan: `item` is an integer, `sprint` a string or `null`
- sprint: `sprint` is a string; can carry `first` (a number)
- close_sprint: `sprint` is a string, `into` a string or `null`
- watch, unwatch: `item` is an integer, `user` a string
- inbox: `user` is a string; can carry `first` (a number)
- remove_user: `user` is a string
- rename_label: `label` and `name` are strings

## Answers and errors

### accepted-answer (standing)
An accepted command answers `{"ok": true}` plus exactly the fields named for it.
- create: `item`
- show: all fields of the item
- start, close, reopen, archive, unarchive: no further field
- list, search: `items`
- set_priority, set_parent, set_estimate, set_role, set_limit: `before`
- journal: `entries`
- edit, add_label, remove_label, assign, block, unblock: no further field, also when nothing changes
- add_user, protect, merge: no further field
- load: `hours`, `count` and `share`
- bulk: no further field, also with no items; the further fields of the commands it gives (such as `before`) are not answered
- add_sprint, plan: no further field (`plan` also when nothing changes)
- sprint: `items`, `hours` and `progress`
- close_sprint: no further field
- watch, unwatch: no further field, also when nothing changes
- inbox: `notices`
- remove_user: no further field
- rename_label: no further field, also when no item changes

### refused-answer (standing)
A refused command answers `{"ok": false, "error": "<code>"}` and changes nothing at all. The one further field is `item` in a `bulk` refused for an item (see `bulk`; added by "Many at once").
- create: a refused one stores no item and uses up no number
- start, close, reopen: a refused one leaves the state as it was
- archive, unarchive: a refused one leaves `archived` as it was
- show, list, journal, search: change nothing anyway
- set_priority: a refused one leaves the priority as it was
- edit: a refused one leaves the title as it was
- add_label, remove_label: a refused one leaves the labels as they were
- add_user: a refused one adds no user
- assign: a refused one leaves the assignee as it was
- block, unblock: a refused one leaves `blocked_by` as it was
- set_parent: a refused one leaves `parent` and all states as they were
- set_estimate: a refused one leaves the estimate as it was
- load: changes nothing anyway
- set_role: a refused one leaves the role as it was
- protect: a refused one leaves protection as it was
- set_limit: a refused one leaves the limit as it was
- merge: a refused one leaves both items, the parts of `item` and the items waiting for it as they were
- bulk: a refused one changes nothing for any item, also not for those before the refused one
- add_sprint: a refused one adds no sprint
- plan: a refused one leaves the sprint of the item as it was
- sprint: changes nothing anyway
- close_sprint: a refused one leaves both sprints open or closed as they were and every item in its sprint
- watch, unwatch: a refused one leaves who watches as it was
- inbox: changes nothing anyway
- remove_user: a refused one removes nothing: the user, the assignees, who watches and the inbox stay
- rename_label: a refused one leaves the labels of all items as they were

### error-order (standing)
When several errors apply to one command, the answer is the one that comes first in: `unknown_command`, `not_allowed`, `bad_value`, `unknown_item`, `unknown_user`, `unknown_sprint`, `exists`, `archived`, `wrong_state`, `cycle`, `blocked`, `open_parts`, `too_much_work`, `sprint_full`. ("Users" added `unknown_user` and `exists`, "Blocking" `cycle` and `blocked`; "Parts" `open_parts`, directly after `blocked`; `cycle` stands directly before `blocked`; "Archive" added `archived`, directly before `wrong_state`; "Protection" added `not_allowed`, directly after `unknown_command`; "Limits on work" added `too_much_work`, directly after `open_parts`; "Sprints" added `unknown_sprint`, directly after `unknown_user`, and `sprint_full`, directly after `too_much_work`.) The lines below leave out what holds for every command: `not_allowed` (see `protection`) comes first, and `by` can give `bad_value` and `unknown_user` in their places in this order (see `by-field`). A later requirement that adds an error says where it stands in this order.
- bulk: `bad_value` (`change`, or `by` that is not a usable name) comes before every error of an item; then the items in turn, each with the errors of its command in their order (see `bulk`); with no items only `unknown_user` (`by`)
- create: `bad_value` (`title`) before `unknown_item` (`parent`, added by "Parts") before `archived` before `sprint_full`
- show: `bad_value` (`first`) before `unknown_item`; until "Titles and labels" only `unknown_item` applied
- edit: `bad_value` (`title`) before `unknown_item` before `archived`
- add_label, remove_label: `bad_value` (`label`) before `unknown_item` before `archived`
- journal: `bad_value` (`first`) before `unknown_item`
- start: `unknown_item` before `archived` before `wrong_state` before `too_much_work` (`blocked` no longer applies since "Urgency and waiting")
- close: `unknown_item` before `archived` before `wrong_state` before `blocked` before `open_parts`
- reopen: `unknown_item` before `archived` before `wrong_state` before `sprint_full`
- archive, unarchive: `unknown_item` before `archived` (not `unarchive`) before `wrong_state`
- list: only `bad_value` applies (`state`, `first`); until "Starting work" no error applied
- set_priority: `bad_value` (`priority`) before `unknown_item` before `archived`
- add_user: `bad_value` (`user`) before `exists`
- assign: `bad_value` (`user`) before `unknown_item` before `unknown_user` before `archived` before `too_much_work`
- block: `unknown_item` before `archived` before `wrong_state` before `cycle`
- unblock: `unknown_item` before `archived`
- set_parent: `unknown_item` before `archived` before `cycle` before `sprint_full`
- search: `bad_value` (`first`, `label`, `state`, `assignee`) before `unknown_user`
- set_estimate: `bad_value` (`hours`) before `unknown_item` before `archived` before `sprint_full`
- load: `bad_value` (`user`) before `unknown_user`
- set_role: `bad_value` (`user`, `role`) before `unknown_user`
- protect: none of its own
- set_limit: `bad_value` (`user`, `limit`) before `unknown_user`
- merge: `bad_value` (`item` equal to `into`) before `unknown_item` before `archived` before `wrong_state` before `cycle`
- add_sprint: `bad_value` (`sprint`, `capacity`) before `exists`
- plan: `bad_value` (`sprint`) before `unknown_item` before `unknown_sprint` before `archived` before `sprint_full`
- sprint: `bad_value` (`first`, `sprint`) before `unknown_sprint`
- close_sprint: `bad_value` (`sprint`, `into`, both the same) before `unknown_sprint` (`sprint` or `into`) before `sprint_full`
- watch, unwatch: `bad_value` (`user`) before `unknown_item` before `unknown_user` before `archived`
- inbox: `bad_value` (`first`, `user`) before `unknown_user`
- remove_user: `bad_value` (`user`) before `unknown_user`
- rename_label: `bad_value` (`label`, `name`) before `unknown_user` (`by`)

### unknown-command (standing)
Any other `do` than a command of the program is refused with `unknown_command`.
- create, show, start, close, reopen, list, set_priority, journal, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, search, archive, unarchive, set_estimate, load, set_role, protect, set_limit, merge: are known, so it does not concern them
- bulk: is known; an unknown `do` inside `change` is `bad_value`
- add_sprint, plan, sprint: are known, so it does not concern them
- close_sprint: is known, so it does not concern it
- watch, unwatch, inbox: are known, so it does not concern them
- remove_user: is known, so it does not concern it
- rename_label: is known, so it does not concern it

### unknown-item (standing)
A command naming an item that does not exist is refused with `unknown_item`.
- create: refused so for a `parent` that does not exist, also the number the new item would get (since "Parts")
- show, start, close, reopen, set_priority, journal, edit, add_label, remove_label, assign, block, unblock, archive, unarchive, set_estimate: refused so (`block` and `unblock` for `item` and for `blocker`, also when nothing would change)
- set_parent: refused so for `item` and for `parent`; `null` names no item
- merge: refused so for `item` and for `into`; when both are the same number it is `bad_value` instead, also for one that does not exist
- list, add_user, search, load, set_role, protect, set_limit: do not concern them, they name no item
- bulk: refused so for a number in `items` (or in a field of `change`), with `item` the number of that step; with no items no command is given, so a number in a field of `change` is not looked up
- plan: refused so
- add_sprint, sprint: do not concern them, they name no item
- close_sprint: does not concern it, it names no item
- watch, unwatch: refused so
- inbox: does not concern it, it names no item
- remove_user: does not concern it, it names no item
- rename_label: does not concern it, it names no item

### first-entries (standing)
Every command that only reads and whose answer has a list, also those added later, can carry `first`, a whole number of at least 1 (`2.0` is the whole number 2). Any other value (0, negative, a fraction, not a number) is refused with `bad_value`, also when the list is empty or shorter, and before `unknown_item` or `wrong_state`. With `first`, the list in the answer holds only its first so many entries, in its usual order and after any filtering; a shorter list stays whole. When an answer has several lists, each is cut so ("Blocking" gave `show` a second list). Lists inside an entry, such as the values in `journal`, are not cut. Without it, the list is whole. All else in the answer stays the same: other fields are worked out as without `first`.
- create, start, close, reopen, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, archive, unarchive, set_estimate, set_role, protect, set_limit, merge: do not concern them, they change something
- show: cuts `labels`, keeping the first in alphabetical order, and `blocked_by`, keeping the smallest numbers. (Its answer had no list until "Titles and labels" added `labels`.)
- list: cuts `items`, after the `state` filter
- search: cuts `items`, after all conditions
- journal: cuts `entries`, so it keeps the newest; this can split the entries of one command
- load: does not concern it, it only reads but its answer has no list
- bulk: does not concern it, it changes something
- add_sprint, plan: do not concern them, they change something
- sprint: cuts `items`; `hours` and `progress` are of all items of the sprint
- close_sprint: does not concern it, it changes something
- watch, unwatch: do not concern them, they change something
- inbox: cuts `notices`, so it keeps the newest; this can split the notices of one command
- remove_user: does not concern it, it changes something
- rename_label: does not concern it, it changes something

## Items

### states
An item is in one of the states `open`, `doing`, `done`. (`doing` was added by "Starting work".)

### item-fields (standing)
An item has the fields `item` (its number), `title`, `state`, `priority` (added by "Priorities"), `labels` (added by "Titles and labels"), `assignee` (added by "Users"), `blocked_by` (added by "Blocking"), `parent` (added by "Parts"), `sprint` (added by "Sprints"), `archived` (true or false, added by "Archive") and `estimate` (hours, added by "Estimates"). A later requirement may add fields, under the names it gives.
- create: sets all eleven, `parent` as given or `null`, `sprint` `null`, `labels` and `blocked_by` empty, `assignee` `null`, `archived` false, `estimate` 0
- show: answers them
- start, close, reopen: change `state`
- set_parent: changes `parent`; it and `create` can change `state` of other items (see `parts-reopen`)
- list, search: answer `item`, `title`, `state` and `priority`, not `labels`, `assignee`, `blocked_by`, `parent`, `sprint`, `archived` or `estimate` (see `item-lists`)
- edit: changes `title`
- add_label, remove_label: change `labels`
- set_priority: changes `priority`
- assign: changes `assignee`
- block, unblock: change `blocked_by`
- archive, unarchive: change `archived`; `unarchive` also `assignee` when that of a removed user (see `removed-assignee`)
- set_estimate: changes `estimate`
- load: changes no item; reads `assignee`, `state`, `estimate` and `archived`
- add_user, set_role, protect, set_limit: do not concern them, they touch no item
- journal: does not answer them, only the changes to them
- merge: changes `labels` of `into`, `state` and `blocked_by` of `item`, `parent` of the parts of `item` and `blocked_by` of the items waiting for it
- bulk: changes what the command in `change` changes
- plan: changes `sprint`
- add_sprint: does not concern it, it touches no item
- sprint: changes no item; reads `sprint`, `state`, `estimate`, `archived` and the fields of `item-lists`
- close_sprint: changes `sprint` of the items that are not done
- watch, unwatch: change no item; who watches an item is not a field of it, so `show` does not answer it and it is not journaled
- inbox: changes no item
- remove_user: changes `assignee` of the items of the user that are not archived (see `remove-user`)
- rename_label: changes `labels` of the items that are not archived (see `rename-label`)

### show-all-fields (standing)
`show` answers every field an item has, also those that later requirements add, under the names given there.
- create: the fields it sets are all shown
- show: this is its answer
- start, close, reopen: the `state` they change is shown
- set_priority: the `priority` it changes is shown
- edit: the `title` it changes is shown
- add_label, remove_label: the `labels` they change are shown
- assign: the `assignee` it changes is shown
- block, unblock: the `blocked_by` they change is shown
- set_parent: the `parent` it changes is shown
- archive, unarchive: the `archived` they change is shown, and the `assignee` that `unarchive` clears
- set_estimate: the `estimate` it changes is shown
- load: does not concern it, it changes no item
- add_user, set_role, protect, set_limit: do not concern them, they change no item
- list, search: do not concern them, they have their own fields (see `item-lists`)
- journal: does not concern it, it answers changes, not the item
- merge: the fields it changes are shown
- bulk: the fields it changes are shown
- plan: the `sprint` it changes is shown
- add_sprint, sprint: do not concern them, they change no item
- close_sprint: the `sprint` it changes is shown
- watch, unwatch, inbox: do not concern them, they change no item (who watches is no field, see `item-fields`)
- remove_user: the `assignee` it changes is shown
- rename_label: the `labels` it changes are shown

### added-names (standing)
This is about something a later command adds under a name of its own (a title is not such a name; a label is one, added by "Titles and labels"; a user is one, added by "Users"). White space around the name is dropped; a name that is then empty or longer than 12 characters is refused with `bad_value`.
- create: does not concern it, it adds only a title
- show, list, journal: do not concern them, they add nothing (`state` of `list` is a fixed value, not a name: it is taken exactly as sent)
- search: adds nothing, but carries the name of a label and of a user, so both are checked the same way (more than 12 characters are refused); `text` is not a name, `state` is taken exactly as sent
- start, close, reopen, archive, unarchive: do not concern them, they add nothing under a name
- set_priority: does not concern it, it sets a number, not a name
- edit: does not concern it, a title is not such a name
- add_label: the label is such a name, so more than 12 characters are refused
- remove_label: carries the name of a label, so it is checked the same way: more than 12 characters are refused, not accepted as a label that is not there
- add_user: the user is such a name, so it is stripped and more than 12 characters are refused
- assign: carries the name of a user, so it is checked the same way (see `user-values`); `null` is no name and is not checked
- block, unblock, set_parent: do not concern them, they name items by number and add nothing under a name
- set_estimate: does not concern it, it sets a number, not a name
- load: carries the name of a user, so it is checked the same way (see `user-values`)
- set_role: `user` is checked so; `role` is a fixed value, not a name: it is taken exactly as sent
- protect: adds nothing and carries no name
- set_limit: carries the name of a user, so it is checked the same way (see `user-values`); `limit` is a number, not a name
- every command: `by` carries the name of a user and is checked so (see `by-field`)
- merge: does not concern it, it names items by number; the labels it copies are checked already
- bulk: the names in `change` are checked by its command, so not at all with no items
- add_sprint: the sprint is such a name, so it is stripped and more than 12 characters are refused (see `sprint-values`)
- plan, sprint: carry the name of a sprint, so it is checked the same way; `null` in `plan` is no name and is not checked
- close_sprint: carries the names of sprints, so `sprint` and `into` are checked the same way; `null` in `into` is no name
- watch, unwatch, inbox: carry the name of a user, so it is checked the same way (see `user-values`)
- remove_user: carries the name of a user, so it is checked the same way (see `user-values`)
- rename_label: `name` is the name of a label and `label` carries one, so more than 12 characters are refused in both

### create
`{"do": "create", "title": "..."}` creates an item in the state `open` with priority 3 and answers `item`, its number: 1, 2, 3, ... in the order of creation.

### title
This holds for `create` and `edit`. White space around a title is dropped. A title that is then empty is refused with `bad_value`. A title has no length limit.

### show
`{"do": "show", "item": n}` answers the fields of item n. It can carry `first` (see `first-entries`), which shortens `labels` and `blocked_by`.

### start
`{"do": "start", "item": n}` changes the state of item n from `open` to `doing`. When it is not `open`, it is refused with `wrong_state`. It is accepted also when the item waits for items that are not done (see `blocked`; refused until "Urgency and waiting"). An archived item is refused with `archived` instead. ("Archive" added this exception: an archived item takes no command that names it, see `archived-frozen`.)

### close
`{"do": "close", "item": n}` changes the state of item n from `open` or `doing` to `done`. When it is already `done`, it is refused with `wrong_state`. (`doing` added by "Starting work".) An archived item is refused with `archived` instead. ("Archive" added this exception: an archived item takes no command that names it, see `archived-frozen`.)

### reopen
`{"do": "reopen", "item": n}` changes the state of item n from `done` to `open`. When it is not `done` (so also when it is `doing`), it is refused with `wrong_state`.

### list
`{"do": "list"}` answers `items`, a list with `{"item": n, "title": "...", "state": "...", "priority": p}` for all items that are not archived ("Archive"), ordered as `item-lists` says. ("Priorities" added `priority` and replaced the order by number.) It can carry `state` (see `list-state`) and `first` (see `first-entries`), which narrow which items are in it.

### list-state
`list` can carry `state`, one of `open`, `doing`, `done`, and then lists only the items in that state that are not archived, ordered as `item-lists` says (by number until "Priorities"). Any other value is refused with `bad_value`. Without `state`, all items that are not archived are listed. (Added by "Starting work".)

### priority
The priority of an item is a whole number from 1 to 5; 5 is the most urgent and comes first in lists, 1 is the least urgent. A new item has priority 3. ("Urgency and waiting" turned the order around, as 1 was the most urgent before; the priorities items have stayed as they were.)

### set-priority
`{"do": "set_priority", "item": n, "priority": p}` sets the priority of item n to p, in every state of the item, also when p is its priority already. p is a whole number from 1 to 5 (`2.0` is the whole number 2); any other value (0, 6, a fraction, not a number) is refused with `bad_value`. An archived item is refused with `archived` instead. ("Archive" added this exception: an archived item takes no command that names it, see `archived-frozen`.)

### set-answers-before (standing)
Every command whose name begins with `set_`, also those added later, answers `before`: the value that was valid until this command (also when the new value is the same).
- create, show, start, close, reopen, list, journal, edit, add_label, remove_label, add_user, assign, block, unblock, search, archive, unarchive, load, protect, merge: do not concern them, their names do not begin with `set_`
- set_priority: `before` is the item's previous priority
- set_parent: `before` is the item's previous `parent`, `null` for none
- set_estimate: `before` is the item's previous `estimate`
- set_role: `before` is the user's previous role
- set_limit: `before` is the user's previous limit, `null` for none
- bulk: does not concern it, its name does not begin with `set_`; also a `set_` command given by it answers no `before`
- add_sprint, plan, sprint: do not concern them, their names do not begin with `set_`
- close_sprint: does not concern it, its name does not begin with `set_`
- watch, unwatch, inbox: do not concern them, their names do not begin with `set_`
- remove_user: does not concern it, its name does not begin with `set_`
- rename_label: does not concern it, its name does not begin with `set_`

### percentages (standing)
A percentage in any answer, also in those added later, is a whole number, rounded down (2 of 3 is 66). When there is nothing of which it could be a part (the whole is 0), it is 100.
- create, show, start, close, reopen, list, set_priority, journal, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, search, archive, unarchive, set_estimate, set_role, protect, set_limit, merge: do not concern them, their answers hold no percentage
- load: `share` is such a percentage
- bulk: does not concern it, its answer holds no percentage
- add_sprint, plan: do not concern them, their answers hold no percentage
- sprint: `progress` is such a percentage
- close_sprint: does not concern it, its answer holds no percentage
- watch, unwatch, inbox: do not concern them, their answers hold no percentage
- remove_user: does not concern it, its answer holds no percentage
- rename_label: does not concern it, its answer holds no percentage

### item-lists (standing)
Every list of items in any answer, also in those added later, shows exactly `item`, `title`, `state` and `priority` for each item and is sorted by priority, 5 first (the most urgent, see `priority`; 1 was first until "Urgency and waiting"), and within the same priority by number. A list of bare item numbers, such as `blocked_by`, is not such a list: "Blocking" asks for numbers, smallest first.
- create, start, close, reopen, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, archive, unarchive, set_estimate, load, set_role, protect, set_limit, merge: do not concern them, their answers hold no list
- show: does not concern it, `labels` is a list of labels and `blocked_by` a list of numbers, not of items
- journal: does not concern it, `entries` is a list of changes, not of items
- list, search: `items` is such a list, without archived items (see `archived-hidden`); `first` cuts it after sorting
- bulk: does not concern it, its answer holds no list
- add_sprint, plan: do not concern them, their answers hold no list
- sprint: `items` is such a list, without archived items; done items are in it
- close_sprint: does not concern it, its answer holds no list
- watch, unwatch: do not concern them, their answers hold no list
- inbox: does not concern it, `notices` is a list of things that happened, not of items
- remove_user: does not concern it, its answer holds no list
- rename_label: does not concern it, its answer holds no list

### edit
`{"do": "edit", "item": n, "title": "..."}` changes the title of item n, under the rule `title`, in every state of the item. (Added by "Titles and labels".) An archived item is refused with `archived` instead. ("Archive" added this exception: an archived item takes no command that names it, see `archived-frozen`.)

### labels
The field `labels` of an item is a list of labels, each at most once, in alphabetical order (the order of the characters' code points), at first empty. (Added by "Titles and labels".)

### label-values (standing)
Wherever a command carries a label, also in commands added later, white space around it is dropped and it is changed to lower case. A label that is then empty is refused with `bad_value`, as is one longer than 12 characters (see `added-names`). (Added by "Titles and labels".)
- add_label, remove_label, search: `label` is read so
- create, show, start, close, reopen, list, set_priority, journal, edit, add_user, assign, block, unblock, set_parent, archive, unarchive, set_estimate, load, set_role, protect, set_limit, merge: do not concern them, they carry no label
- bulk: a `label` in `change` is read so by its command; with no items no command is given, so it is not checked
- add_sprint, plan, sprint: do not concern them, they carry no label
- close_sprint: does not concern it, it carries no label
- watch, unwatch, inbox: do not concern them, they carry no label
- remove_user: does not concern it, it carries no label
- rename_label: `label` and `name` are read so

### add-label
`{"do": "add_label", "item": n, "label": "..."}` adds the label to item n, in every state of the item. When the item has it already, the command is accepted and changes nothing. An archived item is refused with `archived` instead. ("Archive" added this exception: an archived item takes no command that names it, see `archived-frozen`.)

### remove-label
`{"do": "remove_label", "item": n, "label": "..."}` removes the label from item n, in every state of the item. When the item does not have it, the command is accepted and changes nothing. An archived item is refused with `archived` instead. ("Archive" added this exception: an archived item takes no command that names it, see `archived-frozen`.)

### rename-label
`{"do": "rename_label", "label": "outside", "name": "garden"}` replaces the label `label` by the label `name` on every item that is not archived and has `label`, in every state of the item. An item that already had `name` has it once. Archived items stay as they are, also after they are unarchived later. Both fields are read as `label-values` says. When no item changes (no item has `label`, or both are the same label) it is accepted; there is no error for a label no item has. It answers no further field. (Added by "Renaming labels".)

## Users

### user-values (standing)
Wherever a command carries the name of a user, also in commands added later, white space around it is dropped. Upper and lower case are kept and count, so `Ann` and `ann` are two names. A name that is then empty or longer than 12 characters is refused with `bad_value` (see `added-names`). (Added by "Users".)
- add_user, assign, load, set_role, set_limit: `user` is read so; `null` in `assign` means nobody
- search: `assignee` is read so; `null` means items without an assignee
- create, show, start, close, reopen, list, set_priority, journal, edit, add_label, remove_label, block, unblock, set_parent, archive, unarchive, set_estimate, protect, merge: carry no user but `by`
- every command: `by` is read so; `null` means none (see `by-field`)
- bulk: a `user` in `change` is read so by its command; with no items no command is given, so it is not checked
- add_sprint, plan, sprint: carry no user but `by`; how sprint names are read is in `sprint-values`
- close_sprint: carries no user but `by`
- watch, unwatch, inbox: `user` is read so
- remove_user: `user` is read so
- rename_label: carries no user but `by`

### unknown-user (standing)
A command naming a user that does not exist is refused with `unknown_user`, also when the item has that value or nothing would change. `null` names nobody and is never refused so. (Added by "Users".)
- assign, load, set_role, set_limit: refused so
- search: refused so for `assignee`, also when no item would be listed anyway
- add_user: does not concern it, it names the user to be made
- create, show, start, close, reopen, list, set_priority, journal, edit, add_label, remove_label, block, unblock, set_parent, archive, unarchive, set_estimate, protect, merge: name no user but in `by`
- every command: refused so for `by` (see `by-field`)
- bulk: refused so as the command it gives, with `item`; with no items no command is given, so a user in `change` is not looked up
- add_sprint, plan, sprint: name no user but in `by`
- close_sprint: names no user but in `by`
- watch, unwatch, inbox: refused so for `user`
- remove_user: refused so for `user`
- rename_label: names no user but in `by`

### add-user
`{"do": "add_user", "user": "ann"}` adds the user, under the rule `user-values`. When there is a user of that name already (compared after dropping white space), it is refused with `exists`. At the start there are no users. The name of a removed user can be added again ("Removing users", see `remove-user`).

### assign
`{"do": "assign", "item": n, "user": "ann"}` sets the field `assignee` of item n to the user's name, in every state of the item. `"user": null` sets it to `null`, which means nobody; a new item has `null`. Assigning what the item has already is accepted and changes nothing. An archived item is refused with `archived` instead. ("Archive" added this exception: an archived item takes no command that names it, see `archived-frozen`.)

### remove-user
`{"do": "remove_user", "user": "ann"}` removes the user. `user` is read as `user-values` says; a user that does not exist is refused with `unknown_user`. Every item assigned to the user that is not archived, in any state, gets `assignee` `null` and keeps its state and all else. Archived ones stay as they are (see `removed-assignee`). The user's role, limit, inbox and everything they watched (also archived items) are gone. Afterwards the name names no user. It can be added again with `add_user`; that is a new user (a `member`, no limit, an empty inbox, watching nothing, no items). Journal entries are history and keep the name, in `by`, `from` and `to`. It answers no further field. (Added by "Removing users".)

### removed-assignee
An archived item that was assigned to a removed user keeps the name in `assignee` as long as it is archived, also when the name is added again. When it is unarchived, its `assignee` becomes `null` in the same command (journaled and noticed like any change), so that it never belongs to a user who does not exist or to a new user of the same name. (Added by "Removing users": such items stay as they are, and a new user has nothing of the old one.)

## Blocking

### blocked-by
The field `blocked_by` of an item is the list of the numbers of the items it waits for, each at most once, smallest first, at first empty. (Added by "Blocking".)

### block
`{"do": "block", "item": n, "blocker": m}` says that item n has to wait for item m: it adds m to `blocked_by` of n. m can be in any state, and n can be `open` or `doing` (a `doing` item stays `doing`). When n waits for m already, the command is accepted and changes nothing, also when n is `done`. Otherwise, when n is `done`, it is refused with `wrong_state`. When n or m is archived, it is refused with `archived` instead, also when n waits for m already. ("Archive" added this exception: an archived item takes no command that names it, see `archived-frozen`.)

### unblock
`{"do": "unblock", "item": n, "blocker": m}` removes m from `blocked_by` of n, in every state of the item. When n does not wait for m, the command is accepted and changes nothing. An archived item is refused with `archived` instead. ("Archive" added this exception: an archived item takes no command that names it, see `archived-frozen`.)

### blocked (standing)
As long as an item waits for an item that is not `done`, no command, also none added later, may change its state to `done`; such a command is refused with `blocked`. It may become `doing` ("Urgency and waiting" allowed this; before, that was refused too). Only the items in its own `blocked_by` count, not those they wait for in turn. An item that is `done` already keeps its state when it gets such a blocker or a blocker is reopened, unless `parts-reopen` opens it because it is also above an unfinished part ("Parts"). What counts is the state the command itself sets, also when `parts-reopen` would open the item again; whether a blocker is `done` counts after `parts-reopen`.
- close: refused so, also for a `doing` item
- start: does not concern it, a waiting item may be `doing`
- set_parent: does not concern it, it can only change states to `open`
- reopen: does not concern it, it changes states only to `open`
- create: does not concern it, a new item is `open` and waits for nothing; what it reopens becomes `open`
- block, unblock: do not concern them, they change no state
- show, list, journal, set_priority, edit, add_label, remove_label, add_user, assign, search, set_estimate, load, set_role, protect, set_limit: do not concern them, they change no state
- archive, unarchive: do not concern them, they change no state; an archived blocker is `done` and counts so
- merge: accepted also when `item` waits for unfinished items, as it stops waiting by the same command; it sets no other state
- bulk: each step is refused so, as its command; so the order of `items` counts (closing a blocker first lets the waiting item be closed after it)
- add_sprint, plan, sprint: do not concern them, they change no state
- close_sprint: does not concern it, it changes no state
- watch, unwatch, inbox: do not concern them, they change no state
- remove_user: does not concern it, it changes no state
- rename_label: does not concern it, it changes no state

### no-cycle (standing)
No item may, directly or over other items, wait for itself, whatever the states of the items are. A command that would bring this about, also one added later, is refused with `cycle`.
- block: refused so, also for `blocker` equal to `item`
- unblock: does not concern it, it only removes
- create: does not concern it, nothing waits for a new item and it waits for nothing
- set_parent: does not concern it, it does not change `blocked_by` (parts have `no-part-of-itself`)
- show, start, close, reopen, list, set_priority, journal, edit, add_label, remove_label, add_user, assign, search, archive, unarchive, set_estimate, load, set_role, protect, set_limit: do not concern them, they do not change `blocked_by`
- merge: refused so, when `into` waits for `item`, directly or over others, as `into` would then wait for itself
- bulk: each step is refused so, as its command
- add_sprint, plan, sprint: do not concern them, they do not change `blocked_by`
- close_sprint: does not concern it, it does not change `blocked_by`
- watch, unwatch, inbox: do not concern them, they do not change `blocked_by`
- remove_user: does not concern it, it does not change `blocked_by`
- rename_label: does not concern it, it does not change `blocked_by`

## Parts

### parent
The field `parent` of an item is the number of the item it is a part of, or `null`, which means none. An item has at most one parent and can have many parts. A part of an item here means an item whose `parent` it is. (Added by "Parts".)

### set-parent
`{"do": "set_parent", "item": n, "parent": m}` makes item n a part of item m, in every state of both; `"parent": null` takes it out. It answers `before` (see `set-answers-before`). Setting the parent the item has already is accepted and changes nothing. `create` can carry `parent` with the same meaning; without it the parent is `null`. When n or m is archived, it is refused with `archived` instead, also when nothing would change. ("Archive" added this exception: an archived item takes no command that names it, see `archived-frozen`.)

### no-part-of-itself (standing)
No item may, directly or over other items, be a part of itself. A command that would bring this about, also one added later, is refused with `cycle`. This is apart from `no-cycle`: only `parent` links count here, only `blocked_by` there.
- set_parent: refused so, also for `parent` equal to `item`
- create: does not concern it, a new item has no parts
- show, start, close, reopen, list, set_priority, journal, edit, add_label, remove_label, add_user, assign, block, unblock, search, archive, unarchive, set_estimate, load, set_role, protect, set_limit: do not concern them, they do not change `parent`
- merge: refused so, when `into` is a part of `item`, directly or over others
- bulk: each step is refused so, as its command
- add_sprint, plan, sprint: do not concern them, they do not change `parent`
- close_sprint: does not concern it, it does not change `parent`
- watch, unwatch, inbox: do not concern them, they do not change `parent`
- remove_user: does not concern it, it does not change `parent`
- rename_label: does not concern it, it does not change `parent`

### open-parts (standing)
No command, also none added later, may change an item's state to `done` while one of its parts is not `done`; it is refused with `open_parts`. This counts the states as they are after `parts-reopen`. (An item that is already `done` is not refused but reopened.)
- close: refused so
- start, reopen: do not concern them, they set no item to `done`
- archive, unarchive: do not concern them, they change no state; an archived part is `done` and counts so
- create, set_parent: do not concern them, they close nothing (see `parts-reopen`)
- show, list, journal, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, search, set_estimate, load, set_role, protect, set_limit: do not concern them, they change no state
- merge: does not concern it, `item` has no parts left when it becomes `done`
- bulk: each step is refused so (closing a whole before its part is refused, the part first is accepted)
- add_sprint, plan, sprint: do not concern them, they change no state
- close_sprint: does not concern it, it changes no state
- watch, unwatch, inbox: do not concern them, they change no state
- remove_user: does not concern it, it changes no state
- rename_label: does not concern it, it changes no state

### parts-reopen (standing)
Whenever any command, also one added later, leads to a `done` item having a part that is not `done`, that item becomes `open`, and so does every item above it (its parent, the parent's parent, and so on to the top), whatever its state was, so a `doing` one becomes `open` too. This is part of the command: it is not refused for it, and it is journaled; but when one of the items it would open is archived, the whole command is refused with `archived` ("Archive", see `archived-frozen`). Waiting for a reopened item does not by itself change an item's state (see `blocked`); an item that waits for it and is also above it is reopened like any other. Without a `done` item with an unfinished part nothing is reopened (reopening a part of a `doing` item leaves it `doing`).
- create: a new part of a `done` item reopens it; refused if that would reach an archived item
- set_parent: putting an item that is not `done` under a `done` item reopens that one (refused if that would reach an archived item); taking a part out reopens and closes nothing
- reopen: reopening a part of a `done` item reopens that one; refused if that would reach an archived item
- start: does not concern it, it starts an `open` item, so no item above it is `done`
- close: does not concern it, it only makes an item `done`, and is refused by `open-parts` when that item has an unfinished part
- show, list, journal, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, search, archive, unarchive, set_estimate, load, set_role, protect, set_limit: do not concern them, they change no state and no `parent`
- merge: does not concern it, the parts move to `into`, which is not `done`, so nothing above it is
- bulk: happens in each step, as part of it
- add_sprint, plan, sprint: do not concern them, they change no state and no `parent`
- close_sprint: does not concern it, it changes no state and no `parent`
- watch, unwatch, inbox: do not concern them, they change no state and no `parent`
- remove_user: does not concern it, it changes no state and no `parent`
- rename_label: does not concern it, it changes no state and no `parent`

## Journal

### journal
`{"do": "journal", "item": n}` answers `entries`, the journal of item n: a list of `{"field": name, "from": old, "to": new, "by": user}`, for example `{"field": "state", "from": "open", "to": "doing", "by": "ann"}`. `by` is the `by` of the command that caused the entry, read as `user-values` says (white space dropped), or `null` when it had none; every entry has it, also those for items changed indirectly, and whether protection was on or off ("Protection"). The values of `from` and `to` are those `show` gives. It is ordered as `happened-newest-first` and `journal-records` say, can carry `first` (see `first-entries`), and is empty for an item that was never changed. (Added by "Journal".)

### journal-records (standing)
Every change of any field that `show` gives, by whatever command and also in fields added later, is one entry in the journal of that item (also when the command names another item). The value before the whole command is compared with the value after it: a field that has the same value again gets no entry, also if it differed in between. The entries of one command that changes several fields of an item stand together, in the alphabetical order of the field names. Creating an item writes nothing to its journal.
- create: writes nothing to the new item; one `state` entry for each other item it reopens (see `parts-reopen`)
- start, close: one `state` entry
- reopen: one `state` entry, also in each item that is reopened with it
- set_parent: one `parent` entry in the journal of `item`, none when the parent stays the same; one `state` entry in each item it reopens
- set_priority: one `priority` entry, none when the priority is the same as before
- edit: one `title` entry, none when the title (after dropping white space) is the same as before
- add_label, remove_label: one `labels` entry with the whole list before and after, none when nothing changes
- assign: one `assignee` entry, none when the assignee stays the same
- block, unblock: one `blocked_by` entry in the journal of `item` (none in that of `blocker`) with the whole list before and after, none when nothing changes
- archive, unarchive: one `archived` entry; `unarchive` also an `assignee` one when the assignee was removed (see `removed-assignee`)
- set_estimate: one `estimate` entry, none when the estimate stays the same
- add_user, set_role, protect, set_limit: change no item, so write nothing
- show, list, journal, search, load: change nothing, so write nothing
- a refused command: changes nothing, so writes nothing
- merge: `blocked_by` and `state` entries in `item` (no `blocked_by` one when it waited for nothing), a `labels` entry in `into` when it gets a new label, a `parent` entry in each part of `item`, a `blocked_by` entry in each item that waited for it
- bulk: it is one command, so each changed field of an item gets one entry, from before the whole `bulk` to after it
- plan: one `sprint` entry, none when the sprint stays the same
- add_sprint: changes no item, so writes nothing
- sprint: changes nothing, so writes nothing
- close_sprint: one `sprint` entry in each item it moves, none in the done items, which keep their sprint
- watch, unwatch: change no item, so write nothing
- inbox: changes nothing, so writes nothing
- remove_user: one `assignee` entry in each item that loses its assignee, none in archived ones; watching, inbox, role and limit are no item fields and are not journaled
- rename_label: one `labels` entry with the whole list before and after in each item whose labels change, none when `label` and `name` are the same; none in archived items

### happened-newest-first (standing)
Every list of things that happened, in any answer, also in those added later, begins with what the last command did; what earlier commands did follows, the older the later.
- create, show, start, close, reopen, list, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, search, archive, unarchive, set_estimate, load, set_role, protect, set_limit, merge: do not concern them, their answers hold no such list (`items` is a list of items, see `item-lists`; `labels` is in alphabetical order, `blocked_by` in order of number)
- journal: `entries` is such a list
- bulk: does not concern it, its answer holds no list
- add_sprint, plan, sprint: do not concern them, their answers hold no such list
- close_sprint: does not concern it, its answer holds no such list
- watch, unwatch: do not concern them, their answers hold no list
- inbox: `notices` is such a list (see `notices`)
- remove_user: does not concern it, its answer holds no list
- rename_label: does not concern it, its answer holds no list

## Search

### search
`{"do": "search", "text": "door", "label": "outside", "state": "open", "assignee": "ann"}` answers `items`, a list of all items that are not archived ("Archive") and meet all the conditions given, shown and ordered as `item-lists` says. Each of the four can be left out; without any, all items that are not archived are listed. It only reads, so it can carry `first` (see `first-entries`). (Added by "Search".)

### search-conditions
`text`: the title contains it anywhere, without regard to upper and lower case (compared case-folded); it is taken as sent, white space included, has no length limit, and an empty one matches every title. `label`: the item has this label, read as `label-values` says. `state`: the item is in this state; as in `list-state`, any value but `open`, `doing`, `done` is refused with `bad_value`. `assignee`: the item's `assignee` is this user, read as `user-values` says, and a user that does not exist is refused with `unknown_user`; `null` means the items without an assignee.

## Archive

### archive
`{"do": "archive", "item": n}` puts item n away: it sets its field `archived` to true. The item must be `done`, otherwise it is refused with `wrong_state`. An archived item is refused with `archived` (see `archived-frozen`). (Added by "Archive".)

### unarchive
`{"do": "unarchive", "item": n}` brings item n back: it sets `archived` to false; the state stays `done`. The `assignee` stays too, except that of a removed user, which becomes `null` ("Removing users", see `removed-assignee`). When the item is not archived, it is refused with `wrong_state`.

### archived-hidden (standing)
An archived item appears in no list of items, search, count or sum, also not in those added later; only `show` and `journal` of it still give it. The notices in `inbox` still carry its number, as they tell what happened and are not such a list ("Watching"). Its number stays taken. The numbers in `blocked_by` and `parent` of other items are fields of those items and stay, also in their journals.
- list, search: leave it out, before `first` cuts
- show, journal: give it
- create: does not concern it, a new item still gets the next number, counting archived ones
- start, close, reopen, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, archive, unarchive, set_estimate, set_role, protect, set_limit, merge: do not concern them, their answers hold no list, count or sum
- load: leaves it out of `hours`, `count` and the hours of all items that `share` is taken of
- bulk: does not concern it, its answer holds no list, count or sum
- add_sprint, plan: do not concern them, their answers hold no list, count or sum
- sprint: leaves it out of `items`, `hours` and `progress`
- close_sprint: does not concern it, its answer holds no list, count or sum
- watch, unwatch: do not concern them, their answers hold no list, count or sum
- inbox: keeps the notices about an archived item: they tell what happened and are not a list of items, search, count or sum; so archiving itself is noticed
- remove_user: does not concern it, its answer holds no list, count or sum
- rename_label: does not concern it, its answer holds no list, count or sum

### archived-frozen (standing)
Every command, also those added later, that names an archived item or would change it in any way (also indirectly, as by `parts-reopen`) is refused with `archived`, directly before `wrong_state`. The exceptions are `unarchive`, and `show` and `journal`, which only give it. It is refused also when the command would change nothing. An item is named by any field of a command that holds an item number.
- create: refused for an archived `parent`, and when `parts-reopen` would open an archived item
- show, journal: excepted, they answer for an archived item
- unarchive: excepted
- start, close, reopen, set_priority, edit, add_label, remove_label, assign, archive, set_estimate: refused for an archived `item`; `reopen` also when `parts-reopen` would open an archived item above
- block, unblock: refused for an archived `item` or `blocker`
- set_parent: refused for an archived `item` (also with `null`) or `parent`, and when `parts-reopen` would open an archived item. Taking a part out of an archived item by naming only the part is accepted: it does not change the archived item
- list, add_user, search, load, set_role, protect, set_limit: do not concern them, they name no item and change none
- merge: refused for an archived `item` or `into`, and when a part of `item` or an item waiting for it is archived, as it would be changed; so also when `item` or `into` is `done`, which answers `archived` and not `wrong_state`
- bulk: each step is refused as its command, judged by what was archived before that step (so `unarchive` can be given by it, and `archive` of the same item twice is refused); with no items no command is given, so an archived item named in `change` is not refused
- plan: refused for an archived `item`, also with `null` or the sprint it has
- add_sprint, sprint: do not concern them, they name no item and change none
- close_sprint: does not concern it, it names no item, and it moves only items that are not done, so never an archived one
- watch, unwatch: refused for an archived `item`, also when nothing would change (watching started before stays)
- inbox: does not concern it, it names no item
- remove_user: does not concern it, it names no item and leaves archived items as they are, so it is never refused with `archived`
- rename_label: does not concern it, it names no item and leaves archived items as they are, so it is never refused with `archived`

### archived-counts-as-done (standing)
For the items that wait for it (by `blocked_by` or as the item it is a part of), an archived item counts as `done`.
- close: an archived blocker or part does not stop it
- start: does not concern it, no blocker or part stops it (since "Urgency and waiting")
- create, show, reopen, list, set_priority, journal, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, search, archive, unarchive, set_estimate, load, set_role, protect, set_limit, merge: do not concern them, they do not ask whether a blocker or part is done beyond what `blocked`, `open-parts` and `parts-reopen` say
- bulk: does not concern it beyond its commands
- add_sprint, plan, sprint: do not concern them, they do not ask whether a blocker or part is done
- close_sprint: does not concern it, it does not ask whether a blocker or part is done; an archived item is `done` and keeps its sprint
- watch, unwatch, inbox: do not concern them, they do not ask whether a blocker or part is done
- remove_user: does not concern it, it does not ask whether a blocker or part is done
- rename_label: does not concern it, it does not ask whether a blocker or part is done

## Estimates

### set-estimate
`{"do": "set_estimate", "item": n, "hours": h}` sets the field `estimate` of item n to h, in every state of the item, also when h is its estimate already; it answers `before` (see `set-answers-before`). h is a whole number of at least 0, without upper limit (`2.0` is the whole number 2); any other value (negative, a fraction, not a number) is refused with `bad_value`. An archived item is refused with `archived`. A new item has `estimate` 0. (Added by "Estimates".)

### load
`{"do": "load", "user": "ann"}` answers `hours`, `count` and `share` for the user, read as `user-values` says; a user that does not exist is refused with `unknown_user`. It only reads. `hours` is the sum of the estimates of the items assigned to the user, without done ones (see `done-hours`). `count` is the number of items assigned to the user that are not done, also those with estimate 0. `share` is the percentage (see `percentages`) that `hours` is of the same sum over all items, assigned to anyone or to nobody; when that sum is 0, it is 100, also for a user with no items. Archived items are in none of these (see `archived-hidden`). (Added by "Estimates".)

### done-hours (standing)
The hours of a done item count nowhere: not in any sum and not towards any limit, also not in sums and limits added later. The item keeps its `estimate`, and it counts again when the item is no longer done.
- load: `hours` and both sides of `share` leave done items out
- set_estimate: accepted for a done item and `show` gives the value, but it counts nowhere while the item is done, so it is never refused with `sprint_full` then (the limit of `set-limit` counts items that are `doing`)
- show, journal: give the `estimate` of a done item as it is, this is not a sum
- close, archive: the item's hours no longer count (an archived item is done)
- merge: the hours of `item` no longer count; its estimate is not added to that of `into`
- reopen: the hours of the item, and of those reopened with it, count again
- create, set_parent: what `parts-reopen` opens counts again
- unarchive: does not concern it, the item stays done
- start, list, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, search, set_role, protect, set_limit: do not concern them, they hold no sum or limit of hours and make no item done or not done
- add_sprint: does not concern it, a new sprint has no items
- plan: a done item adds no hours, so it can be planned into a full sprint
- sprint: `hours` leaves done items out, although they stay in `items` and count in `progress` ("Sprints" asks for the sum of the estimates and did not change this rule)
- bulk: does not concern it beyond its commands
- close_sprint: the hours of done items stay in the closed sprint and are not added to `into`
- watch, unwatch, inbox: do not concern them, they hold no sum or limit of hours and make no item done or not done
- remove_user: does not concern it, it holds no sum or limit of hours and makes no item done or not done
- rename_label: does not concern it, it holds no sum or limit of hours and makes no item done or not done

## Protection

### roles
Every user has a role, `member` or `guest`. A new user is a `member`. (Added by "Protection".)

### set-role
`{"do": "set_role", "user": "ann", "role": "guest"}` gives the user that role and answers `before`, the previous role (see `set-answers-before`), also when the role stays the same. `user` is read as `user-values` says; a user that does not exist is refused with `unknown_user`. `role` is `guest` or `member`, taken exactly as sent; anything else is refused with `bad_value`.

### protect
`{"do": "protect", "on": true}` switches protection on, `"on": false` switches it off. Switching to what it is already is accepted. At the start it is off. Like any command that is not only for reading, it needs a member in `by` while protection is on; so when there is no member left then, it cannot be switched off.

### protection (standing)
While protection is on, every command that is not only for reading, also those added later, must have a `by` that names a user with the role `member`; otherwise (no `by`, `null`, a guest, no such user, not a usable name) it is refused with `not_allowed`, directly after `unknown_command`. The exceptions are `create`, `watch` and `unwatch`, which guests may use too; they still need a `by` that names a user ("Watching" added `watch` and `unwatch` to the exceptions). The role is the one the user has before the command. A new command is for members only unless a requirement says otherwise.
- create: needs a member or a guest
- start, close, reopen, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, archive, unarchive, set_estimate, set_role, protect, set_limit: need a member (with no member, `add_user` is refused too)
- show, list, journal, search, load: do not concern them, they only read; anyone or nobody may give them
- merge: needs a member
- bulk: needs a member, whatever `change` is
- add_sprint, plan: need a member
- sprint: does not concern it, it only reads
- close_sprint: needs a member
- watch, unwatch: need a member or a guest; `user` can be someone other than `by`
- inbox: does not concern it, it only reads
- remove_user: needs a member; the member may remove themself, and the last member can be removed (then, as after `set_role`, nobody can do what needs a member)
- rename_label: needs a member

### by-field (standing)
Every command, also those added later, can carry `by`, the name of the user who gives it; without it or with `null` nobody is named. It is a user name like any other, with protection on or off and also for commands that only read: it is read as `user-values` says (`bad_value`), and a user that does not exist before the command is refused with `unknown_user`, in its place in `error-order` (so after `bad_value` and `unknown_item`, before `exists`, `archived` and `wrong_state`). While protection is on, `not_allowed` comes before both for the commands it concerns. A refused command changes nothing. (Added by "Protection".)
- create, start, close, reopen, set_priority, edit, add_label, remove_label, assign, block, unblock, set_parent, archive, unarchive, set_estimate, set_role, protect, set_limit: read `by` so; it is noted in the journal entries they cause (see `journal`)
- add_user: reads `by` so; a user cannot name itself as `by` while being added
- show, list, journal, search, load: read `by` so, and do nothing else with it
- merge: reads `by` so; it is noted in the journal entries it causes
- bulk: its own `by` counts for all steps and is noted in their journal entries; a `by` inside `change` is ignored. An unknown `by` is found in the first step, after that step's `bad_value` and `unknown_item`, so the answer has `item`; with no items it is `unknown_user` without `item`
- add_sprint, plan: read `by` so; `plan` notes it in the journal entry
- sprint: reads `by` so, and does nothing else with it
- close_sprint: reads `by` so; it is noted in the journal entries it causes
- watch, unwatch: read `by` so, and do nothing else with it (they write no journal entry)
- inbox: reads `by` so, and does nothing else with it: `user` says whose notices are answered, and may differ from `by`
- remove_user: reads `by` so; `by` may be the user being removed; it is noted in the journal entries it causes
- rename_label: reads `by` so; it is noted in the journal entries it causes

## Limits on work

### set-limit
`{"do": "set_limit", "user": "ann", "limit": 2}` sets how many items assigned to the user may be `doing` at the same time, and answers `before`, the previous limit (see `set-answers-before`), also when it stays the same. `limit` is a whole number of at least 0, without upper limit (`2.0` is the whole number 2), or `null` for no limit; anything else is refused with `bad_value`. `user` is read as `user-values` says; a user that does not exist is refused with `unknown_user`. A new user has no limit. It changes no item, also when the limit is below the number the user is doing already. (Added by "Limits on work".)

### too-much-work (standing)
No command, also none added later, may raise the number of a user's items that are `doing` when that number is then above the user's limit; it is refused with `too_much_work`, directly after `open_parts`. Each user is counted apart, over the items whose `assignee` is that user; the number before the whole command is compared with the number after it, `parts-reopen` included. A command that leaves the number as it is or lowers it is not refused for it, also while the user is above the limit. Items without an assignee have no limit.
- start: refused so
- assign: refused so when it gives a `doing` item to a user at or above the limit; assigning what the item has already is accepted
- close, reopen: do not concern them, they make no item `doing`
- create, set_parent: do not concern them, what they reopen becomes `open`, which only lowers the number
- set_limit: does not concern it, it changes no item
- archive, unarchive: do not concern them, an archived item is `done`
- add_user: does not concern it, a new user has no items
- show, list, journal, set_priority, edit, add_label, remove_label, block, unblock, search, set_estimate, load, set_role, protect: do not concern them, they change no state and no `assignee`
- merge: does not concern it, it makes no item `doing` and changes no `assignee`
- bulk: each step is refused so, the numbers compared before and after that step
- add_sprint, plan, sprint: do not concern them, they change no `state` and no `assignee`
- close_sprint: does not concern it, it changes no `state` and no `assignee`
- watch, unwatch, inbox: do not concern them, they change no `state` and no `assignee`
- remove_user: does not concern it, items without an assignee have no limit, and no user gets an item
- rename_label: does not concern it, it changes no `state` and no `assignee`

## Merging

### merge
`{"do": "merge", "item": n, "into": m}` is for two items that turned out to be the same. The same number twice is refused with `bad_value`. Both items must be `open` or `doing`; when one is `done`, it is refused with `wrong_state` (an archived one with `archived`, see `archived-frozen`). Then, as one command: m gets the labels of n in addition to its own; every part of n becomes a part of m; every item that has n in its `blocked_by`, whatever its state, has m there instead (once, also if it had m already), and keeps its state; `blocked_by` of n becomes empty; n becomes `done`. Nothing else changes: n keeps its `title`, `priority`, `labels`, `assignee`, `estimate` and `parent` (the item n is a part of does not count as waiting for it here); m keeps its `state`, `blocked_by`, `parent` and all other fields, and does not take over what n waited for. n is not archived and can be reopened like any `done` item, which brings nothing back. When the result would have an item waiting for itself or being a part of itself (see `no-cycle`, `no-part-of-itself`), it is refused with `cycle`. It answers no further field. (Added by "Merging".)

## Many at once

### bulk
`{"do": "bulk", "items": [3, 1], "change": {"do": "set_priority", "priority": 1}}` gives the command in `change` once for each number in `items`, one after the other in the order of `items`, as if the field `item` with that number was added to `change` (replacing an `item` there). It answers `{"ok": true}`. Each step is checked and takes effect like that command on its own, and sees what the steps before did; a number listed twice is given twice. With no items it is accepted and changes nothing, and the values in `change` are not checked. When a step is refused, the whole `bulk` is refused and changes nothing; the answer is the error of that step with the additional field `item`, its number: `{"ok": false, "error": "wrong_state", "item": 1}`. Only the first refused step is answered. For the journal the whole `bulk` is one command. (Added by "Many at once".)

### bulk-change (standing)
`change` can be every command, also one added later, that has a field `item` and does not only read. Any other `do` (a reading command, one without `item`, `bulk` itself, an unknown one) is refused with `bad_value`, also with no items. A refusal of `change` itself has no field `item`.
- start, close, reopen, set_priority, edit, add_label, remove_label, assign, block, unblock, set_parent, archive, unarchive, set_estimate, merge: can be given
- show, journal: cannot, they only read
- list, search, load: cannot, they only read and have no `item`
- create, add_user, set_role, protect, set_limit: cannot, they have no `item`
- bulk: cannot, it has `items`, not `item`
- plan: can be given
- sprint: cannot, it only reads
- add_sprint: cannot, it has no `item`
- close_sprint: cannot, it has no `item`
- watch, unwatch: can be given (`user` stands in `change`)
- inbox: cannot, it only reads and has no `item`
- remove_user: cannot, it has no `item`
- rename_label: cannot, it has no `item`

## Sprints

### add-sprint
`{"do": "add_sprint", "sprint": "may", "capacity": 40}` adds a sprint, a period of work with room for `capacity` hours. `capacity` is a whole number of at least 0, without upper limit (`2.0` is the whole number 2); anything else is refused with `bad_value`. A name already in use by a sprint, open or closed ("Closing sprints"), (compared as `sprint-values` reads it) is refused with `exists`. Sprints have names of their own: a user may have the same one. At the start there are no sprints. It answers no further field. (Added by "Sprints".)

### sprint-values (standing)
Wherever a command carries the name of a sprint, also in commands added later, white space around it is dropped; upper and lower case are kept and count. A name that is then empty or longer than 12 characters is refused with `bad_value` (see `added-names`).
- add_sprint, plan, sprint: `sprint` is read so; `null` in `plan` means none
- create, show, start, close, reopen, list, set_priority, journal, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, search, archive, unarchive, set_estimate, load, set_role, protect, set_limit, merge: carry no sprint
- bulk: a `sprint` in `change` is read so by its command; with no items it is not checked
- close_sprint: `sprint` and `into` are read so; `null` in `into` means none
- watch, unwatch, inbox: carry no sprint
- remove_user: carries no sprint
- rename_label: carries no sprint

### unknown-sprint (standing)
A command naming a sprint that does not exist, also one added later, is refused with `unknown_sprint`, directly after `unknown_user`. A closed sprint counts as not existing for every command but `sprint` (see `closed-sprint`; added by "Closing sprints"). `null` names no sprint.
- plan: refused so, also for a closed sprint, also when the item is in it
- sprint: refused so only for a name no sprint has, not for a closed one
- add_sprint: does not concern it, it names the sprint to be made; the name of a closed one is `exists`
- create, show, start, close, reopen, list, set_priority, journal, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, search, archive, unarchive, set_estimate, load, set_role, protect, set_limit, merge: name no sprint
- bulk: refused so as the command it gives, with `item`; with no items a sprint in `change` is not looked up
- close_sprint: refused so for `sprint` and for `into`; `null` in `into` names none
- watch, unwatch, inbox: name no sprint
- remove_user: names no sprint
- rename_label: names no sprint

### plan
`{"do": "plan", "item": n, "sprint": "may"}` sets the field `sprint` of item n to the sprint's name, in every state of the item. `"sprint": null` sets it to `null`, which means none; a new item has `null`. Planning into the sprint the item is in already is accepted and changes nothing. An item is in at most one sprint. An archived item is refused with `archived`. It answers no further field.

### sprint-report
`{"do": "sprint", "sprint": "may"}` answers `items`, the list of the items in the sprint (see `item-lists`), `hours`, the sum of their estimates without done ones (see `done-hours`), and `progress`, the percentage (see `percentages`) of its items that are done, counted in items, not hours; 100 for a sprint without items. Archived items are in none of these (see `archived-hidden`). It only reads, so it can carry `first`. It answers for a closed sprint too ("Closing sprints"), from the items that have it then.

### close-sprint
`{"do": "close_sprint", "sprint": "may", "into": "june"}` ends the sprint `sprint`. Its items that are not done (`open` or `doing`) get `into` as their `sprint`, or no sprint when `into` is `null`; they keep their state. Its done items keep it. `sprint` and `into` being the same name (as `sprint-values` reads them) is refused with `bad_value`, also when there is no such sprint. Either name being no open sprint is refused with `unknown_sprint`. It answers no further field. (Added by "Closing sprints".)

### closed-sprint (standing)
A closed sprint stays closed. `sprint` still answers it and its name stays taken, but for every other command, also those added later, naming it is `unknown_sprint`. This is about commands that name it: an item that is done in it keeps the field, and commands on that item work as before. When such an item is not done again, it is in the closed sprint and counts in its `sprint` answer, and `sprint-full` still holds with the capacity of that sprint. (Added by "Closing sprints".)
- sprint: answers it
- add_sprint: its name is `exists`
- plan: `unknown_sprint` for it; an item in it can be planned into an open sprint or `null`
- close_sprint: `unknown_sprint` for it as `sprint` (so a sprint is closed only once) and as `into`
- bulk: as the command it gives
- show, journal: give it as the `sprint` of an item and in its entries, they name no sprint
- reopen, create, set_parent: name no sprint; an item they reopen stays in the closed sprint, refused with `sprint_full` as for an open one
- start, close, list, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, search, archive, unarchive, set_estimate, load, set_role, protect, set_limit, merge: do not concern them, they name no sprint
- watch, unwatch, inbox: do not concern them, they name no sprint
- remove_user: does not concern it, it names no sprint
- rename_label: does not concern it, it names no sprint; it renames on items in a closed sprint too

### sprint-full (standing)
No command, also none added later, may raise the sum of the estimates in a sprint when that sum is then above the sprint's capacity; it is refused with `sprint_full`, directly after `too_much_work`. The sum is that of `hours` in `sprint-report`, so done (and archived) items do not count (see `done-hours`). The sum before the whole command is compared with the sum after it, `parts-reopen` included. A sum equal to the capacity is allowed. A command that leaves the sum as it is or lowers it is not refused for it. Each sprint is counted apart; items without a sprint have no capacity.
- plan: refused so; taking an item out never is
- set_estimate: refused so
- reopen, create, set_parent: refused so when the items they reopen bring back too many hours (a new item itself is in no sprint)
- start, close, archive, merge: do not concern them, they never make a done item not done, move no item between sprints and change no estimate
- unarchive: does not concern it, the item stays done
- add_sprint: does not concern it, a new sprint has no items
- show, list, journal, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, search, load, set_role, protect, set_limit, sprint: do not concern them, they change no state, `estimate` or `sprint`
- bulk: each step is refused so, the sums compared before and after that step
- close_sprint: refused so when the items moved would fill `into` above its capacity; then nothing is moved and the sprint stays open. With `null` it is never refused so
- watch, unwatch, inbox: do not concern them, they change no state, `estimate` or `sprint`
- remove_user: does not concern it, it changes no state, `estimate` or `sprint`
- rename_label: does not concern it, it changes no state, `estimate` or `sprint`

## Watching

### watch
`{"do": "watch", "item": n, "user": "ann"}` makes the user watch item n, in every state of the item; `{"do": "unwatch", ...}` stops it. `user` is read as `user-values` says; a user that does not exist is refused with `unknown_user`. Watching an item watched already, or unwatching one not watched, is accepted and changes nothing. An archived item is refused with `archived`. Watching is only ended by `unwatch` and by removing the user ("Removing users"): `merge` does not move the watchers of `item` to `into`, and archiving keeps them. (Added by "Watching".)

### notices (standing)
Every entry written to the journal of an item (see `journal-records`), by whatever command, also one added later and also indirectly, gives one notice `{"item": n, "field": name}` to each user watching item n at that time, except the user who is `by` of that command (read as `user-values` says). Nothing from before the watching is noticed; notices stay after `unwatch`, until the user is removed ("Removing users"). A command without entries gives none. `bulk` is one command, so its notices are those of its entries.
- create, start, close, reopen, set_priority, edit, add_label, remove_label, rename_label, assign, block, unblock, set_parent, archive, unarchive, set_estimate, merge, plan, close_sprint, bulk: their entries are noticed (`create` only those of the items it reopens)
- show, list, journal, search, load, sprint, inbox, add_user, set_role, protect, set_limit, add_sprint, watch, unwatch: write no entry, so give no notice
- remove_user: its entries are noticed to the watchers of those items, not to the removed user, who watches nothing any more

### inbox
`{"do": "inbox", "user": "ann"}` answers `notices`, the list of all notices of the user (see `notices`). The notices of the last command come first (see `happened-newest-first`); those of one command stand in the order of the item numbers, and those of one item in the alphabetical order of the fields, as in the journal. It only reads, so reading removes nothing and it can carry `first`. Removing the user drops the notices ("Removing users"). A user that does not exist is refused with `unknown_user`.

## Design

### layout
`main.py` does input and output only. `tracker.py` holds the items, the users with their roles and limits, the sprints with their capacities and which are closed, the protection switch and one method per command, registered by name in `Tracker`. `journal.py` holds the journal entries, works out what changed and keeps the notices; who watches which item is in `Tracker._watchers`, and the archived items whose assignee was removed are in `Tracker._left_behind` (see `removed-assignee`). `waiting.py` holds the rules `archived-frozen` (for changes), `blocked`, `no-cycle`, `no-part-of-itself`, `open-parts`, `parts-reopen`, `too-much-work` and `sprint-full`, and the sum of hours (`counted_hours`). `bulk` is a method of `Tracker` too (see `bulk-by-steps`). Tests are in `tests/`; the empty `conftest.py` lets them import from the project folder.

### refusal
A command refuses by raising `Refused(code)`; `Tracker.handle` turns it into the answer, with any further fields the refusal carries (only `item`, see `bulk`). Each command checks values, then existence (`unknown_item`, `unknown_user`, `unknown_sprint`, `exists`), then state, and changes something only after the last check, which gives `error-order` and `refused-answer`. The exceptions are `not_allowed` and what concerns `by` (see `by-and-protection`), `archived` (see `archived-by-lookup`), `cycle`, `blocked`, `open_parts`, `too_much_work` and `sprint_full` (see `waiting-by-comparison`).

### list-commands
A command that only reads and answers a list is also entered in `Tracker._list_names` with the names of its lists. `Tracker` then checks `first` and cuts each of them, so the command itself does nothing for `first-entries`.

### explicit-list-fields
`show` copies the whole stored item, so new item fields appear there by themselves. Every list of items is built by `item_list`, which sorts it and picks its fields by name (see `item-lists`), so new fields appear there only when a requirement says so.

### journal-by-comparison
`Tracker._run` takes what `_show` gives for every item before and after each command (for `bulk` around all its steps), and `journal.Journal.record` writes the differences, each with the command's `by`. So a command only changes items and does nothing for `journal-records`, and fields that `show` works out rather than stores are covered too. It calls `_show` directly, so `first` never cuts what is compared. `_show` answers a deep copy, so that values changed in place are still noticed. `Journal.record` gets the watchers and makes the notices from the entries it writes, so a new command does nothing for `notices`. A field missing on one side counts as `null`. The price is that each command takes time in proportion to the number of items.

### waiting-by-comparison
`Tracker._perform_allowed` copies the items, users, limits, sprints, closed sprints, protection switch, watchers and `_left_behind` before each command (`Tracker._undone_on_refusal`), and afterwards calls `waiting.settle`, which reopens what `parts-reopen` asks for and tells whether the result is allowed; if not, it puts the copy back and refuses. So no command checks `cycle`, `blocked`, `open_parts`, `too_much_work` or `sprint_full` or reopens items above others itself, commands added later are covered, and `cycle`, `blocked`, `open_parts`, `too_much_work` and `sprint_full` come last. `settle` gets each user's limit and each sprint's capacity for this. The limits are in `Tracker._limits`, beside the roles in `Tracker._users`, and are copied and put back too. `settle` also answers `archived` when an archived item was changed (other than as `unarchived_forms` allows); it asks that first, so `reopen_upwards` must end on a cycle of parts. Because the journal compares after this, the reopening is journaled. `settle` notes which states the command changed before it reopens, so that a command which closes an item with unfinished parts is refused instead of silently undone. State that a later requirement adds beside these must be copied and put back there too.

### archived-by-lookup
Every command finds items with `Tracker._find`, which notes their numbers. When the command succeeds or raises `wrong_state`, and a noted item was archived, `Tracker` answers `archived` and undoes it, unless the command is in `TAKE_ARCHIVED`. So a new command does nothing for `archived-frozen`, as long as it looks up all items it names or would change with `_find` before its state check (`merge` does so for the parts and waiting items of `item`, see `Tracker._find_dependents`). `close_sprint` does not look up the items it moves: they are not done, so never archived. `rename_label` goes only through `Tracker._unarchived_items` and looks up none. `remove_user` does not look up the items of the user either, as it names none: `Tracker._unassign` leaves the archived ones as they are and notes them for `unarchive` (see `removed-assignee`). Every list, count and sum of items is made from `Tracker._unarchived_items` (see `archived-hidden`). Every sum of hours, and every limit on them, is worked out with `counted_hours`, which leaves out done items (see `done-hours`).

### by-and-protection
No command does anything for `protection` or `by-field`, except `bulk`: it hands its own `by` to every step and, as there may be no step, checks the user itself (`Tracker._bulk`). `Tracker._check_allowed` runs before anything else about a known command; commands not in `ONLY_READING` are protected, and need a member unless `ALLOWED_ROLES` names more roles, so a new command that changes something is covered by itself, and a new reading one must be added to `ONLY_READING`. `Tracker._perform_by_user` gives `unknown_user` for `by`, replacing success and every error of the command but those in `BEFORE_UNKNOWN_USER`.

### shared-helpers
`CONDITIONS` names each condition on listed items with how its value is read and tested; `list` (only `state`) and `search` (all four) filter with it, and `read_state` reads `state` for both. `read_whole` checks every value that must be a whole number in a range. `percentage` works out every percentage (see `percentages`). `Tracker._find_in_state` finds an item that must be in certain states. `Tracker._set` changes one field of an item and answers `before`; the `set_` commands on items use it. `read_limit` reads `limit`. `Tracker._find_parent` reads `parent` for `create` and `set_parent`. `clean_label` reads every label (`label-values`) and builds on `clean_name`, which does `added-names` for any name and reads user names (`user-values`). `read_name_or_none` also lets `null` through (`assignee`, `by`, `sprint` of `plan`, `into` of `close_sprint`); `Tracker._put_under_name` sets such a name on an item (`assign`, `plan`). `Tracker._check_open_sprint` refuses with `unknown_sprint` for a missing or closed sprint and is what a command naming a sprint uses; `Tracker._check_sprint` lets a closed one through, for `sprint` alone. `waiting.in_sprint` picks the items of a sprint, for `sprint`, its capacity and `close_sprint`. `read_role` reads `role`. `Tracker._check_user` refuses with `unknown_user`. `Tracker._combine` adds values to or removes them from a sorted list field (`labels`, `blocked_by`). `Tracker._replace` replaces one value of a sorted list field by another (`rename_label`, `merge`). `Tracker._hand_over` moves the parts and the waiting items of one item to another (`merge`). `Tracker._change_watchers` reads `item` and `user` for `watch` and `unwatch`.

### inbox-dropped-by-comparison
The notices are in `Journal`, which is not copied for undoing, and a command can still be refused after it has run (unknown `by`). So no command drops an inbox itself: `Tracker._run` compares the user names before and after an accepted command and calls `Journal.forget` for those that are gone. All other things of a removed user are dropped by `Tracker._remove_user`; state that a later requirement keeps per user must be dropped there too.

### bulk-by-steps
`Tracker._bulk` runs each step through `Tracker._perform_allowed`, as a single command is run, so every rule on a command holds for the steps without code of its own, and wraps all of them in one `_undone_on_refusal`. `Tracker._run` does not pass `bulk` itself through `_perform_allowed`: the rules would be applied again to the whole, and the items the last step named would count as named by `bulk`. Which commands `change` can be follows from `ONLY_READING` and `WITHOUT_ITEM`; a new command with `item` that changes something is covered by itself, a new one without `item` must be added to `WITHOUT_ITEM`.
