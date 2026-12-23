# Statements

## Program

- **start**: The program is started with `python3 main.py` and uses only the Python standard library.
- **protocol**: It reads one JSON object per line from standard input (UTF-8) and writes one JSON object per line to standard output, the answer to that command, before it reads the next line. It ends when the input ends.
- **memory-only**: Everything is kept in memory; nothing outlasts the run.
- **command-field**: The field `do` names the command. Every command may be assumed to have the fields it needs, with the right JSON type. Every command may also carry `by` (see given-by). Changed: requirement 12 added `by`.

## Items

- **item-fields**: An item has `item` (its number), `title`, `state` (`open`, `doing` or `done`), `priority`, `labels`, `assignee`, `blocked_by`, `parent`, `archived` and `estimate`. Changed: requirement 2 (starting work) added `doing`; requirement 3 (priorities) added `priority`; requirement 5 (titles and labels) added `labels`; requirement 6 (users) added `assignee`; requirement 7 (blocking) added `blocked_by`; requirement 8 (parts) added `parent`; requirement 10 (archive) added `archived`; requirement 11 (estimates) added `estimate`.
- **create**: `create` with `title` makes an item in state `open` and answers with `item`, its number: 1, 2, 3, ... A refused `create` uses up no number. It may carry `parent` (see parent). Changed: requirement 8 added `parent`.
- **title**: White space around a title is dropped; a title that is then empty is refused with `bad_value`. This holds for `create` and `edit`. Changed: requirement 5 added `edit`.
- **show**: `show` with `item` answers with every field of the item, under its name, including fields added by later requirements.
- **start-work**: `start` with `item` changes `open` to `doing`; an item in any other state is refused with `wrong_state`. A waiting item is refused (see blocked). Changed: requirement 7 added `blocked`.
- **close**: `close` with `item` changes `open` or `doing` to `done`; an item already `done` is refused with `wrong_state`. Changed: requirement 2 added `doing`, from which closing works too; requirement 7 added the refusal of a waiting item (see blocked); requirement 8 added the refusal of an item with a part that is not done (see open-parts).
- **reopen**: `reopen` with `item` changes `done` to `open`; an item that is not `done` (`open` or `doing`) is refused with `wrong_state`. Done items it is a part of become open too (see done-has-done-parts). Changed: requirement 8 added that.
- **priority**: An item's `priority` is a whole number from 1 to 5, where 1 comes first. A new item has priority 3.
- **set-priority**: `set_priority` with `item` and `priority` sets the priority of the item, in any state, and changes nothing else; setting the priority it already has is accepted. A number that is not a whole number from 1 to 5 (such as 0, 6 or 2.5) is refused with `bad_value`. A whole number written with a decimal point (2.0) is accepted and kept as 2.
- **list**: `list` answers with `items`, a list of items (see item-lists) holding every item that is not archived, unless list-by-state narrows it. Changed: requirement 10 left archived items out; requirement 2 added the filter; requirement 3 changed the form and order of the entries.
- **list-by-state**: `list` may carry `state`, one of `open`, `doing`, `done`; then `items` holds only the items in that state (possibly none), in the order and form of item-lists. Changed: requirement 3 changed that order and form. Any other string is refused with `bad_value`; the value is taken exactly as sent (no trimming, case matters). Without `state`, all items are listed. Archived items are never listed (see archived-hidden; added by requirement 10). `search` reads its `state` the same way (see search-state). Changed: requirement 9 added `search`.
- **edit**: `edit` with `item` and `title` sets the title of the item (see title), in any state, and changes nothing else; setting the title it already has is accepted.
- **labels**: An item's `labels` is a list of texts in alphabetical order (by character code), each at most once. A new item has `[]`.
- **add-label**: `add_label` with `item` and `label` puts the label (see label-text) into the item's `labels`, in any state, and changes nothing else; adding a label that is there is accepted and changes nothing.
- **remove-label**: `remove_label` with `item` and `label` takes the label (see label-text) out of the item's `labels`, in any state, and changes nothing else; removing a label that is not there is accepted and changes nothing.
- **search**: `search` answers with `items`, the list (see item-lists) of all items that are not archived and meet all the conditions the command gives, possibly none. It may carry `text`, `label`, `state` and `assignee`, each of which can be left out; with none of them, every item that is not archived is listed. It changes nothing. Changed: requirement 10 left archived items out.
- **search-text**: `text` is met when it stands anywhere in the title, as one piece, without regard to upper and lower case (compared by Unicode case folding, so `STRASSE` finds `Straße`). It is taken exactly as sent otherwise: nothing is trimmed, and the empty text is in every title.
- **search-label**: `label` (see label-text) is met when it is one of the item's `labels`, as a whole.
- **search-state**: `state` is met by items in that state; it is read and refused as in list-by-state.
- **search-assignee**: `assignee` with a user's name (see user-name) is met by the items assigned to that user; `null` is met by the items assigned to nobody. Leaving `assignee` out is different from `null`: it sets no condition.

