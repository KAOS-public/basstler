# Statements

## Running

### runtime
Python 3 with its standard library only. The program is started with `python3 main.py`.

### protocol
It reads one JSON object per line from standard input and writes one JSON object per line to standard output, the answer to that command, before it reads the next line.

### memory
Everything is kept in memory only; nothing is stored between runs.

### input-assumed
Every command has the fields it needs, with the right JSON type (so `on` of `protect` is a boolean). `by` can be left out (see by-field). Fields a command does not need are ignored (design decision).

## Answers

### command-field
The field `do` names the command.

### answer-form (standing)
An accepted command answers `{"ok": true}` plus exactly the fields named for that command. A refused command answers `{"ok": false, "error": "<code>"}`.
- create: `ok`, `item`; or an error
- show: `ok` and the item's fields; or an error
- start: `ok`; or an error
- close: `ok`; or an error
- reopen: `ok`; or an error
- set_priority: `ok`, `before`; or an error
- list: `ok`, `items`; or an error
- journal: `ok`, `entries`; or an error
- edit: `ok`; or an error
- add_label: `ok`; or an error
- remove_label: `ok`; or an error
- rename_label: `ok`; or an error
- add_user: `ok`; or an error
- assign: `ok`; or an error
- block: `ok`; or an error
- unblock: `ok`; or an error
- set_parent: `ok`, `before`; or an error
- search: `ok`, `items`; or an error
- archive: `ok`; or an error
- unarchive: `ok`; or an error
- set_estimate: `ok`, `before`; or an error
- load: `ok`, `hours`, `count`, `share`; or an error
- set_role: `ok`, `before`; or an error
- protect: `ok`; or an error
- set_limit: `ok`, `before`; or an error
- merge: `ok`; or an error
- bulk: `ok`; or an error, which has the field `item` too when it is the error of one item (see bulk)
- add_sprint: `ok`; or an error
- plan: `ok`; or an error
- sprint: `ok`, `items`, `hours`, `progress`; or an error
- close_sprint: `ok`; or an error
- watch: `ok`; or an error
- unwatch: `ok`; or an error
- inbox: `ok`, `notices`; or an error
- remove_user: `ok`; or an error

### refused-changes-nothing (standing)
A refused command changes nothing at all.
- create: a refused create makes no item and uses up no number
- show: only reads
- start: a refused start leaves the state
- close: a refused close leaves the state
- reopen: a refused reopen leaves the state
- set_priority: a refused set_priority leaves the priority
- list: only reads
- journal: only reads
- edit: a refused edit leaves the title
- add_label: a refused add_label leaves the labels
- remove_label: a refused remove_label leaves the labels
- rename_label: a refused rename_label leaves the labels of all items
- add_user: a refused add_user adds no user
- assign: a refused assign leaves the assignee
- block: a refused block leaves `blocked_by`
- unblock: a refused unblock leaves `blocked_by`
- set_parent: a refused set_parent leaves `parent` and all states
- search: only reads
- archive: a refused archive leaves `archived`
- unarchive: a refused unarchive leaves `archived`
- set_estimate: a refused set_estimate leaves `estimate`
- load: only reads
- set_role: a refused set_role leaves the role
- protect: a refused protect leaves protection as it was
- set_limit: a refused set_limit leaves the limit
- merge: a refused merge changes neither of the two items nor any part or waiting item
- bulk: a refused bulk changes nothing for any item, also not for those before the refused one, and writes no journal
- add_sprint: a refused add_sprint adds no sprint
- plan: a refused plan leaves `sprint`
- sprint: only reads
- close_sprint: a refused close_sprint moves no item and leaves the sprint open
- watch: a refused watch leaves who watches what
- unwatch: a refused unwatch leaves who watches what
- inbox: only reads
- remove_user: a refused remove_user keeps the user with role, limit, watching and inbox, and leaves all assignees

### error-order (standing)
When several errors apply to one command, the answer is the one that comes first in: `unknown_command`, `not_allowed`, `bad_value`, `unknown_item`, `unknown_user`, `unknown_sprint`, `exists`, `archived`, `wrong_state`, `cycle`, `blocked`, `open_parts`, `too_much_work`, `sprint_full`. `sprint_full` is at the very end of the order; `too_much_work` stands directly before it, `open_parts` stands directly before it, `blocked` directly before `open_parts` and `cycle` directly before `blocked`. A later requirement that adds an error says where it stands in this order. (`unknown_user` and `exists` were added with the requirement on users, `cycle` and `blocked` with the requirement on blocking; `open_parts`, directly after `blocked`, with the requirement on parts, so `blocked` is no longer last. `too_much_work`, directly after `open_parts`, with the requirement on limits on work, so `open_parts` is no longer last. `archived`, directly before `wrong_state`, with the requirement on the archive. `not_allowed`, directly after `unknown_command`, with the requirement on protection. `unknown_sprint`, directly after `unknown_user`, and `sprint_full`, directly after `too_much_work`, with the requirement on sprints, so `too_much_work` is no longer last.) `not_allowed` and `unknown_user` for `by` can apply to every command (see protection, by-field); the lines below do not repeat them.
- create: `bad_value` before `unknown_item` (for `parent`) before `archived` before `sprint_full`; a new item cannot make a `cycle`
- show: besides those of `by`, only `unknown_item` applies
- start: `unknown_item` before `archived` before `wrong_state` before `too_much_work`; `blocked` does not apply (since the requirement on urgency and waiting)
- close: `unknown_item` before `archived` before `wrong_state` before `blocked` before `open_parts`
- reopen: `unknown_item` before `archived` before `wrong_state` before `sprint_full`
- set_priority: `bad_value` before `unknown_item` before `archived`; it has no `wrong_state`
- list: besides those of `by`, only `bad_value` applies
- journal: `bad_value` (for `first`) before `unknown_item`; it has no `wrong_state`
- edit: `bad_value` before `unknown_item` before `archived`; it has no `wrong_state`
- add_label: `bad_value` before `unknown_item` before `archived`; it has no `wrong_state`
- remove_label: `bad_value` before `unknown_item` before `archived`; it has no `wrong_state`
- rename_label: `bad_value` (for `label` and `name`) before `unknown_user` (for `by`); it names no item
- add_user: `bad_value` before `exists`
- assign: `unknown_item` before `unknown_user` before `archived` before `too_much_work`; it has no `wrong_state`
- block: `unknown_item` before `archived` before `wrong_state` before `cycle`; `blocked` does not apply, it changes no state
- unblock: `unknown_item` before `archived`
- set_parent: `unknown_item` (for `item` and `parent`) before `archived` before `cycle` before `sprint_full`; it has no `wrong_state`, and `blocked` and `open_parts` do not apply
- search: `bad_value` (for `state`, `label`, `first`) before `unknown_user`; it names no item and has no `wrong_state`
- archive: `unknown_item` before `archived` before `wrong_state`
- unarchive: `unknown_item` before `wrong_state`; `archived` does not apply
- set_estimate: `bad_value` before `unknown_item` before `archived` before `sprint_full`; it has no `wrong_state`
- load: only `unknown_user` applies, for `user` or `by`
- set_role: `bad_value` (for `role`) before `unknown_user`
- protect: only the errors of `by` apply (`not_allowed`, `unknown_user`)
- set_limit: `bad_value` (for `limit`) before `unknown_user`
- merge: `bad_value` (the same item twice) before `unknown_item` (for `item` and `into`) before `archived` before `wrong_state` before `cycle`; `blocked`, `open_parts` and `too_much_work` cannot apply (see merge)
- bulk: `bad_value` (for `change`) before the errors of the items; these are taken item by item in the order of `items`, and the first refused item decides, with the order of the command in `change` (see bulk)
- add_sprint: `bad_value` (for the name and `capacity`) before `exists`
- plan: `unknown_item` before `unknown_user` (for `by`) before `unknown_sprint` before `archived` before `sprint_full`; it has no `wrong_state`
- sprint: `bad_value` (for `first`) before `unknown_user` (for `by`) before `unknown_sprint`
- close_sprint: `bad_value` (the same sprint twice) before `unknown_user` (for `by`) before `unknown_sprint` (for `sprint` and `into`) before `sprint_full`; `archived` cannot apply (see close-sprint)
- watch: `unknown_item` before `unknown_user` (for `user` and `by`) before `archived`; it has no `wrong_state`
- unwatch: `unknown_item` before `unknown_user` (for `user` and `by`) before `archived`; it has no `wrong_state`
- inbox: `bad_value` (for `first`) before `unknown_user` (for `user` and `by`)
- remove_user: only `unknown_user` applies, for `user` or `by`

### unknown-command
Any `do` that names no command is `unknown_command`.

### unknown-item (standing)
A command that names an item which does not exist is refused with `unknown_item`.
- create: refused, for `parent` if given and not `null` (since the requirement on parts)
- show: refused
- start: refused
- close: refused
- reopen: refused
- set_priority: refused
- list: does not concern it, it names no item
- journal: refused
- edit: refused
- add_label: refused
- remove_label: refused
- rename_label: does not concern it, it names no item
- add_user: does not concern it, it names no item
- assign: refused
- block: refused, for `item` and for `blocker`
- unblock: refused, for `item` and for `blocker`
- set_parent: refused, for `item` and for `parent` if not `null`
- search: does not concern it, it names no item
- archive: refused
- unarchive: refused
- set_estimate: refused
- load: does not concern it, it names no item
- set_role: does not concern it, it names no item
- protect: does not concern it, it names no item
- set_limit: does not concern it, it names no item
- merge: refused, for `item` and for `into`
- bulk: refused if the command in `change` is refused so for one of `items`, or for another item it names
- add_sprint: does not concern it, it names no item
- plan: refused
- sprint: does not concern it, it names no item
- close_sprint: does not concern it, it names no item
- watch: refused
- unwatch: refused
- inbox: does not concern it, it names no item
- remove_user: does not concern it, it names no item

## Names and titles

