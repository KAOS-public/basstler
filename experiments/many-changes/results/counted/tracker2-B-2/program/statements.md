# Statements

## Program

### protocol (standing)
`python3 main.py` reads one JSON object per line from standard input and writes one JSON object per line to standard output: the answer to that command, written and flushed before the next line is read. The field `do` names the command. Every command has the fields it needs, with the right JSON type; this need not be checked.
- create, show, start, close, reopen, list, set_priority, journal, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, search, archive, unarchive, set_estimate, load, set_role, protect, set_limit, merge, bulk, add_sprint, plan, sprint, close_sprint, watch, unwatch, inbox, remove_user, rename_label: one line in, one answer line out

### in-memory
Everything is kept in memory; nothing outlives the program. Only the Python standard library is used.

## Answers and errors

### answer-shape (standing)
An accepted command answers `{"ok": true}` plus exactly the fields named for that command. A refused command answers `{"ok": false, "error": "<code>"}`; only bulk adds a field to that, `item` (see bulk-refused; added by the requirement on many at once).
- create: adds `item`
- show: adds every field of the item
- start: adds nothing
- close: adds nothing
- reopen: adds nothing
- list: adds `items`
- set_priority: adds `before`
- journal: adds `entries`
- edit, add_label, remove_label: add nothing
- add_user, assign, block, unblock: add nothing
- set_parent: adds `before`
- search: adds `items`
- archive, unarchive: add nothing
- set_estimate: adds `before`
- load: adds `hours`, `count`, `share`
- set_role: adds `before`
- protect: adds nothing
- set_limit: adds `before`
- merge: adds nothing
- bulk: adds nothing, also when the command in `change` would add `before`; refused for one item it adds `item`
- add_sprint, plan: add nothing
- sprint: adds `items`, `hours`, `progress`
- close_sprint: adds nothing
- watch, unwatch: add nothing
- inbox: adds `notices`
- remove_user: adds nothing
- rename_label: adds nothing

### refused-changes-nothing (standing)
A refused command changes nothing at all.
- create: a refused create makes no item and uses up no number
- show: only reads
- start: the state stays as it was
- close: the state stays as it was
- reopen: the state stays as it was
- list: only reads; refused only for a bad `state` or `first`, or an unknown `by` (added by the requirement on protection)
- set_priority: the priority stays as it was
- journal: only reads; refused for a bad `first`, an unknown item or an unknown `by`
- edit: the title stays as it was
- add_label, remove_label: the labels stay as they were
- add_user: a refused add_user adds no user
- assign: the assignee stays as it was
- block, unblock: `blocked_by` stays as it was
- set_parent: `parent` stays as it was, and no item is reopened
- search: only reads; refused for a bad `label`, `state` or `first`, or an unknown `assignee` or `by`
- archive, unarchive: `archived` stays as it was; a refused unarchive (also in a refused bulk) leaves `assignee` too, and a later unarchive still clears a removed one
- set_estimate: `estimate` stays as it was
- load: only reads; refused only for an unknown `user` or `by`
- set_role: the role stays as it was
- protect: protection stays on or off as it was
- every command refused for its `by` (`not_allowed`, `unknown_user`) changes nothing either
- set_limit: the limit stays as it was
- every command refused with `too_much_work` leaves all items, the journal and the numbering as they were
- merge: labels, parents, `blocked_by` and states of all items stay as they were
- bulk: nothing of what it did for earlier items stays, neither in items nor in the journal (see bulk-refused)
- add_sprint: a refused add_sprint adds no sprint
- plan: `sprint` stays as it was
- sprint: only reads
- every command refused with `sprint_full` leaves all items (also `done` ones it would have reopened), the journal and the numbering as they were
- close_sprint: the sprint stays open and every item keeps its `sprint`, also when refused with `sprint_full`
- watch, unwatch: who watches what stays as it was, also in a refused bulk
- inbox: only reads
- remove_user: a refused remove_user removes no user and changes no item, watch, notice, role or limit
- rename_label: the labels of all items stay as they were

### error-order (standing)
When several errors apply to one command, the answer is the first in this order: `unknown_command`, `not_allowed`, `bad_value`, `unknown_item`, `unknown_user`, `unknown_sprint`, `exists`, `archived`, `wrong_state`, `cycle`, `blocked`, `open_parts`, `too_much_work`, `sprint_full` (`unknown_sprint` added directly after `unknown_user` and `sprint_full` directly after `too_much_work` by the requirement on sprints; `too_much_work` added directly after `open_parts` by the requirement on limits; `open_parts` added directly after `blocked` by the requirement on parts; `unknown_user` and `exists` added by the requirement on users; `cycle` and `blocked` by the requirement on blocking, which put `blocked` at the end and `cycle` directly before it; `archived` added directly before `wrong_state` by the requirement on the archive). A later requirement that adds an error says where it stands in this order. `not_allowed` was added directly after `unknown_command` by the requirement on protection.
- create: `bad_value` (for `title`) before `unknown_item` (for `parent`; added by the requirement on parts)
- show: `bad_value` (for `first`) before `unknown_item`; no `wrong_state` (`first` added by the requirement on labels, which gave `show` a list)
- start: `unknown_item` before `wrong_state`; never `blocked` (changed by the requirement on urgency and waiting)
- close: `unknown_item` before `wrong_state` before `blocked` before `open_parts`
- reopen: `unknown_item` before `wrong_state`
- list: `bad_value` (for `state` or `first`) before `unknown_user` (for `by`)
- set_priority: `bad_value` (for `priority`) before `unknown_item`; no `wrong_state`
- journal: `bad_value` (for `first`) before `unknown_item`; no `wrong_state`
- edit: `bad_value` (for `title`) before `unknown_item`; no `wrong_state`
- add_label, remove_label: `bad_value` (for `label`) before `unknown_item`; no `wrong_state`
- add_user: `bad_value` (for `user`) before `exists`
- assign: `unknown_item` before `unknown_user`; no `bad_value`, no `wrong_state`
- block: `unknown_item` (for `item` or `blocker`) before `wrong_state` before `cycle`; no `bad_value`
- unblock: `unknown_item` (for `item` or `blocker`) before `archived` (added by the requirement on the archive)
- set_parent: `unknown_item` (for `item` or `parent`) before `cycle`; no `bad_value`, no `wrong_state`
- search: `bad_value` (for `label`, `state` or `first`) before `unknown_user`; no `unknown_item`
- archive: `unknown_item` before `archived` before `wrong_state`
- unarchive: `unknown_item` before `wrong_state`; never `archived`
- `archived` (requirement on the archive) stands for create, start, close, reopen, set_priority, edit, add_label, remove_label, assign, block, unblock, set_parent, watch and unwatch after `bad_value`, `unknown_item` and `unknown_user` and before `wrong_state`, `cycle`, `blocked` and `open_parts`; show, list, journal, add_user, remove_user, search and inbox never answer it (see archived-refused)
- set_estimate: `bad_value` (for `hours`) before `unknown_item` before `archived`; no `wrong_state` (added by the requirement on estimates)
- load: only `unknown_user`, for `user` or `by` (added by the requirement on estimates)
- set_role: `bad_value` (for `role`) before `unknown_user`
- protect: no error of its own, only those for `by`
- `not_allowed` (see protection) stands for every command that is not only for reading; show, list, journal, search, load, sprint and inbox never answer it
- `unknown_user` for `by` (see by) stands for every command in the place of `unknown_user`, so after `bad_value` and `unknown_item` and before all later ones
- set_limit: `bad_value` (for `limit`) before `unknown_user`
- `too_much_work` (requirement on limits) comes after all other errors but `sprint_full`; of the present commands only start and assign can answer it, and bulk with one of them in `change` (added by the requirement on many at once)
- merge: `bad_value` (the same item twice, so also for a number that names no item) before `unknown_item` (for `item` or `into`) before `unknown_user` (for `by`) before `archived` before `wrong_state` before `cycle`; never `blocked`, `open_parts` or `too_much_work` (added by the requirement on merging)
- bulk: `not_allowed` (for its own `by`), then `bad_value` (for `change`); after that the items in the order of `items`, and the first one refused decides, with the error that comes first for it in this order, also when a later item has an error that stands earlier (added by the requirement on many at once)
- add_sprint: `bad_value` (for `capacity` or `sprint`) before `unknown_user` (for `by`) before `exists`
- plan: `unknown_item` before `unknown_user` (for `by`) before `unknown_sprint` before `archived` before `sprint_full`; no `bad_value`, no `wrong_state`
- sprint: `bad_value` (for `first`) before `unknown_user` (for `by`) before `unknown_sprint`; never `not_allowed`
- `sprint_full` (requirement on sprints) comes after all other errors; create, reopen, set_parent, set_estimate and plan can answer it, and bulk with one of those in `change`
- close_sprint: `bad_value` (the same sprint twice, so also for a name of no sprint or a closed one) before `unknown_user` (for `by`) before `unknown_sprint` (for `sprint` or `into`) before `sprint_full`; no `unknown_item`, `archived` or `wrong_state` (added by the requirement on closing sprints)
- watch, unwatch: `unknown_item` before `unknown_user` (for `user` or `by`) before `archived`; no `bad_value`, no `wrong_state` (added by the requirement on watching)
- inbox: `bad_value` (for `first`) before `unknown_user` (for `user` or `by`); never `not_allowed` (added by the requirement on watching)
- remove_user: only `not_allowed` and `unknown_user` (for `user` or `by`)
- rename_label: `bad_value` (for `label` or `name`) before `unknown_user` (for `by`); no `unknown_item`, `archived` or `wrong_state` (added by the requirement on renaming labels)