## Users

- **add-user**: `add_user` with `user` (a name) adds a user of that name. A name that a user already has is refused with `exists`. A new run has no users.
- **user-name**: A user name is taken exactly as sent: nothing is trimmed, case matters (`ann`, `Ann` and ` ann` are three names), and any text is a name, the empty one included. The rules of title and label-text do not apply to it.
- **assignee**: An item's `assignee` is the name of a user, or `null`, which means nobody. A new item has `null`.
- **assign**: `assign` with `item` and `user` (a name or `null`) sets the `assignee` of the item to it, in any state, and changes nothing else; `null` takes the assignee away. Assigning what the item already has is accepted. A user may be assigned to any number of items.

- **roles**: Every user has a role, `member` or `guest`. A new user is a `member`.
- **set-role**: `set_role` with `user` and `role` gives that user the role and changes nothing else; giving the role the user has is accepted. A `role` other than exactly `member` or `guest` (no trimming, case matters) is refused with `bad_value`. It may be used on any user, the giver included.
- **protect**: `protect` with `on` (`true` or `false`) switches protection on or off and changes nothing else; setting what is already so is accepted. A new run has protection off. Protection can be switched on when there is no member; then no command can switch it off again.

## Limits

- **limit**: A user has a limit: how many of the items assigned to them can be `doing` at the same time. It is a whole number of at least 0, or none (`null`). A new user has none.
- **set-limit**: `set_limit` with `user` and `limit` (a number or `null`) sets the limit of that user; `null` takes it away. It changes nothing else: a limit below the present number of doing items is accepted and the items stay as they are. Setting the limit the user has is accepted. A number that is not a whole number of at least 0 (such as -1 or 2.5) is refused with `bad_value`; there is no upper limit. A whole number written with a decimal point (2.0) is accepted and kept as 2. It may be used on any user, the giver included.

## Blocking

- **blocked-by**: An item's `blocked_by` is the list of the numbers of the items it waits for, as whole numbers, smallest first, each at most once. A new item has `[]`. An entry stays when the item waited for is done, and when it is reopened. `merge` replaces and drops entries (see merge-waiting, merge-item; changed by requirement 14).
- **block**: `block` with `item` and `blocker` (an item number) makes `item` wait for `blocker`: `blocker` goes into the `blocked_by` of `item`. It changes nothing else. Blocking by an item that is there already is accepted and changes nothing, also when `item` is done. It works in any state of `blocker` (also done), and for `item` open or doing; a doing item stays doing. For a done `item` see no-new-blocker-when-done; for loops see no-cycle. Changed: requirement 12 renamed the field `by` to `blocker`, as `by` now names the user who gives a command.
- **unblock**: `unblock` with `item` and `blocker` takes `blocker` out of the `blocked_by` of `item`, in any state, and changes nothing else; taking out what is not there is accepted and changes nothing. Changed: requirement 12 renamed `by` to `blocker`.

## Parts

- **parent**: An item's `parent` is the number (a whole number) of the item it is a part of, or `null`, which means none. A new item has `null`, unless `create` carries `parent`, a number or `null`; then the new item has that. A part of an item is an item whose `parent` is that item; "its parts" means only these, not the parts of parts. An item may have any number of parts. `parent` and `blocked_by` are independent of each other: parts and blockers follow only their own rules.
- **set-parent**: `set_parent` with `item` and `parent` (a number or `null`) sets the `parent` of the item, in any state of both, replacing an earlier one; `null` takes it away. Setting what the item already has is accepted. It changes nothing else, apart from what done-has-done-parts does.

## Archive