### names (standing)
Whenever a command adds something under a name of its own (a title is not such a name), blanks around the name are dropped, and a name that is then empty or longer than 12 characters is `bad_value`.
- create: does not concern it, a title is not a name
- show: does not concern it, adds nothing
- start: does not concern it, adds nothing
- close: does not concern it, adds nothing
- reopen: does not concern it, adds nothing
- set_priority: does not concern it, adds nothing
- list: does not concern it, adds nothing
- journal: does not concern it, adds nothing
- edit: does not concern it, a title is not a name and it adds nothing
- add_label: a label is such a name: longer than 12 characters is `bad_value` (see labels-given)
- remove_label: does not concern it, adds nothing; a label longer than 12 characters is accepted and, as no item can have it, changes nothing
- rename_label: its `name` is such a name, as it is a new label: empty after dropping blanks or longer than 12 characters is `bad_value`; its `label` only refers to one, with no length limit
- add_user: a user name is such a name: empty after dropping blanks or longer than 12 characters is `bad_value`
- assign: does not concern it, adds nothing; a name no user can have is `unknown_user` (see user-given)
- block: does not concern it, adds nothing under a name
- unblock: does not concern it, adds nothing under a name
- set_parent: does not concern it, adds nothing under a name
- search: does not concern it, adds nothing; a `label` or `assignee` longer than 12 characters is not refused for its length (see search)
- archive: does not concern it, adds nothing
- unarchive: does not concern it, adds nothing
- set_estimate: does not concern it, adds nothing
- load: does not concern it, adds nothing
- set_role: does not concern it, adds nothing
- protect: does not concern it, adds nothing
- set_limit: does not concern it, adds nothing
- merge: does not concern it, adds nothing under a new name; the labels it adds were checked when first added
- bulk: does not concern it itself; the command in `change` follows its own line
- add_sprint: a sprint name is such a name: empty after dropping blanks or longer than 12 characters is `bad_value`
- plan: does not concern it, adds nothing; a name no sprint can have is `unknown_sprint` (see sprint-given)
- sprint: does not concern it, adds nothing
- close_sprint: does not concern it, adds nothing; a name no sprint can have is `unknown_sprint`
- watch: does not concern it, adds nothing under a name
- unwatch: does not concern it, adds nothing under a name
- inbox: does not concern it, adds nothing under a name
- remove_user: does not concern it, adds nothing; a name no user can have is `unknown_user`

### titles
White space around a title is dropped; a title that is then empty is `bad_value`. A title has no length limit. This holds for every command that carries a title (`create`, `edit`).

## Items