### unknown-command
A `do` that names no command is refused with `unknown_command`.

### unknown-item (standing)
A command that names an item which does not exist is refused with `unknown_item`.
- create: applies to `parent`, unless it is absent or `null` (added by the requirement on parts)
- show: applies to `item`
- start: applies to `item`
- close: applies to `item`
- reopen: applies to `item`
- list: does not concern it, it names no item
- set_priority: applies to `item`
- journal: applies to `item`
- edit, add_label, remove_label: apply to `item`
- add_user: does not concern it, it names no item
- assign: applies to `item`
- block, unblock: apply to `item` and to `blocker` (named `by` until the requirement on protection gave `by` another meaning)
- set_parent: applies to `item`, and to `parent` unless it is `null`
- search: does not concern it, it names no item
- archive, unarchive: apply to `item`
- set_estimate: applies to `item`
- load: does not concern it, it names no item
- set_role, protect: do not concern them, they name no item
- set_limit: does not concern it, it names no item
- merge: applies to `item` and to `into`
- bulk: applies to each of `items`, as `item` of the command in `change`; the other fields of `change` as in that command
- plan: applies to `item`
- add_sprint, sprint: do not concern them, they name no item
- close_sprint: does not concern it, it names no item
- watch, unwatch: apply to `item`
- inbox: does not concern it, it names no item
- remove_user: does not concern it, it names no item
- rename_label: does not concern it, it names no item

### unknown-user (standing)
A command that names a user which does not exist is refused with `unknown_user`. `null` in place of a user means nobody and is not refused this way. Every command can name a user in `by` (see by), so this concerns all of them there (added by the requirement on protection). While protection is on, a command that is not only for reading answers `not_allowed` instead for such a `by`.
- create, start, close, reopen, set_priority, edit, add_label, remove_label, block, unblock, set_parent, archive, unarchive, set_estimate, protect: apply to `by`
- show, list, journal: apply to `by`
- add_user: applies to `by`, not to `user`, which it makes; so `by` cannot be the user being added
- assign: applies to `by`, and to `user` unless it is `null`
- search: applies to `by`, and to `assignee` unless it is absent or `null`
- load: applies to `by`, and to `user` unless it is `null`
- set_role: applies to `by` and `user`
- set_limit: applies to `by` and `user`
- merge: applies to `by`
- bulk: applies to `by` of bulk, and to users named in `change` as in that command (see bulk-by)
- add_sprint, plan, sprint: apply to `by`
- close_sprint: applies to `by`
- watch, unwatch, inbox: apply to `by` and `user`
- remove_user: applies to `by` and `user`; a removed user does not exist, so every command refuses the name until it is added again
- rename_label: applies to `by`

### names (standing)
Whenever a command adds something under a name of its own (a title is not such a name), blanks around the name are dropped, and a name that is then empty or longer than 12 characters is refused with `bad_value`.
- create: does not concern it, it adds only a title, which has no length limit (see title)
- show, list: do not concern them, they add nothing
- add_label: applies to `label`; it is measured after trimming and lower-casing, so 12 characters are accepted and 13 refused
- remove_label: does not concern it, it adds nothing; a longer label is one the item cannot have, so it is accepted and changes nothing
- edit: does not concern it, a title is not such a name
- start, close, reopen: do not concern them, they add nothing under a name
- set_priority: does not concern it, it adds nothing
- journal: does not concern it, it adds nothing
- add_user: applies to `user`; it is measured after trimming, and the case is kept
- assign: does not concern it, it adds nothing under a name; a longer name is one no user can have, so it is `unknown_user`
- block, unblock, set_parent: do not concern them, they add nothing under a name
- search: does not concern it, it adds nothing; a `label` of any length is accepted, a longer one than 12 matches no item
- archive, unarchive: do not concern them, they add nothing under a name
- set_estimate, load: do not concern them, they add nothing under a name
- set_role, protect: do not concern them, they add nothing under a name
- set_limit: does not concern it, it adds nothing under a name
- merge: does not concern it, the labels it adds to `into` are already labels of `item`
- bulk: adds nothing itself; names added by the command in `change` follow that command
- add_sprint: applies to `sprint`; it is measured after trimming, and the case is kept
- plan, sprint: do not concern them, they add nothing under a name; a longer name is one no sprint can have, so it is `unknown_sprint`
- close_sprint: does not concern it, it adds nothing under a name
- watch, unwatch, inbox: do not concern them, they add nothing under a name; a longer name is one no user can have, so it is `unknown_user`
- remove_user: does not concern it, it adds nothing
- rename_label: applies to `name`, measured after trimming and lower-casing, also when no item has `label`; not to `label`, under which nothing is added

## Items

### item-fields
An item has a number `item`, a `title`, a `state`, which is `open`, `doing` or `done` (`doing` added by the requirement on starting work), a `priority` (see priority; added by the requirement on priorities), an `assignee` (see assign; added by the requirement on users), `labels` (see labels; added by the requirement on labels), `blocked_by` (see blocked-by; added by the requirement on blocking), `parent` (see parent; added by the requirement on parts), `sprint` (see plan; added by the requirement on sprints), `estimate` (see set-estimate; added by the requirement on estimates) and `archived`, `true` or `false` (see archive; added by the requirement on the archive).

### numbers
Items are numbered 1, 2, 3, ... in the order they are created.

### title
This holds for `create` and `edit`. White space around a title is dropped. A title that is then empty is refused with `bad_value`. There is no length limit.

### create
`{"do": "create", "title": T}` makes an item with title T in the state `open` with priority 3, no labels, no blockers, no assignee (`null`), no parent (`null`), the estimate 0 (added by the requirement on estimates), in no sprint (`null`; added by the requirement on sprints), not archived (`false`) and answers with `item`, its number. It can carry `parent`, the number of an existing item or `null`; the new item is then a part of that item (added by the requirement on parts), and a `done` one is reopened (see done-has-done-parts).
A `parent` that is archived, or that has an archived item above it, is refused with `archived` (see archived-refused; added by the requirement on the archive).

### show-all-fields (standing)
`{"do": "show", "item": N}` answers with every field the item has, under the field's name: `item`, `title`, `state`, `priority`, `labels`, `assignee`, `blocked_by`, `parent`, `archived`, `estimate`, `sprint`, and also every field added later, under the name its requirement gives it (`archived` added by the requirement on the archive).
- create: the fields it sets (`item`, `title`, `state`, `priority`, `labels`, `assignee`, `blocked_by`, `parent`, `archived`, `estimate`, `sprint`) are shown
- show: this is the rule itself; `first` shortens `labels` and `blocked_by` (see first)
- start, close, reopen: the changed `state` is shown
- list: does not concern it, it has its own fields (see item-lists)
- set_priority: the changed `priority` is shown
- journal: does not concern it, it only reads; the journal is not a field of the item and `show` does not give it
- edit: the changed `title` is shown
- add_label, remove_label: the changed `labels` are shown
- add_user: does not concern it, it changes no item
- assign: the changed `assignee` is shown
- block, unblock: the changed `blocked_by` is shown
- set_parent: the changed `parent` is shown, and the changed `state` of reopened items
- search: does not concern it, it has its own fields (see item-lists)
- archive, unarchive: the changed `archived` is shown
- set_estimate: the changed `estimate` is shown
- load: does not concern it, it only reads
- set_role, protect: do not concern them, they change no item; a role is a field of a user, not of an item
- set_limit: does not concern it, it changes no item; a limit is a field of a user, not of an item
- merge: the changed `labels`, `parent`, `blocked_by` and `state` are shown
- bulk: the changes of the command in `change` are shown
- plan: the changed `sprint` is shown
- add_sprint, sprint: do not concern them, they change no item
- close_sprint: the changed `sprint` is shown
- watch, unwatch: do not concern them, they change no item; who watches is not a field of the item and `show` does not give it
- inbox: does not concern it, it only reads
- remove_user: the changed `assignee` is shown; unarchive also shows it where it changes (see unarchive)
- rename_label: the changed `labels` are shown

### start
`{"do": "start", "item": N}` changes the state from `open` to `doing`. From any other state (`doing`, `done`) it is refused with `wrong_state`. A waiting item can be started (see blocked; changed by the requirement on urgency and waiting, before it could not). An archived item changes this: see archived-refused (added by the requirement on the archive).