- **archived-field**: An item's `archived` is `true` or `false`. A new item has `false`.
- **archive**: `archive` with `item` sets `archived` to `true` and changes nothing else. The item must be `done`, otherwise `wrong_state`; an item that is archived already is refused with `archived` (see archived-unchangeable). Waiting for an item that is not done does not prevent it.
- **unarchive**: `unarchive` with `item` sets `archived` to `false` and changes nothing else; on an item that is not archived it is refused with `wrong_state`.
- **archived-counts-as-done**: An archived item keeps its state `done`, and stays in the `blocked_by` and as `parent` of other items: an item that waits for it is not blocked by it, and as a part it does not keep its parent from being closed.

## Estimates

- **estimate-field**: An item's `estimate` is the hours of work estimated for it, a whole number of at least 0. A new item has 0.
- **set-estimate**: `set_estimate` with `item` and `hours` sets the `estimate` of the item, in any state, and changes nothing else; setting the estimate it already has is accepted. A number that is not a whole number of at least 0 (such as -1 or 2.5) is refused with `bad_value`; there is no upper limit. A whole number written with a decimal point (5.0) is accepted and kept as 5.
- **load**: `load` with `user` answers with `hours`, the sum of the estimates of all items assigned to that user that are not done (`open` or `doing`, waiting ones and parts included), and `count`, the number of these items (also those with estimate 0). Each item counts with its own estimate only: the estimates of its parts are not added to it. A user with no such items gets 0 and 0. It changes nothing.

## Merging

- **merge**: `merge` with `item` and `into` (item numbers) is for two items that turned out to be the same: `item` is merged into `into`. Both must not be done (`open` or `doing`), otherwise `wrong_state`. The same number twice (1 and 1.0 are the same) is refused with `bad_value`, also when there is no item of that number. It makes exactly the changes of merge-labels, merge-parts, merge-waiting and merge-item, all at once; everything else stays as it is, such as the title, priority, assignee, estimate, parent and state of `into`.
- **merge-labels**: `into` gets the labels of `item` in addition to its own (each once, in the order of labels). The labels of `item` stay.
- **merge-parts**: Every part of `item` (done and archived ones too, but see archived-unchangeable) becomes a part of `into`. Parts of those parts stay where they are. What `item` is a part of stays.
- **merge-waiting**: In the `blocked_by` of every item that waits for `item` (done and archived ones too, but see archived-unchangeable and no-new-blocker-when-done), `item` is replaced by `into`; `into` stands there once.
- **merge-item**: `item` no longer waits for anything (`blocked_by` becomes `[]`, and its blockers are not given to `into`) and becomes `done`, whatever it waited for and whatever parts it had before.
- **merge-cycle**: A merge after which an item would wait for itself or be a part of itself, directly or over other items, is refused with `cycle`; for example when `into` waits for `item` or is a part of it, directly or over others. That `item` waits for `into` directly, or is a part of `into`, is no reason to refuse.

## Journal

- **journal**: `journal` with `item` answers with `entries`, the list of the journal entries of that item (see journal-changes), oldest first; an item without changes has `[]`. Each entry is exactly `{"field": <name>, "from": <value before>, "to": <value after>, "by": <user or null>}`, with the name and values as `show` gives them; `by` is the `by` of the command that caused the change, or `null` when it had none. This holds also for changes to items the command does not name (such as reopened parents). For example `{"field": "state", "from": "open", "to": "doing", "by": "ann"}`. Changed: requirement 12 added `by`. It works for an item in any state.

## Standing

- **journal-changes** (standing): Every change of any field that `show` gives, by any command, is one entry in the journal of the item changed, also for fields added later. What counts is the value before and after the whole command: a field that has the same value again gets no entry. When one command changes several fields of an item, their entries come in the alphabetical order of the field names. Creating an item writes nothing in the journal of the new item; other items it changes get their entries. Each entry carries `by` (see journal). Changed: requirement 8, as a new part can open items; requirement 12 added `by` to entries.
  - `create`: writes nothing for the new item (also not for its `parent`); a done item that becomes open because of the new part gets an entry for `state`.
  - `show`, `list`, `search`, `journal`, `load`: change nothing, so write nothing.
  - `set_estimate`: one entry for `estimate`; none when the item already has that estimate or when refused.
  - `start`, `close`, `reopen`: one entry for `state`; none when refused. `reopen` also gives each other item it makes open an entry for `state`.
  - `set_parent`: one entry for `parent` of `item` (from or to `null` for none), none when it has that parent already or when refused; and one for `state` of each item that becomes open.
  - `set_priority`: one entry for `priority`; none when the item already has that priority (2.0 is the same value as 2) or when refused.
  - `edit`: one entry for `title`; none when the trimmed title is the one the item has, or when refused.
  - `add_label`, `remove_label`: one entry for `labels`, with the whole list before and after; none when the list stays the same or when refused.
  - `add_user`, `set_role`, `protect`, `set_limit`: change no item, so write nothing.
  - `archive`, `unarchive`: one entry for `archived`; none when refused.
  - `merge`: entries for `blocked_by` (if it was not empty) and `state` of `item`; one for `labels` of `into` if it gained any; one for `parent` of each part moved; one for `blocked_by` of each item that waited for `item`. None when refused.
  - `assign`: one entry for `assignee` (from or to `null` for nobody); none when the item has that assignee already or when refused.
  - `block`, `unblock`: one entry for `blocked_by` of `item` (none for `blocker`), with the whole list before and after; none when the list stays the same or when refused.