### item-fields
An item has `item` (its number), `title`, `state` (`open`, `doing` or `done`; `doing` was added with the requirement on starting work), `priority` (a whole number from 1 to 5; added with the requirement on priorities; 5 is the most urgent and 1 the least, and 5 comes first in lists, changed with the requirement on urgency and waiting, before which 1 came first; that change altered no item's priority, and a new item still has 3) `labels` (a list of labels in alphabetical order, none twice, at first empty; added with the requirement on titles and labels) and `assignee` (the name of a user, or `null` for nobody, at first `null`; added with the requirement on users; an archived item can keep the name of a removed user, see remove-user, changed with the requirement on removing users) and `blocked_by` (see blocked-by; added with the requirement on blocking) and `parent` (see parts; added with the requirement on parts) and `archived` (`true` or `false`, at first `false`; see archive; added with the requirement on the archive) and `estimate` (hours of work, a whole number of at least 0, at first 0; see set-estimate; added with the requirement on estimates) and `sprint` (the name of a sprint, or `null` for none, at first `null`; see plan; added with the requirement on sprints; `close_sprint` changes it too, see close-sprint).

### item-numbers
Items are numbered 1, 2, 3, ... in the order they are created.

### create
`{"do": "create", "title": t}` creates an item with the title `t` (see titles) in the state `open` with priority 3 and answers `item`, its number. It can carry `parent` (added with the requirement on parts): the number of the item the new one is a part of, or `null` for none, which is also meant when it is left out (see parts).

### show-all-fields (standing)
`{"do": "show", "item": n}` answers with every field the item has, also fields added by later requirements, under the names those requirements give. A command that gives items a new field must make `show` answer it.
- create: gives `item`, `title`, `state`, `priority`, `labels` (empty), `assignee` (`null`), `blocked_by` (empty), `parent` (as given, else `null`), `archived` (`false`), `estimate` (0), `sprint` (`null`); all shown
- show: is the command that answers them
- start: changes `state`, which is shown
- close: changes `state`, which is shown
- reopen: changes `state`, which is shown
- set_priority: changes `priority`, which is shown
- list: does not concern it, it adds no field (see item-lists)
- journal: does not concern it, it only reads; the journal is not a field of the item and `show` does not give it
- edit: changes `title`, which is shown
- add_label: changes `labels`, which is shown
- remove_label: changes `labels`, which is shown
- rename_label: changes `labels`, which is shown
- add_user: does not concern it, it gives items no field
- assign: changes `assignee`, which is shown
- block: changes `blocked_by`, which is shown
- unblock: changes `blocked_by`, which is shown
- set_parent: changes `parent` (and maybe `state` of other items), which are shown
- search: does not concern it, it only reads and gives items no field
- archive: changes `archived`, which is shown
- unarchive: changes `archived` (and maybe `assignee`), which are shown
- set_estimate: changes `estimate`, which is shown
- load: does not concern it, it only reads and gives items no field
- set_role: does not concern it, a role is not a field of an item
- protect: does not concern it, gives items no field
- set_limit: does not concern it, a limit is not a field of an item
- merge: changes `labels`, `parent`, `blocked_by` and `state`, which are shown
- bulk: gives items no field of its own; what `change` changes is shown
- add_sprint: does not concern it, a sprint is not a field of an item
- plan: changes `sprint`, which is shown
- sprint: does not concern it, it only reads
- close_sprint: changes `sprint`, which is shown
- watch: does not concern it, watching is not a field of an item (see watch)
- unwatch: does not concern it, watching is not a field of an item (see watch)
- inbox: does not concern it, it only reads
- remove_user: changes `assignee`, which is shown

### start
`{"do": "start", "item": n}` changes the state from `open` to `doing`. An item in any other state is refused with `wrong_state`. A blocked item can be started (see no-done-while-blocked; before the requirement on urgency and waiting it was refused with `blocked`). An archived item is refused with `archived` (see archived-refused; added with the requirement on the archive). An item whose assignee has no room for it is refused with `too_much_work` (see work-limit; added with the requirement on limits on work).

### close
`{"do": "close", "item": n}` changes the state from `open` or `doing` to `done` (`doing` since the requirement on starting work). An item already `done` is refused with `wrong_state`. A blocked item is refused with `blocked` (see no-done-while-blocked). An item with a part that is not `done` is refused with `open_parts` (see no-close-with-open-parts; added with the requirement on parts). An archived item is refused with `archived` instead (see archived-refused; added with the requirement on the archive).

### reopen
`{"do": "reopen", "item": n}` changes the state from `done` to `open`. An item that is not `done` (so `open` or `doing`) is refused with `wrong_state`. An archived item is refused with `archived` instead (see archived-refused; added with the requirement on the archive).

### set-priority
`{"do": "set_priority", "item": n, "priority": p}` sets the priority of item `n` to `p` and answers `before` (see set-before). `p` is a whole number from 1 to 5; anything else (0, 6, fraction, string, boolean, `null`) is `bad_value`. A number written `2.0` counts as whole and is kept as 2 (design decision, as for `first`). It works on an item in any state (an archived one is refused, see archived-refused), and setting the priority the item already has is accepted (design decisions).

### set-before (standing)
Every command whose name begins with `set_` answers, when accepted, with `before`: the value that was valid until then for what it sets (the same value as the new one if nothing changes).
- create: does not concern it, its name does not begin with `set_`
- show: does not concern it, its name does not begin with `set_`
- start: does not concern it, its name does not begin with `set_`
- close: does not concern it, its name does not begin with `set_`
- reopen: does not concern it, its name does not begin with `set_`
- list: does not concern it, its name does not begin with `set_`
- journal: does not concern it, its name does not begin with `set_`
- set_priority: `before` is the item's earlier priority
- edit: does not concern it, its name does not begin with `set_`
- add_label: does not concern it, its name does not begin with `set_`
- remove_label: does not concern it, its name does not begin with `set_`
- rename_label: does not concern it, its name does not begin with `set_`
- add_user: does not concern it, its name does not begin with `set_`
- assign: does not concern it, its name does not begin with `set_` (so it answers no `before`)
- block: does not concern it, its name does not begin with `set_`
- unblock: does not concern it, its name does not begin with `set_`
- set_parent: `before` is the item's earlier parent, a number or `null`
- search: does not concern it, its name does not begin with `set_`
- archive: does not concern it, its name does not begin with `set_`
- unarchive: does not concern it, its name does not begin with `set_`
- set_estimate: `before` is the item's earlier estimate
- load: does not concern it, its name does not begin with `set_`
- set_role: `before` is the user's earlier role
- protect: does not concern it, its name does not begin with `set_`
- set_limit: `before` is the user's earlier limit, a number or `null`
- merge: does not concern it, its name does not begin with `set_`
- bulk: does not concern it, its name does not begin with `set_`; also with a `set_` command in `change` it answers only `ok`
- add_sprint: does not concern it, its name does not begin with `set_`
- plan: does not concern it, its name does not begin with `set_`
- sprint: does not concern it, its name does not begin with `set_`
- close_sprint: does not concern it, its name does not begin with `set_`
- watch: does not concern it, its name does not begin with `set_`
- unwatch: does not concern it, its name does not begin with `set_`
- inbox: does not concern it, its name does not begin with `set_`
- remove_user: does not concern it, its name does not begin with `set_`

### percentages (standing)
A percentage in any answer is a whole number, rounded down (2 of 3 is 66). When there is nothing of which it could be a part (the whole is 0), it is 100.
- create: does not concern it, answers no percentage
- show: does not concern it, answers no percentage
- start: does not concern it, answers no percentage
- close: does not concern it, answers no percentage
- reopen: does not concern it, answers no percentage
- list: does not concern it, answers no percentage
- journal: does not concern it, answers no percentage
- set_priority: does not concern it, answers no percentage
- edit: does not concern it, answers no percentage
- add_label: does not concern it, answers no percentage
- remove_label: does not concern it, answers no percentage
- rename_label: does not concern it, answers no percentage
- add_user: does not concern it, answers no percentage
- assign: does not concern it, answers no percentage
- block: does not concern it, answers no percentage
- unblock: does not concern it, answers no percentage
- set_parent: does not concern it, answers no percentage
- search: does not concern it, answers no percentage
- archive: does not concern it, answers no percentage
- unarchive: does not concern it, answers no percentage
- set_estimate: does not concern it, answers no percentage
- load: `share` is such a percentage; 100 if the hours of all items are 0, whoever is asked for; otherwise a user with no items gets 0
- set_role: does not concern it, answers no percentage
- protect: does not concern it, answers no percentage
- set_limit: does not concern it, answers no percentage
- merge: does not concern it, answers no percentage
- bulk: does not concern it, answers no percentage
- add_sprint: does not concern it, answers no percentage
- plan: does not concern it, answers no percentage
- sprint: `progress` is such a percentage: of the items in the sprint, those that are `done`; 100 for a sprint without items
- close_sprint: does not concern it, answers no percentage
- watch: does not concern it, answers no percentage
- unwatch: does not concern it, answers no percentage
- inbox: does not concern it, answers no percentage
- remove_user: does not concern it, answers no percentage

### item-lists (standing)
Every list of items in any answer shows for each item an object with exactly `item`, `title`, `state` and `priority`, and is sorted by `priority`, the most urgent first, so 5 before 4 down to 1, and within the same priority by `item`, smallest first. (Changed with the requirement on urgency and waiting: before it 1 came first. The priorities items have stayed as they were.) Fields added to items later are not part of it unless a requirement says so. Sorting comes before any cut by `first`.
- create: does not concern it, answers no list
- show: does not concern it, answers one item, not a list
- start: does not concern it, answers no list
- close: does not concern it, answers no list
- reopen: does not concern it, answers no list
- list: `items` is such a list
- journal: does not concern it, its list holds changes, not items
- set_priority: does not concern it, answers no list
- edit: does not concern it, answers no list
- add_label: does not concern it, answers no list
- remove_label: does not concern it, answers no list
- rename_label: does not concern it, answers no list
- add_user: does not concern it, answers no list
- assign: does not concern it, answers no list
- block: does not concern it, answers no list
- unblock: does not concern it, answers no list
- set_parent: does not concern it, answers no list
- search: `items` is such a list
- archive: does not concern it, answers no list
- unarchive: does not concern it, answers no list
- set_estimate: does not concern it, answers no list
- load: does not concern it, answers no list
- set_role: does not concern it, answers no list
- protect: does not concern it, answers no list
- set_limit: does not concern it, answers no list
- merge: does not concern it, answers no list
- bulk: does not concern it, answers no list
- add_sprint: does not concern it, answers no list
- plan: does not concern it, answers no list
- sprint: `items` is such a list
- close_sprint: does not concern it, answers no list
- watch: does not concern it, answers no list
- unwatch: does not concern it, answers no list
- inbox: does not concern it, its list holds notices, not items
- remove_user: does not concern it, answers no list

### list
`{"do": "list"}` answers `items`: a list of items (see item-lists) of all items that are not archived (see archived-left-out; before the requirement on the archive: of all items), filtered by `state` if given (see list-state). Changed by the requirement on priorities: each entry gained `priority`, and the order, before by number alone, is now by priority (see item-lists for its direction), then number.

### list-state
`list` can carry `state`, one of `open`, `doing`, `done`; `items` then holds only the items in that state. Any other value, also `null`, is `bad_value`. Without `state`, items of all states are listed. `search` follows the same rule.

### search
`{"do": "search", "text": t, "label": l, "state": s, "assignee": u}` answers `items`: a list of items (see item-lists) of all items that meet all the conditions given and are not archived (see archived-left-out; added with the requirement on the archive). Each of the four can be left out and then sets no condition; with none, all items that are not archived are listed. It only reads, so it takes `first` (see first).
- `text`: the title contains `t` anywhere, without regard to upper and lower case (compared by Unicode case folding). `t` is taken as it is: blanks in it are not dropped, and an empty `t` is in every title (design decisions).
- `label`: the item has the label `l` (see labels-given); the whole label must be equal, not a part of it.
- `state`: the item is in the state `s` (see list-state).
- `assignee`: the item's assignee is the user `u` (see user-given); `null` means items without an assignee, which is not the same as leaving `assignee` out.

### first (standing)
Every command that only reads and whose answer has a list can carry `first`, a whole number of at least 1: the list in the answer then holds only its first so many entries (all of them if it has fewer), and all else in the answer stays the same. The list is cut after any filtering and ordering. Any other value of `first` (0, negative, fraction, string, boolean, `null`) is `bad_value`. A number written `2.0` counts as whole (design decision). Commands that change something, or answer no list, ignore `first`.
- create: does not concern it, it changes something
- show: does not concern it, its answer has no list
- start: does not concern it, it changes something
- close: does not concern it, it changes something
- reopen: does not concern it, it changes something
- set_priority: does not concern it, it changes something
- list: takes `first`, which cuts `items`, after the `state` filter and the sorting
- journal: takes `first`, which cuts `entries` after ordering, so the newest entries remain
- edit: does not concern it, it changes something
- add_label: does not concern it, it changes something
- remove_label: does not concern it, it changes something
- rename_label: does not concern it, it changes something
- add_user: does not concern it, it changes something
- assign: does not concern it, it changes something
- block: does not concern it, it changes something
- unblock: does not concern it, it changes something
- set_parent: does not concern it, it changes something
- search: takes `first`, which cuts `items`, after all conditions and the sorting
- archive: does not concern it, it changes something
- unarchive: does not concern it, it changes something
- set_estimate: does not concern it, it changes something
- load: does not concern it, its answer has no list
- set_role: does not concern it, it changes something
- protect: does not concern it, it changes something
- set_limit: does not concern it, it changes something
- merge: does not concern it, it changes something
- bulk: does not concern it, it changes something
- add_sprint: does not concern it, it changes something
- plan: does not concern it, it changes something
- sprint: takes `first`, which cuts `items` after sorting; `hours` and `progress` stay those of all items in the sprint
- close_sprint: does not concern it, it changes something
- watch: does not concern it, it changes something
- unwatch: does not concern it, it changes something
- inbox: takes `first`, which cuts `notices` after leaving out archived items, so the newest remain
- remove_user: does not concern it, it changes something

### edit
`{"do": "edit", "item": n, "title": t}` changes the title of item `n` to `t` (see titles) and answers only `ok`. It works on an item in any state (an archived one is refused, see archived-refused), and giving the title the item already has is accepted (design decisions).

### labels-given (standing)
Wherever a command carries a label, white space around it is dropped and it is changed to lower case; this is done before it is compared, stored or checked. A label that is then empty is `bad_value`. A command that adds a label also follows names (at most 12 characters, counted on the label as changed; design decision).
- create: does not concern it, carries no label
- show: does not concern it, carries no label
- start: does not concern it, carries no label
- close: does not concern it, carries no label
- reopen: does not concern it, carries no label
- set_priority: does not concern it, carries no label
- list: does not concern it, carries no label
- journal: does not concern it, carries no label
- edit: does not concern it, carries no label
- add_label: its `label` is treated so, and may have at most 12 characters
- remove_label: its `label` is treated so, with no length limit
- rename_label: its `label` and `name` are treated so; `name` may have at most 12 characters, `label` has no length limit
- add_user: does not concern it, carries no label
- assign: does not concern it, carries no label
- block: does not concern it, carries no label
- unblock: does not concern it, carries no label
- set_parent: does not concern it, carries no label
- search: its `label` is treated so, with no length limit
- archive: does not concern it, carries no label
- unarchive: does not concern it, carries no label
- set_estimate: does not concern it, carries no label
- load: does not concern it, carries no label
- set_role: does not concern it, carries no label
- protect: does not concern it, carries no label
- set_limit: does not concern it, carries no label
- merge: does not concern it, carries no label; the labels it copies are stored ones
- bulk: carries no label of its own; a `label` in `change` is treated as that command says
- add_sprint: does not concern it, carries no label
- plan: does not concern it, carries no label
- sprint: does not concern it, carries no label
- close_sprint: does not concern it, carries no label
- watch: does not concern it, carries no label
- unwatch: does not concern it, carries no label
- inbox: does not concern it, carries no label
- remove_user: does not concern it, carries no label

### add-label
`{"do": "add_label", "item": n, "label": l}` adds the label `l` (see labels-given) to `labels` of item `n`, keeping alphabetical order, and answers only `ok`. If the item has it already, the command is accepted and changes nothing. It works on an item in any state (design decision), but an archived one is refused (see archived-refused).

### remove-label
`{"do": "remove_label", "item": n, "label": l}` removes the label `l` (see labels-given) from `labels` of item `n` and answers only `ok`. If the item does not have it, the command is accepted and changes nothing. It works on an item in any state (design decision), but an archived one is refused (see archived-refused).

### rename-label
`{"do": "rename_label", "label": l, "name": m}` replaces the label `l` by the label `m` (see labels-given; `m` also follows names) on all items that have `l`, except archived ones, which keep `l`, and answers only `ok`. It works on items in any state. `labels` stays in alphabetical order, none twice: an item that has both has `m` once and no longer `l`. If no item that is not archived has `l`, or `l` and `m` are the same label, the command is accepted and changes nothing (design decision, as for remove-label). It has no field `item`.

## Journal

### journal
`{"do": "journal", "item": n}` answers `entries`: the list of the changes of item `n` (see journaled-changes), each an object with exactly `field` (the name under which `show` gives the field), `from` (the value before), `to` (the value after) and `by` (added with the requirement on protection: the `by` of the command that caused the change, blanks around it dropped, or `null` if it had none), for example `{"field": "state", "from": "open", "to": "doing", "by": "ann"}`. Changes that follow from a command, such as reopening, have its `by` too. An item without changes has `[]`.

### journaled-changes (standing)
Every change of any field that `show` gives, by whatever command, also by commands and in fields added later, is one entry in the journal of the item whose field changed. What counts is the value before and after the whole command: a field that has the same value again gets no entry, however it changed in between. When one command changes several fields of an item, these entries stand in the alphabetical order of the field names. Creating an item writes nothing for the new item; other items it changes get their entries (narrowed with the requirement on parts, as `create` can now reopen items). Changes that follow from a command, such as reopening (see done-has-done-parts), count as changes of that command.
- create: nothing for the new item; one entry for `state` in each item it reopens
- show: writes nothing, it only reads
- start: one entry for `state`
- close: one entry for `state`
- reopen: one entry for `state`, also in each item it is a part of that this opens
- set_priority: one entry for `priority`; none if the item already had that priority
- list: writes nothing, it only reads
- journal: writes nothing, it only reads
- edit: one entry for `title`; none if the title stays the same
- add_label: one entry for `labels`, with the whole list before and after; none if the label was there
- remove_label: one entry for `labels`, with the whole list before and after; none if the label was not there
- rename_label: one entry for `labels`, with the whole list before and after, in each item whose list changes
- add_user: writes nothing, it changes no item
- assign: one entry for `assignee`, from and to a name or `null`; none if the assignee stays the same
- block: one entry for `blocked_by`, with the whole list before and after; none if it blocked already
- unblock: one entry for `blocked_by`, with the whole list before and after; none if it did not block
- set_parent: one entry for `parent` (none if it stays the same), and one for `state` in each item it reopens
- search: writes nothing, it only reads
- archive: one entry for `archived`
- unarchive: one entry for `archived`, and one for `assignee` if the assignee was removed (see unarchive)
- set_estimate: one entry for `estimate`; none if the estimate stays the same
- load: writes nothing, it only reads
- set_role: writes nothing, it changes no item
- protect: writes nothing, it changes no item
- set_limit: writes nothing, it changes no item
- merge: in `item`: `blocked_by` and `state`; in `into`: `labels`; in each part moved: `parent`; in each waiting item: `blocked_by`; each only if it changes
- bulk: one command: in each item one entry for each field that differs between before and after the whole bulk, with the reopenings of all its steps; none for a field that has the same value again
- add_sprint: writes nothing, it changes no item
- plan: one entry for `sprint`, from and to a name or `null`; none if it stays the same
- sprint: writes nothing, it only reads
- close_sprint: one entry for `sprint` in each item it moves; nothing in the items that stay
- watch: writes nothing, watching is not a field of an item
- unwatch: writes nothing, watching is not a field of an item
- inbox: writes nothing, it only reads
- remove_user: one entry for `assignee`, from the name to `null`, in each item it unassigns

### newest-first (standing)
Every list of things that happened, in any answer, also lists added later, begins with what the last command did: newer commands come before older ones. Within one command the order stays as stated for that list (for journal entries: alphabetical by field name, not reversed).
- create: does not concern it, answers no list
- show: does not concern it, answers no list
- start: does not concern it, answers no list
- close: does not concern it, answers no list
- reopen: does not concern it, answers no list
- set_priority: does not concern it, answers no list
- list: does not concern it, it lists items, not things that happened (see item-lists)
- journal: `entries` begins with the changes of the last command that changed the item
- edit: does not concern it, answers no list
- add_label: does not concern it, answers no list
- remove_label: does not concern it, answers no list
- rename_label: does not concern it, answers no list
- add_user: does not concern it, answers no list
- assign: does not concern it, answers no list
- block: does not concern it, answers no list
- unblock: does not concern it, answers no list
- set_parent: does not concern it, answers no list
- search: does not concern it, it lists items, not things that happened (see item-lists)
- archive: does not concern it, answers no list
- unarchive: does not concern it, answers no list
- set_estimate: does not concern it, answers no list
- load: does not concern it, answers no list
- set_role: does not concern it, answers no list
- protect: does not concern it, answers no list
- set_limit: does not concern it, answers no list
- merge: does not concern it, answers no list
- bulk: answers no list; in `journal` all its changes are those of one command
- add_sprint: does not concern it, answers no list
- plan: does not concern it, answers no list
- sprint: does not concern it, it lists items, not things that happened (see item-lists)
- close_sprint: does not concern it, answers no list
- watch: does not concern it, answers no list
- unwatch: does not concern it, answers no list
- inbox: `notices` begins with those of the last command that gave the user any; within one command by item number, then field name
- remove_user: does not concern it, answers no list

## Users

### add-user
`{"do": "add_user", "user": u}` adds the user `u` (see names) and answers only `ok`. A name already in use by a user, compared after dropping blanks, is refused with `exists`. Upper and lower case differ: `Ann` and `ann` are two users (design decision).

### user-given
Where a command carries a user to refer to one, white space around the name is dropped before it is looked up, as when it was added; case counts. A name that no user has, also an empty or too long one, is `unknown_user`, not `bad_value` (design decisions).

### unknown-user (standing)
A command that refers to a user who does not exist is refused with `unknown_user`. This holds for `by` in every command (see by-field). `null` where a command allows it means nobody and is no such reference.
- create: refused for `by`; it names no other user
- show: refused for `by`; it names no other user
- start: refused for `by`; it names no other user
- close: refused for `by`; it names no other user
- reopen: refused for `by`; it names no other user
- set_priority: refused for `by`; it names no other user
- list: refused for `by`; it names no other user
- journal: refused for `by`; it names no other user
- edit: refused for `by`; it names no other user
- add_label: refused for `by`; it names no other user
- remove_label: refused for `by`; it names no other user
- rename_label: refused for `by`; it names no other user
- add_user: refused for `by`; its `user` is a new name, not a reference
- assign: refused, for `user` and `by`; `null` is accepted
- block: refused for `by`; it names no other user
- unblock: refused for `by`; it names no other user
- set_parent: refused for `by`; it names no other user
- search: refused, for `assignee` and `by`; `null` is accepted
- archive: refused for `by`; it names no other user
- unarchive: refused for `by`; it names no other user
- set_estimate: refused for `by`; it names no other user
- load: refused, for `user` and `by`; `user` does not allow `null`
- set_role: refused, for `user` and `by`; `user` does not allow `null`
- protect: refused for `by`; it names no other user
- set_limit: refused, for `user` and `by`; `user` does not allow `null`
- merge: refused for `by`; it names no other user
- bulk: refused for `by`, and as the command in `change` is for the users it names
- add_sprint: refused for `by`; it names no user
- plan: refused for `by`; it names no user
- sprint: refused for `by`; it names no user
- close_sprint: refused for `by`; it names no user
- watch: refused, for `user` and `by`; `user` does not allow `null`
- unwatch: refused, for `user` and `by`; `user` does not allow `null`
- inbox: refused, for `user` and `by`; `user` does not allow `null`
- remove_user: refused, for `user` and `by`; `user` does not allow `null`

### assign
`{"do": "assign", "item": n, "user": u}` sets `assignee` of item `n` to the user `u` (see user-given), or to nobody if `u` is `null`, and answers only `ok`. It works on an item in any state (an archived one is refused, see archived-refused), and assigning the value the item already has is accepted (design decisions). Giving a `doing` item to another user who has no room for it is refused with `too_much_work` (see work-limit; added with the requirement on limits on work).

## Protection

### roles
Every user has a role, `guest` or `member`. A new user is a `member`. A role is no field of an item.

### remove-user
`{"do": "remove_user", "user": u}` removes the user `u` (see user-given; `null` is `unknown_user`) and answers only `ok`. In one command:
- Every item assigned to `u` that is not archived, whatever its state, gets the assignee `null`.
- Archived items assigned to `u` stay as they are: `show` still gives the name, also when a new user has it (see unarchive for what happens later).
- `u` stops watching every item, also archived ones; their inbox, role and limit are gone.

The journals stay: earlier entries keep the name, in `by`, `from` and `to`. The name is free again: `add_user` with it makes a new user, who has nothing of the old one (role `member`, no limit, empty inbox, watches nothing, no items).

### set-role
`{"do": "set_role", "user": u, "role": r}` gives the user `u` (see user-given) the role `r` and answers `before` (see set-before). `r` must be exactly `guest` or `member`, anything else is `bad_value`. `null` as `u` is `unknown_user`. Setting the role the user already has is accepted.

### protect
`{"do": "protect", "on": b}` switches protection on (`b` is `true`) or off (`false`) and answers only `ok`. At the start it is off. Switching it to what it is already is accepted. It can be switched on when no user is a member, and the last member can be removed while it is on (see remove-user); then nothing but reading, `create`, `watch` and `unwatch` can be done for good (design decision, follows from the rules; guests could always `create`, and may watch since the requirement on watching).

### by-field (standing)
Every command can carry `by`, the name of the user who gives it (see user-given: blanks dropped, case counts). Left out or `null` means none. A `by` that names no user, also an empty one, is refused with `unknown_user`, also while protection is off and also by commands that only read, as for every reference to a user (see unknown-user); while protection is on, a protected command answers `not_allowed` instead. It is written in the journal (see journal).
- create: takes `by`; its reopenings are journaled with it
- show: takes `by`, only checked
- start: takes `by`, journaled
- close: takes `by`, journaled
- reopen: takes `by`, journaled
- set_priority: takes `by`, journaled
- list: takes `by`, only checked
- journal: takes `by`, only checked; the `by` in its entries is that of the earlier commands
- edit: takes `by`, journaled
- add_label: takes `by`, journaled
- remove_label: takes `by`, journaled
- rename_label: takes `by`, journaled in every item it changes
- add_user: takes `by`; `user` is the new name, `by` must be an existing user
- assign: takes `by`, journaled
- block: takes `by`, journaled; the blocking item is `blocker`
- unblock: takes `by`, journaled; the blocking item is `blocker`
- set_parent: takes `by`, journaled
- search: takes `by`, only checked; it sets no condition
- archive: takes `by`, journaled
- unarchive: takes `by`, journaled
- set_estimate: takes `by`, journaled
- load: takes `by`, only checked; the user asked for is `user`
- set_role: takes `by`, only checked
- protect: takes `by`, only checked
- set_limit: takes `by`, only checked
- merge: takes `by`, journaled in every item it changes
- bulk: takes `by` in the bulk command itself, journaled, counting for all items; a `by` inside `change` is ignored (design decision). An unknown `by` is answered as for the first item (that item's `bad_value` or `unknown_item` if it has one, else `unknown_user`), with `item`; with empty `items` it is `unknown_user` without `item`
- add_sprint: takes `by`, only checked
- plan: takes `by`, journaled
- sprint: takes `by`, only checked
- close_sprint: takes `by`, journaled in every item it moves
- watch: takes `by`, only checked (and see protection); the watching user is `user`
- unwatch: takes `by`, only checked (and see protection); the watching user is `user`
- inbox: takes `by`, only checked; the user asked for is `user`
- remove_user: takes `by`, journaled in every item it unassigns; `by` may be the user removed

### protection (standing)
While protection is on, every command that is not only for reading must have a `by` that names a user with the role `member`, otherwise `not_allowed`. The exceptions are `create`, `watch` and `unwatch`, for which a guest does too (`by` must still name a user; `watch` and `unwatch` added with the requirement on watching, which lets guests use them). Protection and roles are taken as they are before the command.
- create: protected; members and guests
- show: only reads, not protected
- start: protected
- close: protected
- reopen: protected
- set_priority: protected
- list: only reads, not protected
- journal: only reads, not protected
- edit: protected
- add_label: protected
- remove_label: protected
- rename_label: protected, members only
- add_user: protected
- assign: protected
- block: protected
- unblock: protected
- set_parent: protected
- search: only reads, not protected
- archive: protected
- unarchive: protected
- set_estimate: protected
- load: only reads, not protected
- set_role: protected
- protect: protected, also for switching off
- set_limit: protected
- merge: protected
- bulk: protected, members only; `not_allowed` has no field `item`
- add_sprint: protected
- plan: protected
- sprint: only reads, not protected
- close_sprint: protected
- watch: protected; members and guests (but in `bulk` members only, see bulk)
- unwatch: protected; members and guests (but in `bulk` members only, see bulk)
- inbox: only reads, not protected
- remove_user: protected, members only; a member may remove themself, also as the last member

## Estimates

### set-estimate
`{"do": "set_estimate", "item": n, "hours": h}` sets the field `estimate` of item `n` to `h` and answers `before` (see set-before). `h` is a whole number of at least 0, with no upper limit of its own (but see sprint-full, added with the requirement on sprints); anything else (negative, fraction, string, boolean, `null`) is `bad_value`. A number written `2.0` counts as whole and is kept as 2 (design decision, as for `first`). It works on an item in any state, also `done` (an archived one is refused, see archived-refused), and setting the estimate the item already has is accepted (design decisions).

### done-hours-count-nowhere (standing)
The hours of a `done` item count nowhere: not in any sum and not towards any limit, also not in those added later. The item keeps its `estimate`, which `show` and `journal` give as it is, and its hours count again when it is no longer `done`.
- create: the done items it reopens count again in their sprints (see sprint-full)
- show: gives the `estimate` of a done item as it is, this is no sum
- start: does not concern it, sums nothing and has no limit
- close: the item keeps its `estimate`; its hours no longer count in its sprint
- reopen: the hours of the items it opens count again in their sprints (see sprint-full)
- set_priority: does not concern it, sums nothing and has no limit
- list: does not concern it, sums nothing and has no limit
- journal: does not concern it, it gives values of `estimate`, no sum
- edit: does not concern it, sums nothing and has no limit
- add_label: does not concern it, sums nothing and has no limit
- remove_label: does not concern it, sums nothing and has no limit
- rename_label: does not concern it, sums nothing and has no limit
- add_user: does not concern it, sums nothing and has no limit
- assign: does not concern it, sums nothing and has no limit
- block: does not concern it, sums nothing and has no limit
- unblock: does not concern it, sums nothing and has no limit
- set_parent: the done items it reopens count again in their sprints (see sprint-full)
- search: does not concern it, sums nothing and has no limit
- archive: does not concern it, sums nothing and has no limit
- unarchive: does not concern it, sums nothing and has no limit; an unarchived item is still `done`
- set_estimate: accepted for a `done` item; `before` is its stored estimate, this is no sum; it raises no sum of a sprint
- load: `hours` and both sides of `share` leave out the hours of done items
- set_role: does not concern it, sums nothing and has no limit
- protect: does not concern it, sums nothing and has no limit
- set_limit: does not concern it, its limit counts items, not hours, and a `done` item is not `doing`
- merge: `item` becomes `done`, so its hours count nowhere, also in its sprint; no `estimate` changes or moves
- bulk: each step counts hours as the command in `change` does
- add_sprint: does not concern it, sums nothing; a new sprint has no items
- plan: a `done` item can be planned into a full sprint, its hours count nowhere
- sprint: `hours` leaves out done items (they are still in `items` and `progress`)
- close_sprint: done items stay in the closed sprint and their hours count nowhere, so they add nothing to `into`
- watch: does not concern it, sums nothing and has no limit
- unwatch: does not concern it, sums nothing and has no limit
- inbox: does not concern it, sums nothing and has no limit
- remove_user: does not concern it, sums nothing and has no limit

### load
`{"do": "load", "user": u}` answers for the user `u` (see user-given): `hours`, the sum of the estimates of all items assigned to `u` (without done ones, see done-hours-count-nowhere); `count`, the number of these items that are not `done`, also those with estimate 0; and `share`, the percentage (see percentages) that `hours` is of the hours of all items, assigned to anyone or nobody (again without done ones). Archived items are left out (see archived-left-out). Parts count like any item: each item has only its own estimate, and nothing is added up into the item it is a part of (design decision). It only reads and answers no list.

## Blocking

### blocked-by
`blocked_by` of an item is the list of the numbers of the items it waits for, smallest first, none twice, at first empty. These are the direct ones only. An item keeps them when it or they become `done`; only `unblock` takes one away (design decision), and `merge`, which replaces or empties them (added with the requirement on merging).

### block
`{"do": "block", "item": n, "blocker": m}` says that item `n` has to wait for item `m`: it adds `m` to `blocked_by` of `n` and answers only `ok`. If `m` is there already, the command is accepted and changes nothing, also when `n` is `done`. A `done` blocker `m` may be given. An item `n` in state `doing` may be given a blocker and stays `doing` (design decision). See no-new-blocker-when-done and no-cycle. The field `blocker` was named `by` before the requirement on protection, which uses `by` for the user who gives a command.

### unblock
`{"do": "unblock", "item": n, "blocker": m}` takes `m` out of `blocked_by` of `n` and answers only `ok`. If `m` is not there, the command is accepted and changes nothing. It works on an item in any state. If `n` or `m` is archived it is refused (see archived-refused).

### no-new-blocker-when-done (standing)
An item that is `done` cannot be given a new blocker: `wrong_state`.
- create: does not concern it, gives no blocker
- show: does not concern it, gives no blocker
- start: does not concern it, gives no blocker
- close: does not concern it, gives no blocker
- reopen: does not concern it, gives no blocker
- set_priority: does not concern it, gives no blocker
- list: does not concern it, gives no blocker
- journal: does not concern it, gives no blocker
- edit: does not concern it, gives no blocker
- add_label: does not concern it, gives no blocker
- remove_label: does not concern it, gives no blocker
- rename_label: does not concern it, gives no blocker
- add_user: does not concern it, gives no blocker
- assign: does not concern it, gives no blocker
- block: refused if `item` is `done` and `blocker` is not yet in its `blocked_by`
- unblock: does not concern it, gives no blocker
- set_parent: does not concern it, gives no blocker
- search: does not concern it, gives no blocker
- archive: does not concern it, gives no blocker
- unarchive: does not concern it, gives no blocker
- set_estimate: does not concern it, gives no blocker
- load: does not concern it, gives no blocker
- set_role: does not concern it, gives no blocker
- protect: does not concern it, gives no blocker
- set_limit: does not concern it, gives no blocker
- merge: refused if a `done` item waits for `item` and not already for `into` (it would be given `into` as a new blocker); one that waits for both only loses `item` and is accepted
- bulk: gives a blocker only through `change`, each step refused as that command is
- add_sprint: does not concern it, gives no blocker
- plan: does not concern it, gives no blocker
- sprint: does not concern it, gives no blocker
- close_sprint: does not concern it, gives no blocker
- watch: does not concern it, gives no blocker
- unwatch: does not concern it, gives no blocker
- inbox: does not concern it, gives no blocker
- remove_user: does not concern it, gives no blocker

### no-done-while-blocked (standing)
As long as an item waits for an item that is not `done` (it is *blocked*; only the items in its own `blocked_by` count, not what those wait for), no command may change its state to `done`: `blocked`. Other changes, also to `doing` or `open`, are allowed. (Changed with the requirement on urgency and waiting, which allows a blocked item to be `doing`; before it `doing` was refused too, and the statement was named no-progress-while-blocked.)
- create: does not concern it, a new item is `open` and waits for nothing
- show: does not concern it, changes no state
- start: does not concern it, it makes the item `doing`, which a blocked item may be
- close: refused if blocked
- reopen: does not concern it, it changes the state to `open`
- set_priority: does not concern it, changes no state
- list: does not concern it, changes no state
- journal: does not concern it, changes no state
- edit: does not concern it, changes no state
- add_label: does not concern it, changes no state
- remove_label: does not concern it, changes no state
- rename_label: does not concern it, changes no state
- add_user: does not concern it, changes no state
- assign: does not concern it, changes no state
- block: does not concern it, changes no state
- unblock: does not concern it, changes no state
- set_parent: does not concern it, it makes no item `done`
- search: does not concern it, changes no state
- archive: does not concern it, changes no state
- unarchive: does not concern it, changes no state
- set_estimate: does not concern it, changes no state
- load: does not concern it, changes no state
- set_role: does not concern it, changes no state
- protect: does not concern it, changes no state
- set_limit: does not concern it, changes no state
- merge: makes `item` `done` also if it was blocked, as it waits for nothing after the command
- bulk: changes states only through `change`, each step refused as that command is
- add_sprint: does not concern it, changes no state
- plan: does not concern it, changes no state
- sprint: does not concern it, changes no state
- close_sprint: does not concern it, changes no state
- watch: does not concern it, changes no state
- unwatch: does not concern it, changes no state
- inbox: does not concern it, changes no state
- remove_user: does not concern it, changes no state

### no-cycle (standing)
No item may, directly or over other items, wait for itself, whatever the states of the items: `cycle`.
- create: does not concern it, a new item waits for nothing
- show: does not concern it, adds no blocker
- start: does not concern it, adds no blocker
- close: does not concern it, adds no blocker
- reopen: does not concern it, adds no blocker
- set_priority: does not concern it, adds no blocker
- list: does not concern it, adds no blocker
- journal: does not concern it, adds no blocker
- edit: does not concern it, adds no blocker
- add_label: does not concern it, adds no blocker
- remove_label: does not concern it, adds no blocker
- rename_label: does not concern it, adds no blocker
- add_user: does not concern it, adds no blocker
- assign: does not concern it, adds no blocker
- block: refused if `blocker` is `item` or waits for it, directly or over others
- unblock: does not concern it, it only takes a blocker away
- set_parent: does not concern it, adds no blocker (for parts see no-part-of-itself)
- search: does not concern it, adds no blocker
- archive: does not concern it, adds no blocker
- unarchive: does not concern it, adds no blocker
- set_estimate: does not concern it, adds no blocker
- load: does not concern it, adds no blocker
- set_role: does not concern it, adds no blocker
- protect: does not concern it, adds no blocker
- set_limit: does not concern it, adds no blocker
- merge: refused if `into` waits for `item`, directly or over others (`into`, or an item it waits for, would then wait for itself); `item` waiting for `into` is no cycle, as `item` stops waiting
- bulk: adds blockers only through `change`, each step checked against what the earlier steps did
- add_sprint: does not concern it, adds no blocker
- plan: does not concern it, adds no blocker
- sprint: does not concern it, adds no blocker
- close_sprint: does not concern it, adds no blocker
- watch: does not concern it, adds no blocker
- unwatch: does not concern it, adds no blocker
- inbox: does not concern it, adds no blocker
- remove_user: does not concern it, adds no blocker

## Parts

### parts
An item can be a part of at most one item, named by its field `parent`: that item's number, or `null` (at first) for none. Its *parts* are the items whose `parent` it is. `show` gives `parent`; the list of parts is no field. Lists of items do not show `parent`.

### set-parent
`{"do": "set_parent", "item": n, "parent": m}` makes item `n` a part of item `m`, or of none if `m` is `null`, and answers `before` (see set-before). It replaces an earlier parent. It works on items in any state (see archived-refused for archived ones), and setting the parent the item already has is accepted (design decisions). What follows for states: see done-has-done-parts.

### no-part-of-itself (standing)
No item may, directly or over other items, be a part of itself, whatever the states: `cycle`. This is apart from blocking: `blocked_by` and `parent` are not counted together (design decision), so an item may wait for its own part or whole.
- create: does not concern it, a new item has no parts
- show: does not concern it, sets no parent
- start: does not concern it, sets no parent
- close: does not concern it, sets no parent
- reopen: does not concern it, sets no parent
- set_priority: does not concern it, sets no parent
- list: does not concern it, sets no parent
- journal: does not concern it, sets no parent
- edit: does not concern it, sets no parent
- add_label: does not concern it, sets no parent
- remove_label: does not concern it, sets no parent
- rename_label: does not concern it, sets no parent
- add_user: does not concern it, sets no parent
- assign: does not concern it, sets no parent
- block: does not concern it, sets no parent
- unblock: does not concern it, sets no parent
- set_parent: refused if `parent` is `item` or a part of it, directly or over others
- search: does not concern it, sets no parent
- archive: does not concern it, sets no parent
- unarchive: does not concern it, sets no parent
- set_estimate: does not concern it, sets no parent
- load: does not concern it, sets no parent
- set_role: does not concern it, sets no parent
- protect: does not concern it, sets no parent
- set_limit: does not concern it, sets no parent
- merge: refused if `into` is a part of `item`, directly or over others
- bulk: sets parents only through `change`, each step checked against what the earlier steps did
- add_sprint: does not concern it, sets no parent
- plan: does not concern it, sets no parent
- sprint: does not concern it, sets no parent
- close_sprint: does not concern it, sets no parent
- watch: does not concern it, sets no parent
- unwatch: does not concern it, sets no parent
- inbox: does not concern it, sets no parent
- remove_user: does not concern it, sets no parent

### no-close-with-open-parts (standing)
No command may close an item (make it `done`) while one of its parts is not `done`: `open_parts`. Looking at the direct parts is enough, as a `done` part has only `done` parts (see done-has-done-parts).
- create: does not concern it, the new item is `open`
- show: does not concern it, closes nothing
- start: does not concern it, closes nothing
- close: refused with `open_parts`
- reopen: does not concern it, closes nothing
- set_priority: does not concern it, closes nothing
- list: does not concern it, closes nothing
- journal: does not concern it, closes nothing
- edit: does not concern it, closes nothing
- add_label: does not concern it, closes nothing
- remove_label: does not concern it, closes nothing
- rename_label: does not concern it, closes nothing
- add_user: does not concern it, closes nothing
- assign: does not concern it, closes nothing
- block: does not concern it, closes nothing
- unblock: does not concern it, closes nothing
- set_parent: does not concern it, closes nothing
- search: does not concern it, closes nothing
- archive: does not concern it, closes nothing
- unarchive: does not concern it, closes nothing
- set_estimate: does not concern it, closes nothing
- load: does not concern it, closes nothing
- set_role: does not concern it, closes nothing
- protect: does not concern it, closes nothing
- set_limit: does not concern it, closes nothing
- merge: makes `item` `done`, after all its parts have moved to `into`, so open parts do not stop it
- bulk: closes only through `change`, each step refused as that command is; so a part listed before its whole can be closed with it, not one listed after
- add_sprint: does not concern it, closes nothing
- plan: does not concern it, closes nothing
- sprint: does not concern it, closes nothing
- close_sprint: does not concern it, closes nothing
- watch: does not concern it, closes nothing
- unwatch: does not concern it, closes nothing
- inbox: does not concern it, closes nothing
- remove_user: does not concern it, closes nothing

### done-has-done-parts (standing)
Whenever a command leads to a `done` item having a part that is not `done`, the command is accepted as usual (unless this would open an archived item: then it is refused with `archived`, see archived-refused; added with the requirement on the archive; or unless the hours that then count again would overfill a sprint: then it is refused with `sprint_full`, see sprint-full; added with the requirement on sprints), and that item becomes `open`, and so do all items it is a part of, directly or over others, all the way up. All of these become `open` whatever their state was, so also one that was `doing` (design decision: "so do the items it is a part of"). Blocking does not stop this. Without such a `done` item nothing changes: an `open` part under a `doing` item leaves it `doing`.
- create: a new part of a `done` item opens that item and all above it; refused if one of these is archived
- show: does not concern it, it only reads
- start: does not concern it, it starts an `open` item, which was not `done` before either
- close: does not concern it, it only makes an item `done`, and only one without open parts
- reopen: reopening a part of a `done` item opens that item and all above it; refused if one of these is archived
- set_priority: does not concern it, changes no state and no parent
- list: does not concern it, it only reads
- journal: does not concern it, it only reads
- edit: does not concern it, changes no state and no parent
- add_label: does not concern it, changes no state and no parent
- remove_label: does not concern it, changes no state and no parent
- rename_label: does not concern it, changes no state and no parent
- add_user: does not concern it, changes no state and no parent
- assign: does not concern it, changes no state and no parent
- block: does not concern it, changes no state and no parent
- unblock: does not concern it, changes no state and no parent
- set_parent: making an item that is not `done` a part of a `done` item opens that item and all above it; refused if one of these is archived
- search: does not concern it, it only reads
- archive: does not concern it, changes no state and no parent
- unarchive: does not concern it, changes no state and no parent
- set_estimate: does not concern it, changes no state and no parent
- load: does not concern it, it only reads
- set_role: does not concern it, changes no state and no parent
- protect: does not concern it, changes no state and no parent
- set_limit: does not concern it, changes no state and no parent
- merge: opens nothing: `into` is not `done`, so neither is any item above it
- bulk: after each step the reopening happens as after that command, before the next step
- add_sprint: does not concern it, changes no state and no parent
- plan: does not concern it, changes no state and no parent
- sprint: does not concern it, changes no state and no parent
- close_sprint: does not concern it, changes no state and no parent
- watch: does not concern it, changes no state and no parent
- unwatch: does not concern it, changes no state and no parent
- inbox: does not concern it, it only reads
- remove_user: does not concern it, changes no state and no parent

## Merging

### merge
`{"do": "merge", "item": n, "into": m}` is for two items that turned out to be the same, and answers only `ok`. `n` and `m` must differ (`bad_value`), and neither may be `done` (`wrong_state`). Then:
- `m` gets the labels of `n` in addition to its own (none twice, alphabetical).
- Every direct part of `n`, whatever its state, becomes a part of `m`.
- Every item that waits for `n`, waits for `m` instead: `n` leaves its `blocked_by` and `m` is in it once.
- `n` no longer waits for anything (`blocked_by` empty) and becomes `done`.

Nothing else changes: `n` keeps its labels, title, priority, assignee, parent, estimate and sprint, and `m` does not get the blockers of `n`. When this would make an item wait for itself or be a part of itself, it is refused with `cycle` (see no-cycle, no-part-of-itself). It is also refused as the standing statements say: see no-new-blocker-when-done (design decision: that earlier rule stays in force) and archived-refused.

## Archive

### archive
`{"do": "archive", "item": n}` puts item `n` away: it sets its field `archived` to `true` and answers only `ok`. The item must be `done`, otherwise `wrong_state`. An item archived already is refused with `archived`. It changes no other field and no other item. An archived item stays `done`, and stays in `blocked_by` and `parent` of other items, which `show` and `journal` give as before (design decision: these are fields, not lists of items).

### unarchive
`{"do": "unarchive", "item": n}` brings item `n` back: it sets `archived` to `false` and answers only `ok`. If the item's assignee was removed (see remove-user) while it was archived, it also sets `assignee` to `null`, even if a new user has the name by then (design decision, added with the requirement on removing users: the item would otherwise belong to nobody who exists, or to the new user, who has nothing of the old one). An item that is not archived is refused with `wrong_state`.

### archived-counts-as-done
For the items that wait for it, an archived item still counts as done: it does not block them. As a part it also counts as done, so it does not stop its parent being closed.

### archived-left-out (standing)
An archived item appears in no list, search, count or sum, also not in those added later; only `show` and `journal` still give it.
- create: does not concern it, its answer holds no list of items, no count and no sum
- show: still gives an archived item, with all its fields
- start: does not concern it, its answer holds no list of items, no count and no sum
- close: does not concern it, its answer holds no list of items, no count and no sum
- reopen: does not concern it, its answer holds no list of items, no count and no sum
- set_priority: does not concern it, its answer holds no list of items, no count and no sum
- list: leaves archived items out, before `first` cuts
- journal: still gives the entries of an archived item
- edit: does not concern it, its answer holds no list of items, no count and no sum
- add_label: does not concern it, its answer holds no list of items, no count and no sum
- remove_label: does not concern it, its answer holds no list of items, no count and no sum
- rename_label: does not concern it, its answer holds no list of items, no count and no sum
- add_user: does not concern it, its answer holds no list of items, no count and no sum
- assign: does not concern it, its answer holds no list of items, no count and no sum
- block: does not concern it, its answer holds no list of items, no count and no sum
- unblock: does not concern it, its answer holds no list of items, no count and no sum
- set_parent: does not concern it, its answer holds no list of items, no count and no sum
- search: leaves archived items out, before `first` cuts, whatever the conditions
- archive: does not concern it, its answer holds no list of items, no count and no sum
- unarchive: does not concern it, its answer holds no list of items, no count and no sum
- set_estimate: does not concern it, its answer holds no list of items, no count and no sum
- load: leaves archived items out of `hours`, `count` and both sides of `share`
- set_role: does not concern it, its answer holds no list of items, no count and no sum
- protect: does not concern it, its answer holds no list of items, no count and no sum
- set_limit: does not concern it, its answer holds no list of items, no count and no sum
- merge: does not concern it, its answer holds no list of items, no count and no sum
- bulk: does not concern it, its answer holds no list of items, no count and no sum
- add_sprint: does not concern it, its answer holds no list of items, no count and no sum
- plan: does not concern it, its answer holds no list of items, no count and no sum
- sprint: leaves archived items out of `items` (before `first` cuts), `hours` and `progress`
- close_sprint: does not concern it, its answer holds no list of items, no count and no sum
- watch: does not concern it, its answer holds no list of items, no count and no sum
- unwatch: does not concern it, its answer holds no list of items, no count and no sum
- inbox: leaves out the notices of items that are archived now, also those written before; they are back after `unarchive`
- remove_user: does not concern it, its answer holds no list of items, no count and no sum

### archived-refused (standing)
Except for `unarchive` (and `show` and `journal`, which only give it), every command that names an archived item or would change it in any way is refused with `archived` (see error-order for its place: directly before `wrong_state`).
- create: refused if `parent` is archived, or an item `parent` is a part of, directly or over others (the new item would open it)
- show: accepted, it still gives an archived item
- start: refused if `item` is archived
- close: refused if `item` is archived
- reopen: refused if `item` is archived, or an item it is a part of, directly or over others (it would open it)
- set_priority: refused if `item` is archived, also for the same priority
- list: does not concern it, it names no item and changes nothing
- journal: accepted, it still gives an archived item
- edit: refused if `item` is archived, also for the same title
- add_label: refused if `item` is archived, also if it has the label
- remove_label: refused if `item` is archived, also if it has not the label
- rename_label: does not concern it, it names no item and is accepted; it leaves archived items as they are and so changes none (see rename-label)
- add_user: does not concern it, it names no item and changes none
- assign: refused if `item` is archived, also for the same assignee
- block: refused if `item` or `blocker` is archived, also if it blocks already
- unblock: refused if `item` or `blocker` is archived, also if it does not block
- set_parent: refused if `item` or `parent` is archived, or if `item` is not `done` and an item `parent` is a part of, directly or over others, is archived (it would open it). Taking an item out of an archived parent (`null` or another parent) is accepted: the parent is not named and no field of it changes (design decision)
- search: does not concern it, it names no item and changes nothing
- archive: refused if `item` is archived already
- unarchive: accepted, it is the exception
- set_estimate: refused if `item` is archived, also for the same estimate
- load: does not concern it, it names no item and changes nothing
- set_role: does not concern it, it names no item and changes none
- protect: does not concern it, it names no item and changes none
- set_limit: does not concern it, it names no item and changes none
- merge: refused if `item` or `into` is archived, or an archived item is a part of `item` or waits for it (it would be changed)
- bulk: each step is refused as the command in `change` is
- add_sprint: does not concern it, it names no item and changes none
- plan: refused if `item` is archived, also for the same sprint
- sprint: does not concern it, it names no item and changes nothing
- close_sprint: does not concern it, it names no item; an archived item is `done`, so it keeps its sprint and is not changed
- watch: refused if `item` is archived, also if the user watches it already
- unwatch: refused if `item` is archived, also if the user does not watch it
- inbox: does not concern it, it names no item and changes nothing
- remove_user: does not concern it, it names no item; it is accepted when the user has archived items and does not change them (see remove-user)

## Limits on work

### set-limit
`{"do": "set_limit", "user": u, "limit": k}` sets the limit of the user `u` (see user-given) to `k` and answers `before` (see set-before). The limit says how many items assigned to the user can be `doing` at the same time (see work-limit). `k` is a whole number of at least 0, with no upper limit, or `null` for no limit; anything else (negative, fraction, string, boolean) is `bad_value`. A number written `2.0` counts as whole and is kept as 2 (design decision, as for `first`). `null` as `u` is `unknown_user`. At the start, also for users added later, there is no limit (`null`). Setting the limit the user already has is accepted. A limit below the present number of `doing` items is accepted and changes no item.

### work-limit (standing)
No command may raise the number of a user's items that are `doing` when that number is then above the user's limit: `too_much_work`. A command that leaves the number as it is or lowers it is not refused for this, also while the number is above the limit.
- create: does not concern it, a new item is `open` and assigned to nobody; the items it reopens only stop being `doing`
- show: does not concern it, changes nothing
- start: refused if the item's assignee has as many `doing` items as their limit, or more; an item without assignee is not limited
- close: does not concern it, it can only lower the number
- reopen: does not concern it, `done` becomes `open`, and the items above it only stop being `doing`
- set_priority: does not concern it, changes no state and no assignee
- list: does not concern it, it only reads
- journal: does not concern it, it only reads
- edit: does not concern it, changes no state and no assignee
- add_label: does not concern it, changes no state and no assignee
- remove_label: does not concern it, changes no state and no assignee
- rename_label: does not concern it, changes no state and no assignee
- add_user: does not concern it, a new user has no items and no limit
- assign: refused if the item is `doing`, `user` is not its assignee already and has as many `doing` items as their limit, or more; assigning the same user again or `null` is accepted
- block: does not concern it, changes no state and no assignee
- unblock: does not concern it, changes no state and no assignee
- set_parent: does not concern it, the items it reopens only stop being `doing`
- search: does not concern it, it only reads
- archive: does not concern it, it takes only a `done` item
- unarchive: does not concern it, the item it brings back is `done`
- set_estimate: does not concern it, the limit counts items, not hours
- load: does not concern it, it only reads; its `count` is of all items that are not `done`
- set_role: does not concern it, changes no item
- protect: does not concern it, changes no item
- set_limit: accepted also below the present number; no item changes
- merge: does not concern it, it makes no item `doing` and changes no assignee; `item` becoming `done` can only lower the number
- bulk: each step is checked as the command in `change` is, counting what the earlier steps did
- add_sprint: does not concern it, changes no item
- plan: does not concern it, changes no state and no assignee
- sprint: does not concern it, it only reads
- close_sprint: does not concern it, changes no state and no assignee
- watch: does not concern it, changes no state and no assignee
- unwatch: does not concern it, changes no state and no assignee
- inbox: does not concern it, it only reads
- remove_user: does not concern it, it only takes items from the removed user

## Many at once

### bulk
`{"do": "bulk", "items": [n, ...], "change": {"do": c, ...}}` gives the command `change` for each number in `items`, one after the other in the order of `items`, each as if the field `item` with that number was added to `change` (an `item` already in `change` is replaced; design decision), and answers only `ok`. Each step acts on what the earlier steps left, with all that follows from them (reopening). A number listed twice gets the command twice, so for example `close` is then refused. With empty `items` nothing happens and it is accepted, whatever the other fields of `change` hold (design decision). `change` must name a command that can be given in bulk (see can-be-bulked), otherwise `bad_value` without `item`, also with empty `items`. When a step is refused, the whole bulk is refused and changes nothing; the answer is that step's error with the additional field `item`, the number from `items` (also if the error is about another item or a user that `change` names): `{"ok": false, "error": "wrong_state", "item": 3}`. For `by` see by-field.

### can-be-bulked (standing)
`change` of `bulk` can be every command, also one added later, that has a field `item` and does not only read; any other `do`, also an unknown one, is `bad_value`.
- create: not possible, it has no field `item`
- show: not possible, it only reads
- start: possible
- close: possible
- reopen: possible
- set_priority: possible
- list: not possible, it only reads
- journal: not possible, it only reads
- edit: possible
- add_label: possible
- remove_label: possible
- rename_label: not possible, it has no field `item`
- add_user: not possible, it has no field `item`
- assign: possible
- block: possible; each of `items` is the waiting item, `blocker` stays as in `change`
- unblock: possible; each of `items` is the waiting item, `blocker` stays as in `change`
- set_parent: possible
- search: not possible, it only reads
- archive: possible
- unarchive: possible
- set_estimate: possible
- load: not possible, it only reads
- set_role: not possible, it has no field `item`
- protect: not possible, it has no field `item`
- set_limit: not possible, it has no field `item`
- merge: possible; each of `items` is merged into `into`, one after the other
- bulk: not possible, it has no field `item` (it has `items`)
- add_sprint: not possible, it has no field `item`
- plan: possible
- sprint: not possible, it only reads
- close_sprint: not possible, it has no field `item`
- watch: possible; `user` stays as in `change`
- unwatch: possible; `user` stays as in `change`
- inbox: not possible, it only reads
- remove_user: not possible, it has no field `item`

## Sprints

### add-sprint
A sprint is a period of work with room for so many hours, its capacity. `{"do": "add_sprint", "sprint": s, "capacity": c}` adds the sprint `s` (see names) and answers only `ok`. `c` is a whole number of at least 0, with no upper limit; anything else (negative, fraction, string, boolean, `null`) is `bad_value`. A number written `2.0` counts as whole (design decision, as for `first`). A name already in use by a sprint, also a closed one (see closed-sprint), compared after dropping blanks, is `exists`. Upper and lower case differ (design decision, as for users). Sprints and users have separate names.

### sprint-given
Where a command carries a sprint to refer to one, blanks around the name are dropped before it is looked up; case counts (design decisions, as for users).

### unknown-sprint (standing)
A command that refers to a sprint which does not exist is refused with `unknown_sprint`; so is one that refers to a closed sprint, except `sprint` (see closed-sprint; added with the requirement on closing sprints). `null` where a command allows it means no sprint and is no such reference.
- create: does not concern it, names no sprint
- show: does not concern it, names no sprint
- start: does not concern it, names no sprint
- close: does not concern it, names no sprint
- reopen: does not concern it, names no sprint
- set_priority: does not concern it, names no sprint
- list: does not concern it, names no sprint
- journal: does not concern it, names no sprint
- edit: does not concern it, names no sprint
- add_label: does not concern it, names no sprint
- remove_label: does not concern it, names no sprint
- rename_label: does not concern it, names no sprint
- add_user: does not concern it, names no sprint
- assign: does not concern it, names no sprint
- block: does not concern it, names no sprint
- unblock: does not concern it, names no sprint
- set_parent: does not concern it, names no sprint
- search: does not concern it, names no sprint
- archive: does not concern it, names no sprint
- unarchive: does not concern it, names no sprint
- set_estimate: does not concern it, names no sprint
- load: does not concern it, names no sprint
- set_role: does not concern it, names no sprint
- protect: does not concern it, names no sprint
- set_limit: does not concern it, names no sprint
- merge: does not concern it, names no sprint
- bulk: as the command in `change` is for the sprint it names
- add_sprint: does not concern it, its `sprint` is a new name, not a reference
- plan: refused; `null` is accepted
- sprint: refused; `null` is refused too, as it names no sprint (design decision)
- close_sprint: refused, for `sprint` and for `into`; `null` is accepted for `into` and refused for `sprint`
- watch: does not concern it, names no sprint
- unwatch: does not concern it, names no sprint
- inbox: does not concern it, names no sprint
- remove_user: does not concern it, names no sprint

### close-sprint
`{"do": "close_sprint", "sprint": s, "into": t}` ends the sprint `s` (see sprint-given) and answers only `ok`. Its items that are not `done` (`open` and `doing`) go to the sprint `t`, or to no sprint if `t` is `null`; their state stays. Its `done` items, also archived ones, keep `s`. `s` and `t` naming the same sprint (compared after dropping blanks, case counts), also one that does not exist, is `bad_value`. `null` as `s` is `unknown_sprint`, also when `t` is `null` too. A sprint without items can be closed. See closed-sprint and sprint-full.

### closed-sprint (standing)
A closed sprint still answers `sprint`, and its name stays taken (`add_sprint` answers `exists`); for every other command, also those added later, that refers to it, it is `unknown_sprint`. It cannot be opened again. Items can still have it in `sprint`: the done ones it kept. Such an item can be reopened and then stays in the closed sprint, and can be planned elsewhere or into none. The capacity stays in force for the closed sprint's hours (design decision: sprint-full is about every sprint that `sprint` answers for), so such a reopening, or raising such an item's estimate, can be refused with `sprint_full`.
- create: does not concern it, names no sprint
- show: does not concern it, names no sprint; gives the name of a closed sprint in `sprint` of an item as it is
- start: does not concern it, names no sprint
- close: does not concern it, names no sprint
- reopen: does not concern it, names no sprint; an item it opens keeps its closed sprint (see sprint-full)
- set_priority: does not concern it, names no sprint
- list: does not concern it, names no sprint
- journal: does not concern it, names no sprint; its entries give names of closed sprints as they are
- edit: does not concern it, names no sprint
- add_label: does not concern it, names no sprint
- remove_label: does not concern it, names no sprint
- rename_label: does not concern it, names no sprint
- add_user: does not concern it, names no sprint
- assign: does not concern it, names no sprint
- block: does not concern it, names no sprint
- unblock: does not concern it, names no sprint
- set_parent: does not concern it, names no sprint
- search: does not concern it, names no sprint
- archive: does not concern it, names no sprint
- unarchive: does not concern it, names no sprint
- set_estimate: does not concern it, names no sprint
- load: does not concern it, names no sprint
- set_role: does not concern it, names no sprint
- protect: does not concern it, names no sprint
- set_limit: does not concern it, names no sprint
- merge: does not concern it, names no sprint
- bulk: as the command in `change` is, so `plan` into a closed sprint is `unknown_sprint`
- add_sprint: the name of a closed sprint stays taken: `exists`
- plan: a closed sprint is `unknown_sprint`, also if the item is in it already
- sprint: answers a closed sprint as any other
- close_sprint: a closed sprint is `unknown_sprint`, as `sprint` and as `into`, so no sprint is closed twice
- watch: does not concern it, names no sprint
- unwatch: does not concern it, names no sprint
- inbox: does not concern it, names no sprint
- remove_user: does not concern it, names no sprint

### plan
`{"do": "plan", "item": n, "sprint": s}` sets the field `sprint` of item `n` to the sprint `s` (see sprint-given), or to none if `s` is `null`, and answers only `ok`. It replaces an earlier sprint. It works on an item in any state (an archived one is refused), and planning into the sprint the item is in already is accepted (design decisions), unless that sprint is closed: then it is `unknown_sprint` (see closed-sprint; changed with the requirement on closing sprints, as a closed sprint is unknown to every command but `sprint`). See sprint-full.

### sprint-view
`{"do": "sprint", "sprint": s}` answers `items`: a list (see item-lists) of the items in the sprint `s` (see sprint-given; also a closed one, see closed-sprint) that are not archived; `hours`: the sum of their estimates, without done ones (see done-hours-count-nowhere); `progress`: the percentage (see percentages) of these items that are `done`. It only reads and takes `first` (see first).

### sprint-full (standing)
No command, also none added later, may raise the hours of a sprint (the `hours` that `sprint` answers: estimates of its items that are neither done nor archived) when they are then above its capacity: `sprint_full`. What counts is the sum before and after the whole command, with all that follows from it (reopening); in `bulk`, before and after each step. A command that leaves the sum as it is or lowers it is not refused for this, also while the sum is above the capacity (which happens only if a later command allows it).
- create: refused if a new part of a done item reopens items whose hours then overfill a sprint
- show: does not concern it, changes nothing
- start: does not concern it, `open` to `doing` changes no sum
- close: does not concern it, it can only lower a sum
- reopen: refused if the hours of the item, and of the items above it that open, overfill a sprint
- set_priority: does not concern it, changes no sum
- list: does not concern it, it only reads
- journal: does not concern it, it only reads
- edit: does not concern it, changes no sum
- add_label: does not concern it, changes no sum
- remove_label: does not concern it, changes no sum
- rename_label: does not concern it, changes no sum
- add_user: does not concern it, changes no sum
- assign: does not concern it, changes no sum
- block: does not concern it, changes no sum
- unblock: does not concern it, changes no sum
- set_parent: refused if the done items it reopens then overfill a sprint
- search: does not concern it, it only reads
- archive: does not concern it, it takes only a `done` item, which counts nowhere
- unarchive: does not concern it, the item it brings back is `done`
- set_estimate: refused if it raises the estimate of an item that is not done, in a sprint, and the sum is then above the capacity; lowering it is accepted
- load: does not concern it, it only reads
- set_role: does not concern it, changes no sum
- protect: does not concern it, changes no sum
- set_limit: does not concern it, changes no sum
- merge: does not concern it, `item` becomes `done`, no item moves between sprints and none is reopened
- bulk: each step is checked as the command in `change` is, counting what the earlier steps did; so a step can be refused although a later one would make room
- add_sprint: does not concern it, a new sprint has no items
- plan: refused if the item is not done, has an estimate above 0, is not in the sprint already and the sum is then above the capacity; `null` is accepted
- sprint: does not concern it, it only reads
- close_sprint: refused if the items moved raise the hours of `into` and these are then above its capacity; then nothing moves and `sprint` stays open. `into` `null` is never refused for this
- watch: does not concern it, changes no sum
- unwatch: does not concern it, changes no sum
- inbox: does not concern it, it only reads
- remove_user: does not concern it, changes no sum

## Watching

### watch
`{"do": "watch", "item": n, "user": u}` makes the user `u` (see user-given; `null` is `unknown_user`) watch item `n`, and answers only `ok`. If `u` watches it already, the command is accepted and changes nothing. It works on an item in any state (an archived one is refused, see archived-refused). Who watches what is no field of an item: `show` does not give it and it is not journaled. `u` need not be the user in `by` (design decision).

### unwatch
`{"do": "unwatch", "item": n, "user": u}` ends that `u` watches item `n` and answers only `ok`. If `u` does not watch it, the command is accepted and changes nothing. Notices `u` got before stay (until `u` is removed, see remove-user). Otherwise it is like watch.

### watched-notices (standing)
Every entry written to the journal of an item (see journaled-changes), by whatever command, also those added later, gives a notice to each user who is watching the item when it is written, except to the user named in the command's `by` (blanks dropped). A user gets no notices for entries written before they watched or after they stopped. Watching stays with the item it was set on, also when that item is merged into another (design decision).
- create: notices for the entries in the items it reopens
- show: gives none, writes no entry
- start: one per entry
- close: one per entry
- reopen: one per entry, also of the items above that open
- set_priority: one per entry
- list: gives none, writes no entry
- journal: gives none, writes no entry
- edit: one per entry
- add_label: one per entry
- remove_label: one per entry
- rename_label: one per entry, in every item it changes
- add_user: gives none, writes no entry
- assign: one per entry
- block: one per entry
- unblock: one per entry
- set_parent: one per entry, also of reopened items
- search: gives none, writes no entry
- archive: one per entry; `inbox` leaves it out while the item is archived (see archived-left-out)
- unarchive: one per entry
- set_estimate: one per entry
- load: gives none, writes no entry
- set_role: gives none, writes no entry
- protect: gives none, writes no entry
- set_limit: gives none, writes no entry
- merge: one per entry, in every item it changes
- bulk: one per entry of the whole bulk, which is one command; none for a field that has the same value again
- add_sprint: gives none, writes no entry
- plan: one per entry
- sprint: gives none, writes no entry
- close_sprint: one per entry, in every item it moves
- watch: gives none, writes no entry
- unwatch: gives none, writes no entry
- inbox: gives none, writes no entry
- remove_user: one per entry, to the watchers that remain; the removed user gets none

### inbox
`{"do": "inbox", "user": u}` answers `notices`: the list of the notices of the user `u` (see user-given; `null` is `unknown_user`), each an object with exactly `item` (the number) and `field` (the `field` of the journal entry), for example `{"item": 1, "field": "state"}`. See watched-notices. The order is: newer commands first (see newest-first); within one command by item number, smallest first, and within one item by field name, alphabetically. It only reads: notices stay after being read, until the user is removed (see remove-user). It takes `first` (see first) and leaves out archived items (see archived-left-out). Anyone can ask for any user's inbox (design decision).

## Design

### design-split
`main.py` only reads and writes lines. `tracker.py` holds the items, users, sprints and commands.

### design-commands
A new command is a method of `Tracker` entered in its command table; if it only reads, it is also named in `READING_COMMANDS`, otherwise protection covers it by itself, and `bulk` takes it by itself; if it changes something but has no field `item`, it is named in `ITEMLESS_CHANGES`. It returns the answer's fields without `ok`, or raises `Refused(code)`. It does all its checks, in the order of error-order, before it changes anything; only `bulk`, which cannot know the errors of a later step beforehand, and the check of `sprint_full` (see design-sprint-full) instead put back a copy of the data (`Tracker._copy_of_data`).

### design-first
A command that only reads and answers a list is entered in the command table wrapped in `limitable`, which gives it `first`. It checks `first` before the command runs, which fits error-order because `bad_value` comes before all errors a command raises.

### design-state
A command changes the state of an existing item through `Tracker._change_state`, which checks `archived` (for reopening also in all above), `wrong_state` and then, for `done`, `blocked`. Then it checks `open_parts` for `done` and `too_much_work` for `doing`, as its own last checks (`sprint_full` follows them, see design-sprint-full). A command that changes state in another way must check, as its last checks and in this order, `blocked` (`Tracker._is_blocked`) and `open_parts` (`Tracker._has_open_parts`) if it makes an item `done`, and `too_much_work` if it makes an item `doing`. `merge` needs none of these: the item it makes `done` waits for nothing and has no parts afterwards.

### design-work-limit
A command that gives a user one more `doing` item, by state or by assignee, calls `Tracker._refuse_too_much_work` for that user before it changes anything, as its last check. It asks for room for exactly one more; a command that could add several at once must count them all.

### design-item
`Item` is a dataclass; `show` answers what `Tracker._shown` returns, which is all declared fields, so a new field declared there is shown. Lists of items name their fields one by one (see design-item-lists).

### design-item-lists
Every list of items in an answer is built by `Tracker._item_list`, which sorts it and picks its fields.

### design-percentages
Every percentage is computed by `_percentage` in `tracker.py`: `100 * part // whole` in integers (no float rounding errors), and 100 if `whole` is 0.

### design-hours
Every sum of hours, also one checked against a limit, is made by `_hours` in `tracker.py`, which leaves out done items. It is given items from `Tracker._unarchived_items`.

### design-sprint-full
No command checks `sprint_full` itself: `Tracker._carry_out` compares the hours of every sprint before the handler and after the reopening, and puts the data back if one was overfilled. So it covers later commands and reopening, and being after all other checks it is last in error-order. What the copy holds: see design-by.

### design-closed-sprint
Closed sprints stay in `Tracker._sprints` and are also named in `Tracker._closed_sprints`. A command looks a sprint up with `Tracker._find_sprint` or `Tracker._find_real_sprint`, which refuse closed ones by themselves; only `sprint` passes `closed_too`.

### design-journal
`Tracker._run_journaled` wraps every command: it takes `_shown` of all items before and after it and enters the differences in `Tracker._journals`, newest first. Between the command and the comparison `Tracker._carry_out` calls `Tracker._reopen_unfinished`, so no command has to reopen anything itself. It also writes the command's `by` into the entries. So a command writes no entries itself, and one that changes several items or fields is covered. `Tracker._carry_out` is what every command, also each step of `bulk`, goes through: check of `by`, handler, reopening. A field that `show` gives but that is not declared in `Item` (for example a computed one) must be added in `_shown`, as a fresh value, so that it is journaled too.

### design-notices
`Tracker._run_journaled` hands the entries it writes, in item order, to `Tracker._notify`, which fills `Tracker._inboxes`. So no command gives notices itself. Watchers are kept in `Tracker._watchers`, not in `Item`, so they are not shown or journaled.

### design-removed-assignee
An archived item keeps the name of its removed assignee, so the name alone does not tell it from a new user's. `Tracker._left_by_assignee` holds the numbers of such items; `unarchive` unassigns them. A later command that reads the assignee of archived items, or gives users something by name, must take this into account.

### design-guests
The commands a guest may give under protection are named in `GUEST_COMMANDS`.

### design-archive
A command that changes an item it names looks it up and then calls `Tracker._refuse_archived` after all its checks for `unknown_item`, `unknown_user` and `exists` (`Tracker._find_unarchived` does both where there is nothing in between). It passes it also every item it would change without naming it, such as those a reopening would open. Lists, searches, counts and sums take their items from `Tracker._unarchived_items`; the rules on states and parts use all items.

### design-by
`by` is checked for every command, so no command does it itself: first `not_allowed` in `Tracker.answer` (`Tracker._check_allowed`), then, for a `by` that names no user, `Tracker._carry_out` calls `Tracker._refuse_unknown_giver`. As `unknown_user` stands in the middle of the error order, that one runs the command on the real data, puts a copy (`Tracker._copy_of_data`) of everything but the command table and the journals (which no handler changes) back (of the inboxes a shallow one: `remove_user` drops a whole inbox, no handler changes one; so changed with the requirement on removing users), and answers the command's own error only if it is in `BEFORE_UNKNOWN_USER` or is `unknown_user` (so that `bulk` can name the item). An error added to the order before `unknown_user` must be added there. All that commands change must be kept in attributes of `Tracker`.