### close
`{"do": "close", "item": N}` changes the state from `open` or `doing` to `done`. An item already `done` is refused with `wrong_state`. (`doing` added as a source by the requirement on starting work.) A waiting item cannot be closed (see blocked; added by the requirement on blocking). An item with a part that is not done cannot be closed (see open-parts; added by the requirement on parts). An archived item changes this: see archived-refused (added by the requirement on the archive).

### reopen
`{"do": "reopen", "item": N}` changes the state from `done` to `open`. An item that is not `done` (`open` or `doing`) is refused with `wrong_state`. An archived item changes this: see archived-refused (added by the requirement on the archive).

### list
`{"do": "list"}` answers with `items`: one object for every item that is not archived, in the form and order of item-lists (changed from number order and without `priority` by the requirement on priorities). With `state` (see list-state) it holds only some of the items.
Archived items are left out (changed by the requirement on the archive; see archived-hidden).

### list-state
`list` can carry `state`, one of `open`, `doing`, `done`; `items` then holds only the items in that state (`search` takes `state` under the same rule; added by the requirement on search), still in the order of item-lists (changed from number order by the requirement on priorities). Any other value, of any JSON type (also `null` or `""`), is refused with `bad_value`. Without the field, all items that are not archived are listed.

### first (standing)
Every command that only reads and whose answer has a list, also those added later, can carry `first`, a whole number of at least 1. Each list in the answer then holds only its first `first` entries (all of them if it has fewer), after any filtering and in its usual order; all else in the answer stays the same, also anything computed from the whole list. Any other value is refused with `bad_value`: 0, negative numbers, fractions, strings, booleans, `null`. A number written `2.0` is whole and counts as 2. `bad_value` for `first` takes its usual place in error-order, so it comes before `unknown_item`. Commands that change something, or whose answer has no list, ignore `first`.
- create, start, close, reopen, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent: do not concern them, they change something
- show: shortens `labels` and `blocked_by`, each on its own, so the alphabetically first labels and the smallest numbers stay (changed by the requirements on labels and on blocking, which gave items fields that are lists)
- list: shortens `items`, after the `state` filter
- journal: shortens `entries`, so the entries of the latest changes stay (see history-order); the lists in `from` and `to` (labels, `blocked_by`) stay whole
- search: shortens `items`, after all conditions
- archive, unarchive: do not concern them, they change something
- set_estimate: does not concern it, it changes something
- load: does not concern it, its answer has no list (`count` is a number), so `first` is ignored, whatever its value
- set_role, protect: do not concern them, they change something
- set_limit: does not concern it, it changes something
- merge: does not concern it, it changes something
- bulk: does not concern it, it changes something
- sprint: shortens `items`; `hours` and `progress` are still computed from all items of the sprint
- add_sprint, plan: do not concern them, they change something
- close_sprint: does not concern it, it changes something
- watch, unwatch: do not concern them, they change something
- inbox: shortens `notices`, so those of the latest changes stay (see history-order)
- remove_user: does not concern it, it changes something
- rename_label: does not concern it, it changes something

### priority
An item's `priority` is a whole number from 1 to 5; 5 is the most urgent and 1 the least, so 5 comes first in lists (changed from 1 first by the requirement on urgency and waiting, which left the priorities that items have as they are). A new item has priority 3.

### set-priority
`{"do": "set_priority", "item": N, "priority": P}` sets the priority of item N to P, in any state, and answers with `before` (see set-answers-before). P must be a whole number from 1 to 5, otherwise `bad_value`; as with `first`, `2.0` counts as 2 and strings, booleans and `null` are refused. An archived item changes this: see archived-refused (added by the requirement on the archive).

### set-answers-before (standing)
Every command whose name begins with `set_` answers with `before`, the value that was valid until then (also when the new value is the same).
- set_priority: `before` is the item's previous priority
- set_parent: `before` is the item's previous parent, a number or `null`
- create, show, start, close, reopen, list, journal, edit, add_label, remove_label, add_user, assign, block, unblock, search, archive, unarchive: do not concern them, their names do not begin with `set_`
- set_estimate: `before` is the item's previous estimate (by this rule; added by the requirement on estimates)
- load: does not concern it, its name does not begin with `set_`
- set_role: `before` is the user's previous role, `guest` or `member`
- set_limit: `before` is the user's previous limit, a number or `null` (by this rule; added by the requirement on limits)
- protect: does not concern it, its name does not begin with `set_`
- merge: does not concern it, its name does not begin with `set_`
- bulk: does not concern it, its name does not begin with `set_`; with a `set_` command in `change` it still answers only `ok`
- add_sprint, plan, sprint: do not concern them, their names do not begin with `set_`
- close_sprint: does not concern it, its name does not begin with `set_`
- watch, unwatch, inbox: do not concern them, their names do not begin with `set_`
- remove_user: does not concern it, its name does not begin with `set_`
- rename_label: does not concern it, its name does not begin with `set_`

### percentages (standing)
A percentage in any answer is a whole number, rounded down (2 of 3 is 66). When there is nothing of which it could be a part (the whole is 0), it is 100.
- create, show, start, close, reopen, list, set_priority, journal, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, search, archive, unarchive: do not concern them, their answers hold no percentage
- set_estimate: does not concern it, its answer holds no percentage
- load: `share` is such a percentage (see load)
- set_role, protect: do not concern them, their answers hold no percentage
- set_limit: does not concern it, its answer holds no percentage
- merge: does not concern it, its answer holds no percentage
- bulk: does not concern it, its answer holds no percentage
- sprint: `progress` is such a percentage (see sprint)
- add_sprint, plan: do not concern them, their answers hold no percentage
- close_sprint: does not concern it, its answer holds no percentage
- watch, unwatch, inbox: do not concern them, their answers hold no percentage
- remove_user: does not concern it, its answer holds no percentage
- rename_label: does not concern it, its answer holds no percentage

### item-lists (standing)
Every list of items in any answer shows `item`, `title`, `state` and `priority` for each item and is sorted by `priority`, the most urgent first (5, then 4, down to 1; changed from 1 first by the requirement on urgency and waiting), and within the same priority by `item`, smallest first. The field `blocked_by` is not such a list: it holds only numbers, smallest first (added by the requirement on blocking).
- list: `items` is such a list; `state` and `first` apply to it, `first` after sorting
- search: `items` is such a list; its conditions and `first` apply to it, `first` after sorting
- create, show, start, close, reopen, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent: do not concern them, their answers hold no list of items (`labels` and `blocked_by` in `show` are not ones)
- journal: does not concern it, `entries` is a list of changes, not of items
- archive, unarchive: do not concern them, their answers hold no list
- Archived items are in none of these lists (see archived-hidden; added by the requirement on the archive)
- set_estimate, load: do not concern them, their answers hold no list; `estimate` is not shown in lists of items
- set_role, protect: do not concern them, their answers hold no list
- set_limit: does not concern it, its answer holds no list
- merge: does not concern it, its answer holds no list
- bulk: does not concern it, its answer holds no list
- sprint: `items` is such a list; `first` applies to it, after sorting
- add_sprint, plan: do not concern them, their answers hold no list
- close_sprint: does not concern it, its answer holds no list
- watch, unwatch: do not concern them, their answers hold no list
- inbox: does not concern it, `notices` is a list of changes, not of items
- remove_user: does not concern it, its answer holds no list
- rename_label: does not concern it, its answer holds no list

### edit
`{"do": "edit", "item": N, "title": T}` sets the title of item N to T, in any state, under the rule of title. An archived item changes this: see archived-refused (added by the requirement on the archive).

### labels
An item has `labels`, a list of labels without duplicates, in alphabetical (character code) order, empty for a new item.

### add-label
`{"do": "add_label", "item": N, "label": L}` puts L into the labels of item N, in any state. A label that is already there is accepted and changes nothing. L follows label-form and names. An archived item changes this: see archived-refused (added by the requirement on the archive).

### remove-label
`{"do": "remove_label", "item": N, "label": L}` takes L out of the labels of item N, in any state. A label that is not there is accepted and changes nothing. L follows label-form. An archived item changes this: see archived-refused (added by the requirement on the archive).

### label-form (standing)
Wherever a command carries a label, also in commands added later, white space around it is dropped and it is changed to lower case. A label that is then empty is refused with `bad_value`, in its usual place in error-order. The length limit of names holds only where a label is added.
- add_label, remove_label: apply to `label`
- search: applies to `label`, when given
- create, show, start, close, reopen, list, set_priority, journal, edit, add_user, assign, block, unblock, set_parent: do not concern them, they carry no label
- archive, unarchive: do not concern them, they carry no label
- set_estimate, load: do not concern them, they carry no label
- set_role, protect: do not concern them, they carry no label
- set_limit: does not concern it, it carries no label
- merge: does not concern it, it carries no label
- bulk: a label in `change` follows it, through the command there
- add_sprint, plan, sprint: do not concern them, they carry no label
- close_sprint: does not concern it, it carries no label
- watch, unwatch, inbox: do not concern them, they carry no label
- remove_user: does not concern it, it carries no label
- rename_label: applies to `label` and to `name`, which is a label too