- **item-lists** (standing): Every list of items in any answer shows for each item exactly `item`, `title`, `state` and `priority`, and is sorted by `priority`, 1 first, and within the same priority by number (`item`), smallest first.
  - `list`: applies to `items`, with and without `state`.
  - `search`: applies to `items`, whatever the conditions.
  - `merge`: answers with no list of items.
  - `create`, `show`, `start`, `close`, `reopen`, `set_priority`: answer with no list of items (`show` answers with one item's fields).
  - `journal`: `entries` is a list of changes, not of items.
  - `set_estimate`, `load`: answer with no list of items (`load` answers with two numbers).
  - `edit`, `add_label`, `remove_label`, `add_user`, `assign`, `block`, `unblock`, `set_parent`, `archive`, `unarchive`, `set_role`, `protect`, `set_limit`: answer with no list of items (`blocked_by` is a list of numbers).
- **answer-form** (standing): An accepted command answers `{"ok": true}` plus exactly the fields named for it. A refused command answers `{"ok": false, "error": "<code>"}`.
  - `create`: adds `item`.
  - `show`: adds all fields of the item.
  - `start`, `close`, `reopen`, `set_priority`, `edit`, `add_label`, `remove_label`, `add_user`, `assign`, `block`, `unblock`, `set_parent`, `archive`, `unarchive`, `set_estimate`, `set_role`, `protect`, `set_limit`, `merge`: add nothing.
  - `list`, `search`: add `items`.
  - `journal`: adds `entries`.
  - `load`: adds `hours` and `count`.
  - any other `do`: refused (see unknown-command).
- **refusal-changes-nothing** (standing): A refused command changes nothing at all.
  - `create`: no item, no number used, no parent reopened.
  - `show`, `list`, `search`, `journal`, `load`: never change anything.
  - `set_estimate`: the estimate stays.
  - `start`, `close`, `reopen`: the state stays.
  - `set_priority`: the priority stays.
  - `edit`: the title stays.
  - `add_label`, `remove_label`: the labels stay.
  - `add_user`: no user is added, and the user who has the name stays.
  - `set_role`: the role stays.
  - `set_limit`: the limit stays.
  - `protect`: protection stays as it is.
  - `assign`: the assignee stays.
  - `block`, `unblock`: the blockers stay.
  - `set_parent`: the parent stays, and no state changes.
  - `archive`, `unarchive`: `archived` stays.
  - `merge`: the labels, parents, blockers and states all stay.
  - every refused command: writes no journal entry.
- **error-order** (standing): When several errors apply, the answer is the first of: `unknown_command`, `not_allowed`, `bad_value`, `unknown_item`, `unknown_user`, `exists`, `archived`, `wrong_state`, `cycle`, `blocked`, `open_parts`, `too_much_work`. Later requirements say where a new error stands. Changed: requirement 6 added `unknown_user` and `exists` directly after `unknown_item`; requirement 7 added `cycle` and `blocked` at the end; requirement 8 added `open_parts` directly after `blocked`; requirement 10 added `archived` directly before `wrong_state`; requirement 12 added `not_allowed` directly after `unknown_command`; requirement 13 added `too_much_work` directly after `open_parts`; requirement 14 added `merge`, without a new error. `not_allowed` (see protection) and the `unknown_user` for `by` (see unknown-user) stand in these places in every command below. `archived` stands in this place in every command below that names an item other than `show`, `journal` and `unarchive`.
  - `archive`: `unknown_item`, then `archived`, then `wrong_state`.
  - `merge`: `bad_value`, then `unknown_item` (`item` or `into`), then `archived` (also of a part of `item` or an item waiting for it), then `wrong_state` (`item` or `into` done, or a done item would get a new blocker), then `cycle`; `blocked`, `open_parts` and `too_much_work` cannot apply.
  - `unarchive`: `unknown_item`, then `wrong_state`.
  - `create`: `bad_value` before `unknown_item` (the `parent`). Changed: requirement 8 gave `create` a `parent`.
  - `show`, `journal`: only `unknown_item`.
  - `start`, `reopen`: `unknown_item` before `wrong_state` (and for `start` then `blocked`, then `too_much_work`).
  - `close`: `unknown_item`, then `wrong_state`, then `blocked`, then `open_parts`.
  - `set_parent`: `unknown_item` (`item` or `parent`), then `cycle`.
  - `list`: only `bad_value`. Changed: requirement 2 gave `list` a value that can be bad.
  - `set_priority`: `bad_value` before `unknown_item`; `wrong_state` cannot apply.
  - `edit`, `add_label`, `remove_label`: `bad_value` before `unknown_item`; `wrong_state` cannot apply.
  - `add_user`: only `exists`.
  - `set_role`: `bad_value` before `unknown_user`.
  - `set_limit`: `bad_value` before `unknown_user`.
  - `protect`: none of its own.
  - `set_estimate`: `bad_value`, then `unknown_item`, then `archived`; `wrong_state` cannot apply.
  - `load`: only `unknown_user`.
  - `search`: `bad_value` (`state` or `label`) before `unknown_user` (`assignee`).
  - `assign`: `unknown_item` before `unknown_user` (then `archived`, and last `too_much_work`).
  - `block`: `unknown_item` (`item` or `blocker`), then `wrong_state`, then `cycle`; `blocked` cannot apply, as it changes no state.
  - `unblock`: only `unknown_item` (`item` or `blocker`).
- **unknown-item** (standing): Naming an item that does not exist is refused with `unknown_item`.
  - `show`, `start`, `close`, `reopen`, `set_priority`, `journal`, `edit`, `add_label`, `remove_label`, `assign`, `archive`, `unarchive`, `set_estimate`: apply it to `item`.
  - `block`, `unblock`: apply it to `item` and to `blocker`, also for an `unblock` that would change nothing.
  - `set_parent`: applies it to `item` and to `parent` (not to `null`).
  - `merge`: applies it to `item` and to `into`.
  - `create`: applies it to `parent` when it carries a number; the number the new item would get is unknown too.
  - `list`, `search`, `add_user`, `load`, `set_role`, `protect`, `set_limit`: name no item.
- **unknown-command** (standing): Any other `do` is refused with `unknown_command`.
  - `create`, `show`, `start`, `close`, `reopen`, `set_priority`, `list`, `journal`, `edit`, `add_label`, `remove_label`, `add_user`, `assign`, `block`, `unblock`, `set_parent`, `search`, `archive`, `unarchive`, `set_estimate`, `load`, `set_role`, `protect`, `set_limit`, `merge`: are the known commands, so it does not concern them.
- **unknown-user** (standing): Naming a user that does not exist, where an existing user is meant, is refused with `unknown_user`. `null` names nobody and is not refused for this. The `by` of a command names the user who gives it, so this holds for `by` in every command, reading ones included, also while protection is off (where protection applies, `not_allowed` comes first); a refused `by` changes nothing. It is judged on the users there are before the command. Changed: requirement 12 added `by`.
  - `assign`: applies to `user`.
  - `search`: applies to `assignee`.
  - `load`: applies to `user`.
  - `set_role`: applies to `user`.
  - `set_limit`: applies to `user`.
  - `add_user`: `user` is the name of the user to be made, so it does not apply to it (a name in use is `exists`); it applies to `by`, which therefore cannot be the user being made.
  - `create`, `show`, `start`, `close`, `reopen`, `set_priority`, `edit`, `add_label`, `remove_label`, `list`, `journal`, `block`, `unblock`, `set_parent`, `archive`, `unarchive`, `set_estimate`, `protect`, `merge`: name no user besides `by`.
- **label-text** (standing): Wherever a command carries a label, white space around it is dropped and it is changed to lower case, before it is used in any way; a label that is then empty is refused with `bad_value`.
  - `add_label`, `remove_label`, `search`: apply it to `label`, so ` Outside ` and `outside` are the same label.
  - `create`, `show`, `start`, `close`, `reopen`, `set_priority`, `edit`, `list`, `journal`, `add_user`, `assign`, `block`, `unblock`, `set_parent`, `archive`, `unarchive`, `set_estimate`, `load`, `set_role`, `protect`, `set_limit`, `merge`: carry no label (`merge` moves labels as they are kept).

- **blocked** (standing): While an item waits for an item that is not done, no command may change its state to `doing` or `done`: refused with `blocked`. "Waits for" means the numbers in its own `blocked_by` (not the blockers of those). It is judged on how things stand after the whole command. A state the item already has is no change, so an item may be `doing` or `done` while it waits (blocked after it was started, or a blocker reopened later).
  - `start`, `close`: refused with `blocked` while a number in `blocked_by` names an item that is not done; `wrong_state` comes first.
  - `reopen`: changes only to `open`, so it is never refused for this.
  - `merge`: makes only `item` done, which waits for nothing after it, so it is never refused for this.
  - `set_parent`: changes states only to `open`, so it is never refused for this.
  - `create`: the new item is `open`, and other states change only to `open`, so it is never refused for this. Changed: requirement 8 let `create` open items.
  - `block`, `unblock`, `show`, `set_priority`, `edit`, `add_label`, `remove_label`, `list`, `search`, `journal`, `add_user`, `assign`, `archive`, `unarchive`, `set_estimate`, `load`, `set_role`, `protect`, `set_limit`: change no state.
- **no-cycle** (standing): No item may wait for itself, directly or over other items, whatever the states of the items. A command that would make this so is refused with `cycle`.
  - `set_parent`: gives no blocker (for loops of parts see no-part-cycle).
  - `block`: refused when `blocker` is `item`, or `blocker` waits for `item` directly or over other items.
  - `unblock`: only takes blockers away.
  - `merge`: gives `into` as blocker to the items that waited for `item`; refused when that closes a loop (see merge-cycle).
  - `create`: a new item waits for nothing.
  - `show`, `start`, `close`, `reopen`, `set_priority`, `edit`, `add_label`, `remove_label`, `list`, `search`, `journal`, `add_user`, `assign`, `archive`, `unarchive`, `set_estimate`, `load`, `set_role`, `protect`, `set_limit`: give no blocker.
- **no-new-blocker-when-done** (standing): An item that is done cannot be given a new blocker: refused with `wrong_state`.
  - `block`: refused when `item` is done and `blocker` is not in its `blocked_by` yet (also when `blocker` is `item`: `wrong_state` comes before `cycle`).
  - `merge`: refused when a done item waits for `item` and does not wait for `into` yet, as it would get a new blocker. Requirement 14 moves the waiting items but does not lift this rule. (`item` itself becomes done but only loses blockers.)
  - `unblock`, `create`, `show`, `start`, `close`, `reopen`, `set_priority`, `edit`, `add_label`, `remove_label`, `list`, `search`, `journal`, `add_user`, `assign`, `set_parent`, `archive`, `unarchive`, `set_estimate`, `load`, `set_role`, `protect`, `set_limit`: give an existing item no blocker.
- **no-part-cycle** (standing): No item may be a part of itself, directly or over other items, whatever the states. A command that would make this so is refused with `cycle`.
  - `set_parent`: refused when `parent` is `item`, or `parent` is a part of `item` directly or over other items.
  - `create`: a new item has no parts, so it cannot close a loop.
  - `merge`: gives the parts of `item` the parent `into`; refused when that closes a loop (see merge-cycle).
  - `show`, `start`, `close`, `reopen`, `set_priority`, `edit`, `add_label`, `remove_label`, `list`, `search`, `journal`, `add_user`, `assign`, `block`, `unblock`, `archive`, `unarchive`, `set_estimate`, `load`, `set_role`, `protect`, `set_limit`: set no parent.
- **open-parts** (standing): No command may change an item's state to `done` (closing it) while one of its parts is not done: refused with `open_parts`. It is judged on how things stand after the whole command, so only the direct parts need looking at.
  - `close`: refused with `open_parts` while a part is not done; `wrong_state` and `blocked` come first.
  - `merge`: makes `item` done after moving all its parts to `into`, so it is never refused for this.
  - `create`, `set_parent`: can give a done item a part that is not done, but that is not closing: it is accepted (see done-has-done-parts).
  - `start`, `reopen`, `show`, `set_priority`, `edit`, `add_label`, `remove_label`, `list`, `search`, `journal`, `add_user`, `assign`, `block`, `unblock`, `archive`, `unarchive`, `set_estimate`, `load`, `set_role`, `protect`, `set_limit`: close nothing.
- **done-has-done-parts** (standing): When a command leads to an item that was done before it, and still is, having a part that is not done, that item becomes `open` (never `doing`), and so does each done item above it (its parent, that one's parent, and so on). Only done items change: an item above that is `open` or `doing` keeps its state. This is part of the same command (but if it would open an archived item, the whole command is refused, see archived-unchangeable; added by requirement 10), happens whatever blockers the items have, and the other rules judge the states that result (a command that closes an item whose blocker becomes open this way is refused with `blocked`).
  - `reopen`: the done items above `item` become open.
  - `set_parent`: when `item` is not done and `parent` is done, `parent` and the done items above it become open. Taking a part away opens nothing and closes nothing.
  - `create`: with a done `parent`, it and the done items above it become open.
  - `start`: works only on an `open` item, whose parents are not done already, so nothing opens.
  - `close`: makes no part undone.
  - `merge`: moves parts only to `into`, which is not done (nor is any item above it), and makes `item` done, so nothing opens.
  - `show`, `set_priority`, `edit`, `add_label`, `remove_label`, `list`, `search`, `journal`, `add_user`, `assign`, `block`, `unblock`, `archive`, `unarchive`, `set_estimate`, `load`, `set_role`, `protect`, `set_limit`: change no state and no parent.

- **archived-hidden** (standing): An archived item appears in no list of items, search, count or sum; only `show` and `journal` still give it. Its number in the fields of other items (`blocked_by`, `parent`) is a field of those items and stays.
  - `list`, `search`: leave archived items out, also with `state` `done` or any other condition.
  - `load`: counts no archived item, neither in `count` nor in `hours` (they are all done anyway).
  - `show`: gives an archived item with all fields.
  - `merge`: gives no list, count or sum of items.
  - `journal`: gives the entries of an archived item.
  - `create`, `start`, `close`, `reopen`, `set_priority`, `edit`, `add_label`, `remove_label`, `add_user`, `assign`, `block`, `unblock`, `set_parent`, `archive`, `unarchive`, `set_estimate`, `set_role`, `protect`, `set_limit`: give no list, count or sum of items. (`create` still numbers on: archived items keep their numbers.)
- **archived-unchangeable** (standing): A command that names an archived item (in any field, also if it would change nothing), or would change a field of one in any way (also without naming it), is refused with `archived`. Excepted are `unarchive`, and `show` and `journal`, which only read (they still give the item, see archived-hidden). Changing another item that names the archived one in its `blocked_by` or `parent` is not a change of the archived item.
  - `create`: refused with an archived `parent`, or with a done `parent` below an archived item (which would become open).
  - `show`, `journal`: accepted.
  - `list`, `search`, `add_user`, `load`, `set_role`, `protect`, `set_limit`: name and change no item.
  - `start`, `close`, `set_priority`, `edit`, `add_label`, `remove_label`, `assign`, `archive`, `set_estimate`: refused when `item` is archived.
  - `reopen`: refused when `item` is archived, or is below an archived item (which would become open).
  - `block`, `unblock`: refused when `item` or `blocker` is archived. Items waiting for an archived item can be changed otherwise, including `unblock` of other blockers.
  - `set_parent`: refused when `item` or `parent` is archived, or when done items would become open and one of them is archived. A part of an archived item may be moved away from it or taken out (`parent` `null`).
  - `merge`: refused when `item` or `into` is archived, or a part of `item` or an item waiting for `item` is archived (it would be changed).
  - `unarchive`: the one command that changes an archived item.
- **protection** (standing): While protection is on, every command that is not only for reading must have a `by` that names a user with the role `member`; otherwise (no `by`, `null`, an unknown name, a guest) it is refused with `not_allowed`, before any other check of its values. Exception: `create` may also be given by a guest (it still needs a `by` naming a user, also with a `parent`, and even if it reopens items). What counts is protection and role as they are before the command. While protection is off, no `by` is needed and roles do not matter.
  - `show`, `list`, `search`, `journal`, `load`: only read, so need no `by`.
  - `create`: needs a member or a guest.
  - `start`, `close`, `reopen`, `set_priority`, `edit`, `add_label`, `remove_label`, `add_user`, `assign`, `block`, `unblock`, `set_parent`, `archive`, `unarchive`, `set_estimate`, `set_role`, `protect`, `set_limit`, `merge`: need a member.
- **given-by** (standing): Every command may carry `by`, the name of the user who gives it (see user-name); `null` is the same as leaving it out. It decides what protection allows, is checked as unknown-user says, and is written into the journal entries the command causes. It has no other effect.
  - `create`, `start`, `close`, `reopen`, `set_priority`, `edit`, `add_label`, `remove_label`, `assign`, `block`, `unblock`, `set_parent`, `archive`, `unarchive`, `set_estimate`, `merge`: can cause journal entries, which carry it.
  - `show`, `list`, `search`, `journal`, `load`, `add_user`, `set_role`, `protect`, `set_limit`: cause no entry; `by` is still checked.
- **too-much-work** (standing): No command may raise the number of a user's items that are `doing` when that number is then above the user's limit (see limit): refused with `too_much_work`. It is judged on how things stand after the whole command, by number and per user: a command that leaves the number as it is or lowers it is accepted, even above the limit.
  - `start`: refused when `item` is assigned to a user who already has as many doing items as the limit, or more.
  - `assign`: refused when `item` is `doing`, is not assigned to `user` yet, and `user` already has as many doing items as the limit, or more. Assigning an item that is not `doing`, the present assignee, or `null` is never refused for this.
  - `set_limit`: changes no item, so it is never refused for this.
  - `merge`: makes no item `doing` and changes no assignee, so it is never refused for this.
  - `close`, `reopen`, `set_parent`, `create`, `archive`, `unarchive`: make no item `doing` and give none a new assignee (states change only to `open` or `done`, a new item is `open`, an archived item is `done`), so they never raise the number.
  - `show`, `set_priority`, `edit`, `add_label`, `remove_label`, `list`, `search`, `journal`, `add_user`, `block`, `unblock`, `set_estimate`, `load`, `set_role`, `protect`: change no state and no assignee.

## Design

- **layout**: `main.py` reads, dispatches and writes; `commands.py` has one function per command and the table `COMMANDS`; `protection.py` has what concerns the giver of a command; `items.py` has the item and the `Store`, which keeps the items, their journals, the users with their roles and limits, and whether protection is on; `refusal.py` has the refusal.
- **refusing**: A command refuses by raising `Refusal(code)` before it changes anything, and makes its checks in the order of error-order. The exception is what blocked, no-cycle, no-new-blocker-when-done, no-part-cycle, open-parts and too-much-work forbid, and changes to archived items a command does not name (see rules-after-command).
- **merge-checks**: `merge` checks `archived` itself also for the parts and waiting items it does not name (`Store.parts_of`, `Store.waiting_for`), because this must come before its own `wrong_state`. `cycle` and the done item given a new blocker are left to `apply_rules`.
- **rules-after-command**: `Store.transaction` runs every command, then `apply_rules` in `items.py` compares the items before and after: it reopens done items as done-has-done-parts says, then refuses changes to archived items, forbidden links, forbidden states and too much work, in that order. Changed: requirement 10 added the archive check, which needs the reopening done and comes before `wrong_state` and `cycle`. A refusal, from these rules or from within the command, undoes the whole command. So no command applies these rules itself, and they hold for later commands unasked. Its errors come after everything a command checks itself.
- **journal-by-comparison**: `execute` in `main.py` runs every command inside `Store.transaction`, which compares `Item.shown()` of every item before and after, and writes `by` into each entry. So no command writes entries itself, and commands and fields added later are journaled unasked. The journal is not a field of `Item`. A field that `show` gives must come from `Item.shown()`.
- **giver-checks**: No command checks `by` itself. `execute` calls `require_allowed` before the command (`not_allowed`) and runs it through `run_given`, which puts the `unknown_user` for `by` in its place in the error order. `protection.py` names the reading commands and those open to guests; every other command, also a later one, needs a member. A later command that only reads must be added to `READING_COMMANDS`.
- **show-from-fields**: `show` is built (by `Item.shown`) from all fields of the `Item` dataclass, so a new field appears by itself. Every list of items is built by `item_list` in `commands.py`, which names the fields explicitly (a new field does not appear there unasked) and sorts; commands added later that list items use it.
- **label-reading**: Every command reads a label it carries through `label_text` in `commands.py`, also commands added later.
- **archived-checks**: A command that names items refuses archived ones itself, through `refuse_archived` (or `named_item`) in `commands.py`, also commands added later; changes to archived items it does not name are refused by `apply_rules`. Lists, searches, counts and sums are made of `Store.unarchived()`.