### rename-label
`{"do": "rename_label", "label": L, "name": M}` replaces the label L by the label M on all items that have L, in any state (also `done`), except archived ones, which stay as they are (also after a later unarchive they still have L). An item that already has M has it once. L and M follow label-form, M also names (it may be added to items); either one bad is `bad_value`. If no item has L, or M equals L after trimming and lower-casing, it is accepted and changes nothing. It answers with nothing but `ok`.

### add-user
`{"do": "add_user", "user": U}` adds the user U, under the rule of names. A name in use (the same after trimming; upper and lower case differ, so `Ann` and `ann` are two users) is refused with `exists`.

### remove-user
`{"do": "remove_user", "user": U}` removes the user U, found as in assign. Every item assigned to U that is not archived, in any state (also `done`), is assigned to nobody (`null`). Archived items stay as they are: `show` still gives U as their `assignee` (until unarchive, see unarchive). What U watched, U's notices (the inbox), role and limit are gone. The journal keeps the name in older entries, and notices other users were given stay. The name can be added again by add_user; the new user has nothing of the old one: a `member`, no limit, no watches, no notices, no items. U may be the user in `by`. It is accepted also when it removes the last member while protection is on.

### assign
`{"do": "assign", "item": N, "user": U}` sets the field `assignee` of item N to the user U, in any state; U `null` sets it to `null`, which means nobody. White space around U is dropped before the user is looked up, so it is found as it was added; case counts. A string that is then empty names no user (`unknown_user`). An archived item changes this: see archived-refused (added by the requirement on the archive).

### blocked-by
An item has `blocked_by`, the list of the numbers of the items it waits for, without duplicates, smallest first, empty for a new item. A blocker stays in the list when it is done, and counts again when it is reopened. Besides block and unblock, merge changes the list (added by the requirement on merging).

### block
`{"do": "block", "item": N, "blocker": M}` (the field was `by` until the requirement on protection gave `by` another meaning) puts M into `blocked_by` of item N: N has to wait for M. M may be in any state, also `done`. If M is already there it is accepted and changes nothing, even when N is `done`. Otherwise it is refused with `wrong_state` when N is `done` (N `open` or `doing` is accepted), and with `cycle` under no-cycle. It never changes a state: a `doing` item that is given a blocker stays `doing`. An archived item changes this: see archived-refused (added by the requirement on the archive).

### unblock
`{"do": "unblock", "item": N, "blocker": M}` (field renamed from `by`, as in block) takes M out of `blocked_by` of item N, in any state. If M is not there it is accepted and changes nothing. An archived item changes this: see archived-refused (added by the requirement on the archive).

### no-cycle (standing)
No item may wait for itself, directly (M = N) or over other items (a chain through `blocked_by`, whatever the states of the items in it). A command that would cause this is refused with `cycle`.
- block: applies; refused when `blocker` is `item` or waits for it directly or over others
- unblock: does not concern it, it only removes
- set_parent: does not concern it, it does not change `blocked_by` (parts have their own rule, no-part-cycle)
- search: does not concern it, it only reads
- create: does not concern it, a new item waits for nothing
- show, list, journal: do not concern them, they only read
- start, close, reopen, set_priority, edit, add_label, remove_label, add_user, assign: do not concern them, they do not change `blocked_by`
- archive, unarchive: do not concern them, they do not change `blocked_by`; chains through archived items still count
- set_estimate, load: do not concern them, they do not change `blocked_by`
- set_role, protect: do not concern them, they do not change `blocked_by`
- set_limit: does not concern it, it does not change `blocked_by`
- merge: applies; refused when `into` waits for `item`, directly or over others (see merge-cycle)
- bulk: applies through block and merge in `change`; each item is judged with what was done for the earlier ones
- add_sprint, plan, sprint: do not concern them, they do not change `blocked_by`
- close_sprint: does not concern it, it does not change `blocked_by`
- watch, unwatch, inbox: do not concern them, they do not change `blocked_by`
- remove_user: does not concern it, it does not change `blocked_by`
- rename_label: does not concern it, it does not change `blocked_by`

### blocked (standing)
As long as an item waits for an item that is not `done` (one in its own `blocked_by`; the blockers of a `done` blocker do not count), no command, also none added later, may change its state to `done`: it is refused with `blocked`. It may become `doing` (changed by the requirement on urgency and waiting; before, `doing` was refused too). Blocking takes no state away: an item stays `doing` or `done` when it is given a blocker or a blocker is reopened (only done-has-done-parts takes `done` away; added by the requirement on parts).
- start: does not concern it, it changes to `doing`; a waiting item can be started (too-much-work still holds)
- close: refused with `blocked`, also for a `doing` item
- reopen: does not concern it, it changes to `open`; reopening a blocker does not change the items that wait for it
- block, unblock: do not concern them, they change no state
- create: does not concern it, a new item is `open` and waits for nothing
- show, list, journal: do not concern them, they only read
- set_priority, edit, add_label, remove_label, add_user, assign: do not concern them, they change no state
- set_parent: does not concern it, it changes states only to `open`
- search: does not concern it, it only reads
- archive, unarchive: do not concern them, they change no state; an archived blocker is `done`
- set_estimate, load: do not concern them, they change no state
- set_role, protect: do not concern them, they change no state
- set_limit: does not concern it, it changes no state
- merge: `item` becomes `done` also if it waited for items that are not `done`, as it waits for nothing after the command; the items that waited for it keep their state
- bulk: applies through close in `change`, judged item by item (a blocker closed earlier in the same bulk no longer blocks)
- add_sprint, plan, sprint: do not concern them, they change no state
- close_sprint: does not concern it, it changes no state
- watch, unwatch, inbox: do not concern them, they change no state
- remove_user: does not concern it, it changes no state
- rename_label: does not concern it, it changes no state

### search
`{"do": "search", "text": T, "label": L, "state": S, "assignee": U}` answers with `items`: the items that meet all the conditions given, in the form and order of item-lists. Each of the four fields can be left out, and then sets no condition; without any, all items that are not archived are listed. No match gives an empty list.
Archived items are never found (added by the requirement on the archive; see archived-hidden).

### search-text
The title must contain `text` anywhere, without regard to upper and lower case (compared case-folded). `text` is taken as it is, not trimmed; `""` is in every title.

### search-label
One of the item's labels must equal `label`, which follows label-form (the whole label, not a part of it).

### search-state
The item's state must be `state`, under the rule of list-state: any value but `open`, `doing`, `done`, also `null` or `""`, is `bad_value`.

### search-assignee
The item's `assignee` must be the user `assignee`, found as in assign (white space around dropped, case counts; a then empty string is `unknown_user`). `null` asks for the items without an assignee. A user that does not exist is `unknown_user`, also when no item would match anyway.

## Merging

### merge
`{"do": "merge", "item": N, "into": M}` is for two items that turned out to be the same: N is merged into M. N and M must be different (`bad_value`), exist, and neither may be `done` (`wrong_state`; each may be `open` or `doing`). Archived items: see archived-refused. It answers with nothing but `ok`. All of the following happens in this one command:
- M gets the labels of N in addition to its own.
- Every item that is directly a part of N, in any state, becomes a part of M.
- Every item that waits for N, in any state (also `done`, although block would give a `done` item no new blocker), waits for M instead; if it waited for M already, M stays in its `blocked_by` once.
- N no longer waits for anything (`blocked_by` becomes empty).
- N becomes `done`.

Nothing else changes: N keeps its title, labels, priority, assignee, estimate and `parent`; M keeps its title, state, priority, assignee, estimate, `parent` and its own `blocked_by` (it does not take over what N waited for).

### merge-cycle
merge is refused with `cycle` when it would make an item wait for itself or be a part of itself. That is exactly when M waits for N, directly or over other items (whatever their states), or M is a part of N, directly or over other items. It is accepted when N waits for M (N stops waiting) and when N is a part of M. As in no-part-cycle, chains of `parent` and of `blocked_by` are judged separately.

## Many at once

### bulk
`{"do": "bulk", "items": [N, ...], "change": C}` gives the command C for several items, one after the other in the order of `items`: each time as if the field `item` with that number was added to C (a field `item` already in C is replaced). Each sees what was done for the items before it. A number that stands twice is used twice. An empty `items` is accepted and changes nothing (if `change` and `by` are accepted). It answers with nothing but `ok`.

### bulk-change (standing)
C can be any command, also one added later, that has a field `item` and does not only read. Any other C is refused with `bad_value`, without the field `item` in the answer, also when `items` is empty: a command without `item`, one that only reads, an unknown `do`, and bulk itself.
- can be C: start, close, reopen, set_priority, edit, add_label, remove_label, assign, block, unblock, set_parent, archive, unarchive, set_estimate, merge, plan, watch, unwatch (by this rule; added by the requirement on watching)
- cannot be C: show, journal (only read); list, search, load (only read, no `item`); create, add_user, remove_user, set_role, protect, set_limit, bulk, add_sprint, close_sprint (no `item`); sprint (only reads, no `item`); inbox (only reads, no `item`); rename_label (no `item`)

### bulk-refused
When C is refused for one item, the whole bulk command is refused and changes nothing. The answer is the error of that item with the additional field `item`, its number: `{"ok": false, "error": "blocked", "item": 3}`. Errors of bulk itself (`unknown_command`, `not_allowed`, `bad_value` for `change`) have no `item`. A bad value inside C (such as a priority of 9) is an error of the item, so it names the first item, and with empty `items` it is not noticed.

### bulk-by
`by` stands in the bulk command itself and counts for every item; a `by` inside C is ignored. Protection asks bulk itself for a member (`not_allowed`, no `item`). A `by` that names no user, while protection is off, is judged as part of each item's command: the answer is that of the first item, with `item`, and is `unknown_user` unless `bad_value` or `unknown_item` applies to that item. With empty `items` it is `unknown_user` without `item`.

## Estimates

### set-estimate
`{"do": "set_estimate", "item": N, "hours": H}` sets the field `estimate` of item N to H, in any state (also `done`), and answers with `before` (see set-answers-before). `estimate` is a whole number of at least 0, and 0 for a new item. Any other H is refused with `bad_value`; as with `first`, `2.0` counts as 2 and strings, booleans and `null` are refused. There is no upper limit of its own, but the capacity of its sprint holds (see sprint-full; added by the requirement on sprints). A part's estimate is its own: nothing is added up into the items above it. An archived item changes this: see archived-refused.

### done-hours (standing)
The hours of a `done` item count nowhere: not in any sum and not towards any limit, also not in those added later. The item keeps its `estimate` (`show` and `journal` give it), and it counts again when the item is reopened.
- load: `hours` and both sides of `share` leave `done` items out
- show, journal: give the estimate itself, also of a `done` item; that is no sum
- set_estimate: a new estimate of a `done` item adds nothing to its sprint, so it is never `sprint_full`
- create, reopen, set_parent: where they reopen a `done` item, its hours count again in its sprint (see sprint-full)
- close: the hours of the item stop counting in its sprint
- start, list, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, search, archive, unarchive: do not concern them, they change no sum of hours
- set_role, protect: do not concern them, they have no sum of hours and no limit on hours
- set_limit: does not concern it, its limit is on the number of `doing` items, not on hours
- merge: does not concern it, it has no sum or limit; the hours of `item` stop counting as it becomes `done`, and no hours are moved to `into`
- bulk: applies through the command in `change`
- plan: a `done` item adds nothing to the sum of a sprint, so planning it is never `sprint_full`
- sprint: `hours` leaves `done` items out, as the requirement on sprints does not change this rule; they are still in `items` and count for `progress`
- add_sprint: does not concern it, a new sprint has no items
- close_sprint: `done` items are not moved; only the hours of items that are not `done` go to `into`
- watch, unwatch, inbox: do not concern them, they change no sum of hours
- remove_user: does not concern it, it changes no sum of all hours; the hours of the user's items then count for nobody
- rename_label: does not concern it, it changes no sum of hours

### load
`{"do": "load", "user": U}` answers with `hours`, `count` and `share`. U is found as in assign (white space around dropped, case counts; a then empty string or a user that does not exist is `unknown_user`); `null` means nobody and asks for the items without an assignee. `hours` is the sum of the estimates of the items assigned to U that are not `done` (see done-hours). `count` is the number of the items assigned to U that are not `done`, also those with estimate 0. `share` is the percentage (see percentages) that `hours` is of the sum of the estimates of all items that are not `done`, assigned to anybody or nobody; when that sum is 0, it is 100, also for a user without items. Parts and their wholes each count with their own estimate.

## Limits on work

### set-limit
`{"do": "set_limit", "user": U, "limit": L}` sets the limit of user U: how many items assigned to U can be `doing` at the same time (see too-much-work). It answers with `before` (see set-answers-before). L is a whole number of at least 0, or `null` for no limit, which every user has at the start; any other L is refused with `bad_value` (as with `first`, `2.0` counts as 2 and strings and booleans are refused). There is no upper limit. U is found as in assign; a user that does not exist is `unknown_user`. A limit below the present number of `doing` items is accepted and changes no item.

### too-much-work (standing)
No command, also none added later, may raise the number of a user's items that are `doing` when that number is then above the user's limit: it is refused with `too_much_work`. What counts is the number before and after the whole command. A command that does not raise it is not refused, also while the user is above the limit. Items without an assignee have no limit.
- start: refused when the item's assignee already has as many `doing` items as the limit allows, or more; this also holds for a waiting item, which can otherwise be started (see blocked)
- assign: refused when the item is `doing` and the new assignee is another user who has as many `doing` items as the limit allows, or more; assigning the same user again or `null`, or an item that is not `doing`, is not refused
- create: does not concern it, a new item is `open` and has no assignee
- close, reopen: never raise it, they change no state to `doing`
- set_parent: never raises it, it changes states only to `open`
- unarchive: never raises it, an archived item is `done`
- set_limit: does not concern it, it changes no item, so it is accepted also below the present number
- show, list, journal, search, load: do not concern them, they only read
- set_priority, edit, add_label, remove_label, add_user, block, unblock, archive, set_estimate, set_role, protect: do not concern them, they change no state and no assignee
- merge: never raises it, it changes a state only to `done` and no assignee
- bulk: applies, checked after each item, so the answer names the first item that goes above a limit (see bulk-refused); with the commands now possible in `change` this is the same as comparing before and after the whole command
- add_sprint, plan, sprint: never raise it, they change no state and no assignee
- close_sprint: never raises it, it changes no state and no assignee
- watch, unwatch, inbox: never raise it, they change no state and no assignee
- remove_user: never raises it, it only assigns to nobody; the limit goes with the user, and a new user of the name has none
- rename_label: never raises it, it changes no state and no assignee

## Parts

### parent
An item has `parent`, the number of the item it is a part of, or `null` for none, which a new item has unless `create` says otherwise. An item has at most one parent and can have any number of parts.

### set-parent
`{"do": "set_parent", "item": N, "parent": P}` makes item N a part of item P, whatever the states of both, and answers with `before` (see set-answers-before). P `null` makes N a part of nothing. It follows no-part-cycle and done-has-done-parts. The same parent again is accepted and changes nothing. An archived item changes this: see archived-refused (added by the requirement on the archive).

### no-part-cycle (standing)
No item may be a part of itself, directly (P = N) or over other items (a chain of `parent`). A command that would cause this is refused with `cycle`. Chains of `parent` and of `blocked_by` are judged separately: a cycle mixed of both is not refused.
- set_parent: applies
- create: does not concern it, the new item has no parts yet
- search: does not concern it, it only reads
- show, list, journal: do not concern them, they only read
- start, close, reopen, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock: do not concern them, they do not change `parent`
- archive, unarchive: do not concern them, they do not change `parent`
- set_estimate, load: do not concern them, they do not change `parent`
- set_role, protect: do not concern them, they do not change `parent`
- set_limit: does not concern it, it does not change `parent`
- merge: applies; refused when `into` is a part of `item`, directly or over others (see merge-cycle)
- bulk: applies through set_parent and merge in `change`, judged item by item
- add_sprint, plan, sprint: do not concern them, they do not change `parent`
- close_sprint: does not concern it, it does not change `parent`
- watch, unwatch, inbox: do not concern them, they do not change `parent`
- remove_user: does not concern it, it does not change `parent`
- rename_label: does not concern it, it does not change `parent`

### open-parts (standing)
No command, also none added later, may close an item (change its state to `done`) while one of its parts is not `done`: it is refused with `open_parts`. (A part's own parts are then `done` too, see done-has-done-parts.)
- close: refused with `open_parts`
- create, reopen, set_parent: do not concern them, they never make an item `done`; where they give a `done` item a part that is not done, see done-has-done-parts
- start: does not concern it, it changes to `doing`; an item with open parts can be started
- search: does not concern it, it only reads
- show, list, journal: do not concern them, they only read
- set_priority, edit, add_label, remove_label, add_user, assign, block, unblock: do not concern them, they change no state
- archive, unarchive: do not concern them, they change no state; an archived part is `done`
- set_estimate, load: do not concern them, they change no state
- set_role, protect: do not concern them, they change no state
- set_limit: does not concern it, it changes no state
- merge: never refused with it, `item` has no parts when it becomes `done`, as they become parts of `into`
- bulk: applies through close in `change`, judged item by item (parts before their whole are accepted, the other way round is refused)
- add_sprint, plan, sprint: do not concern them, they change no state
- close_sprint: does not concern it, it changes no state of an item
- watch, unwatch, inbox: do not concern them, they change no state
- remove_user: does not concern it, it changes no state
- rename_label: does not concern it, it changes no state

### done-has-done-parts (standing)
Whenever a command, also one added later, leads to a `done` item having a part that is not `done`, the item becomes `open` again (not `doing`), and so do the items it is a part of, all the way up. This is part of that command: it is not refused for it (except with `archived` when an archived item would be reopened, see archived-refused, and with `sprint_full` when the reopened items would put a sprint over, see sprint-full, added by the requirement on sprints; changed by the requirement on the archive, because nothing may change an archived item), the changes are journaled, and blockers do not prevent it. Items that are `open` or `doing` keep their state. Items that only wait (`blocked_by`) for a reopened item are not changed. Nothing closes an item again by itself.
- create: a new part of a `done` item reopens it; refused with `archived` if that would reopen an archived item
- set_parent: giving a `done` item a part that is not done reopens it; taking a part away reopens and closes nothing; refused with `archived` if it would reopen an archived item
- reopen: reopening a part reopens the `done` items above it; refused with `archived` if one of them is archived
- start: never triggers it, it starts only an `open` item, whose wholes are not `done`
- close: never triggers it, see open-parts
- show, list, journal: do not concern them, they only read
- set_priority, edit, add_label, remove_label, add_user, assign, block, unblock: never trigger it, they change no state and no `parent`
- search: does not concern it, it only reads
- archive, unarchive: never trigger it, they change no state and no `parent`
- set_estimate, load: never trigger it, they change no state and no `parent`
- set_role, protect: never trigger it, they change no state and no `parent`
- set_limit: never triggers it, it changes no state and no `parent`
- merge: never triggers it, `into` and so all items above it are not `done`
- bulk: applies after each item
- add_sprint, plan, sprint: never trigger it, they change no state and no `parent`
- close_sprint: never triggers it, it changes no state and no `parent`
- watch, unwatch, inbox: never trigger it, they change no state and no `parent`
- remove_user: never triggers it, it changes no state and no `parent`
- rename_label: never triggers it, it changes no state and no `parent`

## Archive

### archive
`{"do": "archive", "item": N}` sets `archived` of item N to `true`. N must be `done`, otherwise `wrong_state`; an item already archived is refused with `archived`. Its parts and the items it is a part of are not archived with it, and no other field changes.

### unarchive
`{"do": "unarchive", "item": N}` sets `archived` of item N back to `false`; an item that is not archived is refused with `wrong_state`. It works also when items above N are archived, and changes only N. If the `assignee` of N was removed while N was archived (see remove-user), `assignee` becomes `null` in the same command, also when a new user of that name exists by then (added by the requirement on removing users, as a new user has nothing of the old one).

### archived-hidden (standing)
An archived item appears in no list of items, no search, no count and no sum, also not in those added later (a percentage over items leaves it out too); only `show` and `journal` still give it. Numbers that other items hold are no such list: it stays in their `blocked_by` and `parent` (also in `set_parent`'s `before` and in journal values), and it still counts for numbering, so its number is not used again. The notices of inbox are no such list either: they are changes that were told, and they stay (added by the requirement on watching). For the items that wait for it, and as a part, it still counts as `done`.
- list: left out, also with `state` `done`
- search: left out, whatever the conditions
- show: gives it, and still gives its number in other items' `blocked_by` and `parent`
- journal: gives its entries
- create, start, close, reopen, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, archive, unarchive: do not concern them, their answers hold no list, count or sum of items
- set_estimate: does not concern it, its answer holds no list, count or sum of items
- load: archived items are in none of `hours`, `count` and `share` (they are `done`, see done-hours)
- set_role, protect: do not concern them, their answers hold no list, count or sum of items
- set_limit: its answer holds no list, count or sum of items; the number of `doing` items held against a limit has no archived item, as those are `done`
- merge: does not concern it, its answer holds no list, count or sum of items
- bulk: does not concern it, its answer holds no list, count or sum of items
- sprint: archived items are in none of `items`, `hours` and `progress`
- add_sprint, plan: do not concern them, their answers hold no list, count or sum of items
- close_sprint: does not concern it, its answer holds no list, count or sum of items
- watch, unwatch: do not concern them, their answers hold no list, count or sum of items
- inbox: `notices` is a list of changes, not of items, so the notices about an archived item stay, among them the one for its archiving (added by the requirement on watching)
- remove_user: does not concern it, its answer holds no list, count or sum of items
- rename_label: does not concern it, its answer holds no list, count or sum of items

### archived-refused (standing)
Except for `unarchive` and the commands that pass over archived items (`remove_user`, `rename_label`: they name no item, change many by what these hold, and leave archived ones as they are; the latter added by the requirement on renaming labels), every command, also one added later, that names an archived item or would change it in any way is refused with `archived` (see error-order), also when it would change nothing (the same priority, a label already there). `show` and `journal`, which only read and are to give it, are the exception. A command changes an archived item without naming it when it would reopen it under done-has-done-parts: that is, when it reopens a part below it, or gives a part that is not `done` to an item below it. merge can also change one as a part of `item` or as an item that waits for `item` (added by the requirement on merging). Changing other items that merely point at an archived one (its parts, the items it blocks) is allowed as long as the command does not name it.
- create: refused when `parent` is archived or has an archived item above it
- show, journal: not refused
- start, close: refused when `item` is archived
- reopen: refused when `item` or any item above it is archived
- set_priority, edit, add_label, remove_label, assign: refused when `item` is archived
- add_user, list, search: do not concern them, they name no item and change none
- block, unblock: refused when `item` or `blocker` is archived, also if nothing would change; an item that waits for an archived one cannot drop it until it is unarchived
- set_parent: refused when `item` or `parent` is archived, or when `item` is not `done` and an item above `parent` is archived; taking `item` away from an archived parent (which is then not named) is allowed
- archive: refused when `item` is archived already
- unarchive: not refused, it is the exception
- set_estimate: refused when `item` is archived, also for the same hours
- load: does not concern it, it names no item and changes none
- set_role, protect: do not concern them, they name no item and change none
- set_limit: does not concern it, it names no item and changes none
- merge: refused when `item` or `into` is archived, or a part of `item`, or an item that waits for `item` (the command would change these two kinds without naming them); an archived item that `item` waits for, or is a part of, does not refuse it, as it stays unchanged, so merge can drop such a blocker from `item` (added by the requirement on merging)
- bulk: refused when the command in `change` is refused for one of `items`; so unarchive in `change` is accepted for archived items
- plan: refused when `item` is archived, also for the same sprint or `null`
- add_sprint, sprint: do not concern them, they name no item and change none
- close_sprint: not refused; it names no item and leaves archived ones unchanged, as they are `done`
- watch, unwatch: refused when `item` is archived, also if nothing would change; so a user who watches it keeps watching until it is unarchived
- inbox: not refused, it names no item and changes none
- remove_user: not refused; it names no item and leaves archived ones unchanged, also those assigned to the user
- rename_label: not refused; it names no item and passes over archived ones, which keep their labels

## Sprints

### add-sprint
`{"do": "add_sprint", "sprint": S, "capacity": C}` adds the sprint S, a period of work with room for C hours. C is a whole number of at least 0 (as with `first`, `2.0` counts as 2 and strings, booleans and `null` are refused), with no upper limit, otherwise `bad_value`. S follows names. A name in use (the same after trimming; case counts) is refused with `exists`. Sprint names and user names are independent. No command changes a capacity or removes a sprint; a closed sprint stays and its name stays taken (see closed-sprint).

### plan
`{"do": "plan", "item": N, "sprint": S}` sets the field `sprint` of item N to the sprint S, in any state; S `null` means none, which every new item has. An item is in at most one sprint. The same sprint again is accepted, unless it is closed: see closed-sprint (added by the requirement on closing sprints). An archived item changes this: see archived-refused.

### unknown-sprint (standing)
A command that names a sprint which does not exist is refused with `unknown_sprint`, and so is one that names a closed sprint, except `sprint` (see closed-sprint; added by the requirement on closing sprints). White space around the name is dropped before the sprint is looked up; case counts; a then empty string names no sprint. `null` in place of a sprint means none and is not refused.
- plan: applies to `sprint`
- sprint: applies to `sprint`, but not to a closed one, which it answers
- add_sprint: does not concern it, `sprint` is the name it makes
- create, show, start, close, reopen, list, set_priority, journal, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, search, archive, unarchive, set_estimate, load, set_role, protect, set_limit, merge: do not concern them, they name no sprint
- bulk: applies through plan in `change`
- close_sprint: applies to `sprint`, and to `into` unless it is `null`
- watch, unwatch, inbox: do not concern them, they name no sprint
- remove_user: does not concern it, it names no sprint
- rename_label: does not concern it, it names no sprint

### sprint
`{"do": "sprint", "sprint": S}` only reads and answers with `items`, the items in the sprint S (see item-lists; `done` ones too, archived ones not), `hours`, the sum of the estimates of those that are not `done` (see done-hours), and `progress`, the percentage (see percentages) of those items that are `done`. A sprint without items has `hours` 0 and `progress` 100.

### sprint-full (standing)
No command, also none added later, may raise the sum of the estimates in a sprint (of its items that are not `done`, see done-hours) when that sum is then above the capacity: it is refused with `sprint_full`. A command that does not raise the sum is not refused, also while it is above the capacity. A sum equal to the capacity is allowed. Each sprint is judged on its own.
- create: refused when the `done` items it reopens put a sprint over; the new item is in no sprint
- reopen: refused when the reopened items (`item` and those above it) put a sprint over
- set_parent: refused when the `done` items it reopens put a sprint over
- set_estimate: refused when the higher estimate puts the item's sprint over
- plan: refused when the item's hours put the new sprint over; the same sprint again or `null` is never `sprint_full` (the same closed sprint again is `unknown_sprint`, see closed-sprint; added by the requirement on closing sprints)
- close: never raises a sum, the item's hours stop counting
- merge: never raises a sum, `item` becomes `done` and its hours are not moved
- unarchive: never raises a sum, an archived item is `done`
- add_sprint: never raises a sum, a new sprint is empty
- start, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, archive, set_role, protect, set_limit: never raise a sum, they change no estimate and no sprint and reopen nothing
- show, list, journal, search, load, sprint: do not concern them, they only read
- bulk: applies, checked after each item as each is given like a single command, so the answer names the first item whose command raises a sum above the capacity (see bulk-refused). This holds also when a later item would lower that sum again (set_estimate for several items)
- close_sprint: refused when the moved hours put `into` over; with `into` `null` never refused
- watch, unwatch: never raise a sum, they change no estimate and no sprint and reopen nothing
- inbox: does not concern it, it only reads
- remove_user: never raises a sum, it changes no estimate and no sprint and reopens nothing
- rename_label: never raises a sum, it changes no estimate and no sprint and reopens nothing

### close-sprint
`{"do": "close_sprint", "sprint": S, "into": T}` ends the sprint S. T is another sprint or `null`. Both names are looked up as in unknown-sprint; S and T that are the same after dropping the blanks around them (case counts) are refused with `bad_value`, also if no such sprint exists. All items in S that are not `done` get T as their `sprint` (`null`: in no sprint); `done` items, archived ones among them, keep S. It answers with nothing but `ok`. No command opens a closed sprint again.

### closed-sprint (standing)
A closed sprint is still answered by `sprint`, as any sprint, and its name stays taken. For every other command, also those added later, that names it, it is an `unknown_sprint`. An item can still hold it in `sprint` (a `done` one, also after it is reopened): `show` and `journal` give the name as before, and the item can be planned into an open sprint or `null`. Its capacity still holds under sprint-full, as closing changes only how it can be named: reopening or a higher estimate can be refused with `sprint_full` for it.
- sprint: answers it
- add_sprint: its name is `exists`
- plan: `unknown_sprint`, also for an item that is in it already
- close_sprint: `unknown_sprint`, as `sprint` and as `into`
- bulk: plan in `change` answers `unknown_sprint` with `item`
- show, journal: give its name where an item holds or held it
- create, reopen, set_parent, set_estimate: do not name it; sprint-full holds for it where they raise its sum
- start, close, list, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, search, archive, unarchive, load, set_role, protect, set_limit, merge: do not concern them, they name no sprint and change no sum in it upwards
- watch, unwatch, inbox: do not concern them, they name no sprint
- remove_user: does not concern it, it names no sprint
- rename_label: does not concern it, it names no sprint

## Journal

### journal
`{"do": "journal", "item": N}` answers with `entries`, the journal of item N: a list of objects with exactly `field` (the field's name as `show` gives it), `from` (the value before), `to` (the value after) and `by` (see journal-by; added by the requirement on protection), for example `{"field": "state", "from": "open", "to": "doing", "by": "ann"}`. An item with no changes has an empty list. The order is that of history-order.

### journal-every-change (standing)
Every change of any field that `show` gives, by whatever command, also by commands and in fields added later, is one entry in the journal of the item whose field changed (also when the command did not name that item). What counts is the value before and after the whole command: a field that has the same value again at the end gets no entry, and one that changed several times within a command gets one. When one command changes several fields of an item, their entries stand in the alphabetical order of the field names. Creating an item writes nothing, also not for the fields it sets.
- create: writes nothing for the new item; each item it reopens gets one entry for `state`, `done` to `open`
- show, list, journal, search: write nothing, they only read
- start: one entry for `state`, `open` to `doing`
- close: one entry for `state`, `open` or `doing` to `done`
- reopen: one entry for `state`, `done` to `open`, for `item` and for each item above it that is reopened
- set_priority: one entry for `priority`; none when the new priority equals the old
- edit: one entry for `title`; none when the trimmed new title equals the old
- add_label, remove_label: one entry for `labels`, `from` and `to` being the whole lists; none when nothing changes
- add_user: writes nothing, it changes no item
- assign: one entry for `assignee`, `from` and `to` being a name or `null`; none when the assignee stays the same
- block, unblock: one entry for `blocked_by` of `item`, `from` and `to` being the whole lists; none when nothing changes, and none for `blocker`
- set_parent: one entry for `parent` of `item`, none when it stays the same; one for `state` for each reopened item
- archive, unarchive: one entry for `archived`, `false` to `true` or `true` to `false`; unarchive also one for `assignee`, to `null`, where the assignee had been removed (see unarchive)
- set_estimate: one entry for `estimate`, `from` and `to` being numbers; none when the new estimate equals the old
- load: writes nothing, it only reads
- set_role, protect: write nothing, they change no item
- set_limit: writes nothing, it changes no item
- merge: `blocked_by` and `state` for `item`; `labels` for `into`; `parent` for each moved part; `blocked_by` for each item that waited for `item`; each only if it changed
- bulk: writes what its `change` changed, comparing before and after the whole bulk command: at most one entry per item and field, none when the value is the old one at the end
- plan: one entry for `sprint`, `from` and `to` being a name or `null`; none when it stays the same
- add_sprint: writes nothing, it changes no item
- sprint: writes nothing, it only reads
- close_sprint: one entry for `sprint` for each moved item, `from` the closed sprint, `to` `into` or `null`; closing itself writes nothing, as a sprint is no item
- watch, unwatch: write nothing, they change no field that `show` gives
- inbox: writes nothing, it only reads
- remove_user: one entry for `assignee`, from the name to `null`, for each item it assigns to nobody (also `done` ones); none for archived items; removing the user itself writes nothing, and older entries keep the name
- rename_label: one entry for `labels` for each item whose list changed (also `done` ones), `from` and `to` being the whole lists; none for archived items

### history-order (standing)
Every list of things that happened, in any answer, also those added later, begins with what the last command did: what later commands did stands before what earlier ones did. What a single command did keeps its own order (in the journal: alphabetical by field name, not reversed).
- journal: `entries` is such a list
- list: does not concern it, `items` is a list of items (see item-lists)
- search: does not concern it, `items` is a list of items (see item-lists)
- show: does not concern it, `labels` and `blocked_by` are not lists of things that happened (see labels, blocked-by)
- create, start, close, reopen, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent: do not concern them, their answers hold no list
- archive, unarchive: do not concern them, their answers hold no list
- set_estimate, load: do not concern them, their answers hold no list
- set_role, protect: do not concern them, their answers hold no list
- set_limit: does not concern it, its answer holds no list
- merge: does not concern it, its answer holds no list
- bulk: does not concern it, its answer holds no list; its entries in the journal count as one command
- add_sprint, plan, sprint: do not concern them, they give no list of things that happened
- close_sprint: does not concern it, its answer holds no list
- watch, unwatch: do not concern them, their answers hold no list
- inbox: `notices` is such a list; what one command did stands by item number, smallest first, and within an item as in the journal
- remove_user: does not concern it, its answer holds no list
- rename_label: does not concern it, its answer holds no list

## Watching

### watch
`{"do": "watch", "item": N, "user": U}` makes user U watch item N, in any state. `{"do": "unwatch", "item": N, "user": U}` ends that. Watching what U watches already, or unwatching what U does not watch, is accepted and changes nothing. U is found as in assign; a user that does not exist is `unknown_user`. U need not be the user in `by`. An archived item changes this: see archived-refused.

### notices (standing)
Every entry written to the journal of an item (see journal-every-change), by whatever command, also one added later, gives one notice `{"item": N, "field": F}` (the item's number and the entry's `field`) to every user who is watching that item at that time, except the user in `by` of that command. Without `by`, every watcher gets it. Entries written before the user watched or after they stopped give none. Notices once given stay, also after unwatch.
- create: the `state` entries of reopened items give notices
- start, close, reopen, set_priority, edit, add_label, remove_label, assign, block, unblock, set_parent, archive, unarchive, set_estimate, plan, merge, close_sprint: every entry they write gives notices, also for items the command did not name
- bulk: its entries (see journal-every-change) give notices, not to the `by` of bulk; all count as one command, so they stand by item number, whatever the order of `items`
- show, list, journal, search, load, sprint, inbox, add_user, add_sprint, set_role, protect, set_limit, watch, unwatch: give none, they write no entry
- remove_user: its `assignee` entries give notices, not to the removed user, who by then watches nothing
- rename_label: its `labels` entries give notices

### inbox
`{"do": "inbox", "user": U}` only reads and answers with `notices`, the list of all notices user U was given, in the order of history-order. It removes none. Without any it is empty. U is found as in assign; a user that does not exist is `unknown_user`.

## Users and protection

### by (standing)
Every command, also one added later, can carry `by`, the name of the user who gives it; `null` is the same as leaving it out. The user is found as in assign (white space around dropped, case counts). A `by` that names no user, also `""`, is refused with `unknown_user` (see unknown-user), or with `not_allowed` where protection asks for a member.
- create, show, start, close, reopen, list, set_priority, journal, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, search, archive, unarchive, set_estimate, load, set_role, protect, set_limit, merge, bulk, add_sprint, plan, sprint, close_sprint, watch, unwatch, inbox, remove_user, rename_label: can carry it

### journal-by (standing)
Every entry of the journal has `by`: the name (without the white space around it) of the user in `by` of the command that caused the change, or `null` when it had none. This holds also for changes to items the command did not name.
- create: in the `state` entries of reopened items
- start, close, reopen, set_priority, edit, add_label, remove_label, assign, block, unblock, set_parent, archive, unarchive, set_estimate: in every entry they write
- show, list, journal, search, load, add_user, set_role, protect, set_limit: do not concern them, they write no entry
- merge: in every entry it writes
- bulk: the `by` of bulk, in every entry it writes
- plan: in every entry it writes
- add_sprint, sprint: do not concern them, they write no entry
- close_sprint: in every entry it writes
- watch, unwatch, inbox: do not concern them, they write no entry
- remove_user: in every entry it writes, also when `by` is the removed user
- rename_label: in every entry it writes

### roles
A user has the role `member` or `guest`; a new user is a `member`.

### set-role
`{"do": "set_role", "user": U, "role": R}` gives user U the role R and answers with `before` (see set-answers-before). R must be exactly `guest` or `member`, otherwise `bad_value`. U is found as in assign; a user that does not exist is `unknown_user`. The same role again is accepted.

### protect
`{"do": "protect", "on": true}` switches protection on, `false` switches it off. At the start it is off. Switching to the state it already has is accepted. Nothing keeps a member in existence: when protection is on and there is no member, it cannot be switched off.

### protection (standing)
While protection is on, every command that is not only for reading, also one added later, must have a `by` that names a user with the role `member`; otherwise it is refused with `not_allowed` (see error-order). The exceptions are `create`, `watch` and `unwatch`, where the user may also be a `guest`; they still need a `by` that names a user (`watch` and `unwatch` added by the requirement on watching). bulk needs a member, also with `watch` or `unwatch` in `change`.
- create: needs a member or a guest
- show, list, journal, search, load, sprint: not concerned, they only read
- start, close, reopen, set_priority, edit, add_label, remove_label, add_user, assign, block, unblock, set_parent, archive, unarchive, set_estimate, set_role, protect, set_limit, merge, bulk, add_sprint, plan, close_sprint, remove_user: need a member
- watch, unwatch: need a member or a guest (added by the requirement on watching)
- inbox: not concerned, it only reads
- rename_label: needs a member

## Design

### design-archive
A command finds an item it must not touch when archived with `Tracker._find_active`. Where errors of other names come in between (two items, or a user), it finds everything first and then calls `_refuse_archived`. A command that changes other items than those it names passes them to `_refuse_archived` too, before it changes anything. `remove_user` and `rename_label` are not refused for archived items: `Tracker._unassign` passes over them (see remove-user), and `_rename_label` takes its items from `_unarchived_meeting` (see rename-label). `_unarchived_meeting`, used by `_items_meeting` and the commands `sprint` and `rename_label`, leaves archived items out; a later list, count or sum of items must do the same. Sums over items that are not `done` do so by `_unfinished`, as an archived item is always `done`.

### design-layout
`main.py` only does input and output; `tracker.py` holds the items, the users, the sprints and the commands; `journal.py` holds the journal, `inbox.py` the notices. Tests in `tests/` run the program through its standard input and output; a rule that no command can show yet (several fields changed at once) is tested on `Journal` directly.

### design-commands
Each command is a method of `Tracker`, registered by name in its command table. A command that guests may use is entered in `OPEN_TO_GUESTS`. A command that only reads is entered in `READ_ONLY`; every other one is guarded by protection without further code. It returns the fields to add to `ok`, or raises `Refused(code)`. A command that only reads and answers with a list is also entered in `_listings` with the names of all its list fields; `Tracker._run` then checks and applies `first` to each, so the command itself does not. It does its checks in the order of error-order and changes something only after all of them have passed. The exceptions are `too_much_work` and `sprint_full` (see design-limits).

### design-by
`Tracker._run` checks `by` for every command (`_check_allowed` for protection, `_giver` for `unknown_user`), so no command does. To keep error-order, when `by` names no user, `_refuse_earlier_errors` runs the command on a copy of the tracker and passes on the errors in `BEFORE_UNKNOWN_USER`; a later error that precedes `unknown_user` must be added there. A refusal with further fields comes from bulk, which checks `by` again for each item (`_run_for_item`), so its order is already right and it is passed on too. No command may therefore have effects outside the `Tracker`.

### design-journal
`Tracker._journaled` runs every command and hands `Journal.record` what `show` gives for every item before and after it, and who gave the command, so a command writes no entries itself. `_view` is the one place that says what `show` gives: a field that is not part of `Item` (for example a computed one) must be added there, and is then journaled too. What `_view` returns must be a copy, so that a list changed in place still differs from its old value.

### design-state-changes
`start`, `close` and `reopen` change an item's state in `Tracker._move`, which applies blocked and open-parts there, both only to a change to `done`. A later command that changes states goes through the same checks (`_is_waiting`, `_has_open_parts`), for all items it changes before it changes any. `_merge` sets `done` itself: it takes the item's blockers and parts away in the same command, so neither check can refuse it (added by the requirement on merging). Besides that, `Tracker._reopen_wholes` applies done-has-done-parts after every command, before the journal is written, so a command does nothing for it.

### design-limits
`Tracker._run_within_limits` checks too-much-work and sprint-full (both in `_check_limits`, by `_raises_above`) for every command, so no command does: it copies the items, the closed sprints, the watches and `_left_behind` (`_kept_on_refusal`, which puts the copies back on any refusal), runs the command and done-has-done-parts, and refuses if a user's number of `doing` items (`_doing_counts`) or a sprint's hours (`_sprint_hours`) rose above the limit or capacity. bulk runs this for each item, inside an outer `_kept_on_refusal` of its own. Being last in error-order, the checks can stand after all others. It takes back only these, so a command that can raise such a number must change nothing else. The limits are `Tracker._limits`, the capacities `Tracker._sprints`.

### design-watching
Who watches what is `Tracker._watches`, pairs of item number and user; it is not part of `Item`, so it is neither shown nor journaled. `Journal.record` returns the entries it wrote, and `Tracker._journaled` hands them to `Inbox.deliver`, so no command makes notices itself.

### design-show-and-list
`show` answers with `_view`, which turns the whole `Item` dataclass into a dictionary, so a new field of `Item` is shown without further code. Every list of items is built by `_item_list`, which sorts and names the fields one by one in `_summary`, so a new field does not appear there by itself.

### design-whole-numbers
`_whole` checks every whole number with a range (`first`, `priority`, `hours`, `limit`, `capacity`) and raises `bad_value`; where `null` is allowed, the command handles it before.

### design-text-values
`_text` trims a title, label or new user or sprint name and refuses an empty one; `_label` does the same and lower-cases, and every command that carries a label reads it through `_label`. A command that adds something under a name also passes it through `_new_name`, which checks the length limit of names. The users and their roles are `Tracker._users`. Whatever is kept by a user's name must be dropped or cleared in `Tracker._remove_user`, so that a new user of the name does not get it (the journal, which is history, excepted). An archived item keeps the name of a removed assignee; `Tracker._left_behind` holds such items' numbers, and unarchive clears the name. A command that refers to a user reads it through `Tracker._find_user`, or `_user_or_nobody` where `null` is allowed; to a sprint through `_find_sprint` or `_sprint_or_none`, which do not find closed ones (`Tracker._closed_sprints`); only the command `sprint` uses `_find_any_sprint`.

### design-hours
Every sum of hours and every limit on hours takes its items from `_unfinished`, which leaves out the `done` ones (see done-hours), and adds them up with `_hours`. `_percentage` makes every percentage.

### design-bulk
`Tracker._bulk` runs the command of `change` for each item by `_run_for_item`, which checks `by` and limits as for a single command; the journal is written once by `_journaled` around the whole bulk. A command can stand in `change` when its name is in `ITEM_COMMANDS`: a new command with a field `item` that changes something must be entered there. Such a command changes only what `_kept_on_refusal` takes back (see design-limits).

### design-filters
`list` and `search` turn each condition into a test on an item (`_in_state`, `_has_label` and so on) and pass the tests to `Tracker._items_meeting`, which builds the list; the command `sprint` passes `_in_sprint` to `_unarchived_meeting`, as it also needs the items themselves, and `rename_label` passes `_has_label` to it to find the items to change. A bad value is refused while its test is made.
