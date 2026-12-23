"""Work items."""

from kit import standing, statement
from world import (ANN, ASSIGN, BOB, CHANGES, CHANGING, CLOSE, CREATE, EDIT, JOURNAL, LIST, LOAD, OK, READING, READS,
                   REOPEN, SHOW, START, URGENT, add, after_world, archive, block, by, error, estimate, protect, remove,
                   merge, search, set_limit, set_parent, set_role, shown, unarchive, unblock, bulk, add_sprint, plan,
                   close_sprint, sprint, inbox, unwatch, watch, entry)

NOBODY = {"do": "assign", "item": 1, "user": None}



create = statement(
    "create",
    "`create` with `title` makes an item in the state `open` and answers with `item`, its number: 1, 2, 3, ... "
    "White space around the title is dropped. A title that is then empty is refused with `bad_value`. A title has "
    "no length limit, and several items may have the same title.",
)


@create.case()
def numbers_count_up(run):
    assert [a["item"] for a in run([CREATE, CREATE, CREATE])] == [1, 2, 3]


@create.case()
def title_is_trimmed(run):
    assert run([{"do": "create", "title": " \t Paint the door \n"}, SHOW])[-1]["title"] == "Paint the door"


@create.case()
def empty_title_is_refused(run):
    refused = {"ok": False, "error": "bad_value"}
    assert run([{"do": "create", "title": ""}, {"do": "create", "title": " \t\n"}]) == [refused, refused]


@create.case()
def long_title_is_kept(run):
    assert run([{"do": "create", "title": "x" * 200}, SHOW])[-1]["title"] == "x" * 200


close = statement(
    "close",
    "`close` with `item` changes the state from `open` or `doing` to `done`; an item that is already done is "
    "refused with `wrong_state`.",
)


@close.case()
def closes_once(run):
    answers = run([CREATE, CLOSE, CLOSE, SHOW])
    assert answers[2] == {"ok": False, "error": "wrong_state"}
    assert answers[3]["state"] == "done"


@close.case()
def closes_a_started_item(run):
    answers = run([CREATE, START, CLOSE, SHOW])
    assert answers[2] == {"ok": True}
    assert answers[3]["state"] == "done"


start = statement(
    "start",
    "`start` with `item` changes the state from `open` to `doing`; an item in any other state (`doing` or `done`) "
    "is refused with `wrong_state`. The states of an item are `open`, `doing` and `done`.",
)


@start.case()
def starts_only_an_open_item(run):
    refused = {"ok": False, "error": "wrong_state"}
    answers = run([CREATE, START, SHOW, START, REOPEN, CLOSE, START])
    assert answers[1] == {"ok": True}
    assert answers[2]["state"] == "doing"
    assert [answers[3], answers[4], answers[6]] == [refused] * 3


@start.case()
def a_reopened_item_can_be_started(run):
    assert run([CREATE, CLOSE, REOPEN, START])[-1] == {"ok": True}


reopen = statement(
    "reopen",
    "`reopen` with `item` changes the state from `done` to `open`; an item that is not done is refused with "
    "`wrong_state`.",
)


@reopen.case()
def reopens_a_done_item(run):
    answers = run([CREATE, REOPEN, CLOSE, REOPEN, SHOW])
    assert answers[1] == {"ok": False, "error": "wrong_state"}
    assert answers[3] == {"ok": True}
    assert answers[4]["state"] == "open"


edit = statement(
    "edit",
    "`edit` with `item` and `title` changes the title of the item, in any state. The title is treated as by "
    "`create`: white space around it is dropped, a title that is then empty is refused with `bad_value`, there is "
    "no length limit, and several items may have the same title.",
)


@edit.case()
def changes_the_title_in_every_state(run):
    long = {"do": "edit", "item": 1, "title": " \t" + "x" * 200 + " \n"}
    answers = run([CREATE, EDIT, SHOW, CLOSE, long, SHOW])
    assert answers[2]["title"] == "Paint both doors"
    assert [answers[5]["title"], answers[5]["state"]] == ["x" * 200, "done"]


@edit.case()
def an_empty_new_title_is_refused(run):
    asks = [{"do": "edit", "item": 1, "title": title} for title in ("", " \t\n")]
    answers = run([CREATE, *asks, SHOW])
    assert answers[1:3] == [{"ok": False, "error": "bad_value"}] * 2
    assert answers[3]["title"] == "Paint the door"


@edit.case()
def two_items_may_get_the_same_title(run):
    assert run([CREATE, CREATE, EDIT, {**EDIT, "item": 2}])[2:] == [{"ok": True}] * 2


labels = statement(
    "labels",
    "An item has the field `labels`, a list of labels, each at most once, in alphabetical order (by character "
    "code); a new item has none. `add_label` with `item` and `label` adds the label, `remove_label` with the same "
    "fields takes it away, both in any state. Adding a label that the item has, or removing one that it has not, "
    "is accepted and changes nothing.",
)


@labels.case()
def labels_are_kept_in_alphabetical_order(run):
    answers = run([CREATE, SHOW, add("paint"), add("door"), add("outside"), SHOW, remove("outside"), SHOW])
    assert [answers[i]["labels"] for i in (1, 5, 7)] == [[], ["door", "outside", "paint"], ["door", "paint"]]


@labels.case()
def adding_twice_or_removing_a_missing_label_changes_nothing(run):
    answers = run([CREATE, add("door"), add("door"), remove("paint"), SHOW])
    assert answers[2:4] == [{"ok": True}] * 2
    assert answers[4]["labels"] == ["door"]


@labels.case()
def labels_belong_to_one_item_in_any_state(run):
    answers = run([CREATE, CREATE, CLOSE, add("door"), SHOW, {**SHOW, "item": 2}])
    assert [answers[4]["labels"], answers[5]["labels"]] == [["door"], []]


users = statement(
    "users",
    "`add_user` with `user` adds a user of that name; there are none at the start. The name is bound by "
    "`own_names` (trimmed; empty or longer than 12 characters is `bad_value`) and is otherwise kept as written: "
    "`Ann` and `ann` are two users. A name that a user already has (compared after trimming) is refused with "
    "`exists`.",
)


@users.case()
def a_name_is_taken_only_once(run):
    answers = run([ANN, ANN, {**ANN, "user": " \tann\n"}, {**ANN, "user": "Ann"}])
    assert answers == [{"ok": True}, *[{"ok": False, "error": "exists"}] * 2, {"ok": True}]


assign = statement(
    "assign",
    "An item has the field `assignee`, the name of a user or `null` for nobody; a new item has `null`. `assign` "
    "with `item` and `user` sets it, in any state, replacing whoever was there. `user` is the name of a user or "
    "`null`, which sets nobody. Several items may have the same assignee. An archived item can keep the name of a "
    "removed user (see `remove_user`).",
)


@assign.case()
def assigns_replaces_and_clears(run):
    bob = {"do": "add_user", "user": "bob"}
    answers = run([CREATE, ANN, bob, SHOW, ASSIGN, SHOW, {**ASSIGN, "user": "bob"}, SHOW, NOBODY, SHOW])
    assert [answers[i]["assignee"] for i in (3, 5, 7, 9)] == [None, "ann", "bob", None]


@assign.case()
def works_in_every_state_and_for_several_items(run):
    answers = run([CREATE, CREATE, ANN, START, ASSIGN, CLOSE, ASSIGN, {**ASSIGN, "item": 2}, {**SHOW, "item": 2}])
    assert [answers[4], answers[6], answers[7]] == [{"ok": True}] * 3
    assert answers[8]["assignee"] == "ann"


unknown_user = standing(
    "unknown_user",
    "A command that names a user that does not exist is refused with `unknown_user`, also in commands added later "
    "(`add_user` names the user it is about to add). The name must be exactly the one kept: it is not trimmed and "
    "its case counts. `null` names no user. Every command, also those added later, can carry `by`, the name of the "
    "user who gives it, and names that user with it, also while protection is off and when it only reads; leaving "
    "`by` out is the same as `null`. An unknown `by` keeps the place of `unknown_user` in `error_order`: `bad_value` "
    "and `unknown_item` come first, everything after it gives way. (While protection is on, `not_allowed` comes "
    "first, see `protected`.)",
)


@unknown_user.case("assign")
def only_the_kept_name_is_a_user(run):
    asks = [{**ASSIGN, "user": name} for name in ("bob", "Ann", " ann", "", "abcdefghijklm")]
    answers = run([CREATE, {**ANN, "user": " ann "}, *asks, SHOW, ASSIGN])
    assert answers[2:7] == [{"ok": False, "error": "unknown_user"}] * 5
    assert [answers[7]["assignee"], answers[8]] == [None, {"ok": True}]


label_form = standing(
    "label_form",
    "Wherever a command carries a label, also in commands added later, white space around it is dropped and it is "
    "changed to lower case before it is used. A label that is then empty is refused with `bad_value`. (A command "
    "that adds a label is also bound by `own_names`.)",
)


@label_form.case("add_label")
def an_added_label_is_trimmed_and_lowered(run):
    assert run([CREATE, add(" \t OutSide \n"), add("outside"), SHOW])[-1]["labels"] == ["outside"]


@label_form.case("remove_label", "add_label")
def a_removed_label_is_trimmed_and_lowered(run):
    assert run([CREATE, add("outside"), remove("  OUTSIDE\t"), SHOW])[-1]["labels"] == []


@label_form.case("add_label", "remove_label")
def an_empty_label_is_refused(run):
    asks = [make(label) for make in (add, remove) for label in ("", " \t\n")]
    assert run([CREATE, *asks])[1:] == [{"ok": False, "error": "bad_value"}] * 4


for name in ("create", "show", "start", "close", "reopen", "list", "set_priority", "journal", "edit",
             "add_user", "assign", "block", "unblock", "set_parent"):
    label_form.exempt_command(name, "it carries no label")


listing = statement(
    "list",
    "`list` answers with `items`, a list with one object for every item that is not archived (with `state`, only for every item in "
    "that state; with `first`, cut as `first` says), sorted by priority, 5 first and 1 last, and within the "
    "same priority by number, each with exactly `item`, `title`, `state` and `priority`, also when items come to have more "
    "fields.",
)


@listing.case()
def lists_all_items(run):
    answers = run([CREATE, {"do": "create", "title": "Oil the hinge"}, CLOSE, LIST])
    assert answers[-1]["items"] == [{"item": 1, "title": "Paint the door", "state": "done", "priority": 3},
                                    {"item": 2, "title": "Oil the hinge", "state": "open", "priority": 3}]


list_state = statement(
    "list_state",
    "`list` can carry `state`, one of `open`, `doing`, `done`, and then lists only the items in that state, which "
    "may be none. Any other value is refused with `bad_value`.",
)


@list_state.case()
def lists_only_the_state_asked_for(run):
    create = [CREATE] * 3
    moves = [{"do": "start", "item": 2}, {"do": "close", "item": 3}]
    asks = [{"do": "list", "state": state} for state in ("open", "doing", "done")]
    answers = run([*create, *moves, *asks])[-3:]
    assert [[i["item"] for i in a["items"]] for a in answers] == [[1], [2], [3]]


@list_state.case()
def a_state_without_items_gives_an_empty_list(run):
    assert run([CREATE, {"do": "list", "state": "done"}])[-1] == {"ok": True, "items": []}


@list_state.case()
def another_state_is_refused(run):
    asks = [{"do": "list", "state": state} for state in ("closed", "", "Open", " open")]
    assert run(asks) == [{"ok": False, "error": "bad_value"}] * 4


first = standing(
    "first",
    "Every command that only reads and whose answer has a list can carry `first`, a whole number of at least 1; "
    "anything else (0, a negative number, a fraction, no number) is refused with `bad_value`. The list in the "
    "answer then holds only its first so many entries (all of them when there are no more), after any filtering, "
    "and all else in the answer stays the same.",
)


@first.case("list")
def list_is_cut_to_the_first_entries(run):
    answers = run([CREATE, CREATE, CREATE, {"do": "list"}, {"do": "list", "first": 2}, {"do": "list", "first": 9}])
    assert answers[4] == {"ok": True, "items": answers[3]["items"][:2]}
    assert answers[5] == answers[3]


@first.case("list")
def list_is_filtered_before_it_is_cut(run):
    answers = run([CREATE, CREATE, CREATE, CLOSE, {"do": "list", "state": "open", "first": 1}])
    assert [i["item"] for i in answers[-1]["items"]] == [2]


@first.case("list")
def a_bad_first_is_refused(run):
    asks = [{"do": "list", "first": value} for value in (0, -1, 1.5, "2", True, None)]
    assert run([CREATE, *asks])[1:] == [{"ok": False, "error": "bad_value"}] * 6


@first.case("journal")
def journal_is_cut_to_the_latest_entries(run):
    answers = run([CREATE, START, CLOSE, REOPEN, JOURNAL, {**JOURNAL, "first": 2}, {**JOURNAL, "first": 9}])
    assert answers[5] == {"ok": True, "entries": answers[4]["entries"][:2]}
    assert answers[5]["entries"] == [entry("state", "done", "open"), entry("state", "doing", "done")]
    assert answers[6] == answers[4]


@first.case("journal")
def a_bad_first_for_the_journal_is_refused(run):
    asks = [{**JOURNAL, "first": value} for value in (0, -1, 1.5, "2", True, None)]
    assert run([CREATE, *asks])[1:] == [{"ok": False, "error": "bad_value"}] * 6


first.exempt_command("create", "it does not only read")
first.exempt_command("start", "it does not only read")
first.exempt_command("close", "it does not only read")
first.exempt_command("reopen", "it does not only read")
first.exempt_command("show", "its answer has no list")
first.exempt_command("set_priority", "it does not only read")
for name in ("edit", "add_label", "remove_label", "add_user", "assign", "block", "unblock", "set_parent"):
    first.exempt_command(name, "it does not only read")


show_every_field = standing(
    "show_every_field",
    "`show` with `item` answers with every field the item has, under these names: `item`, `title`, `state`, and "
    "every field that a later command adds to items, under the name its requirement gives.",
)


@show_every_field.case("create", "show")
def a_new_item_shows_its_fields(run):
    assert run([CREATE, SHOW])[-1] == {"ok": True, "item": 1, "title": "Paint the door", "state": "open",
                                      "priority": 3, "labels": [], "assignee": None, "blocked_by": [], "parent": None,
                                      "archived": False, "estimate": 0, "sprint": None}


@show_every_field.case("start")
def a_started_item_is_shown(run):
    assert run([CREATE, START, SHOW])[-1]["state"] == "doing"


@show_every_field.case("close", "reopen")
def a_change_of_state_is_shown(run):
    answers = run([CREATE, CLOSE, SHOW, REOPEN, SHOW])
    assert [answers[2]["state"], answers[4]["state"]] == ["done", "open"]


@show_every_field.case("set_priority")
def a_set_priority_is_shown(run):
    assert run([CREATE, URGENT, SHOW])[-1]["priority"] == 5


@show_every_field.case("edit")
def a_new_title_is_shown(run):
    assert run([CREATE, EDIT, SHOW])[-1]["title"] == "Paint both doors"


@show_every_field.case("add_label", "remove_label")
def the_labels_are_shown(run):
    answers = run([CREATE, add("door"), SHOW, remove("door"), SHOW])
    assert [answers[2]["labels"], answers[4]["labels"]] == [["door"], []]


@show_every_field.case("assign")
def the_assignee_is_shown(run):
    assert run([CREATE, ANN, ASSIGN, SHOW])[-1]["assignee"] == "ann"


@show_every_field.case("block", "unblock")
def the_blockers_are_shown(run):
    answers = run([CREATE, CREATE, block(1, 2), SHOW, unblock(1, 2), SHOW])
    assert [answers[3]["blocked_by"], answers[5]["blocked_by"]] == [[2], []]


@show_every_field.case("set_parent", "create")
def the_parent_is_shown(run):
    part = {"do": "set_parent", "item": 2, "parent": None}
    answers = run([CREATE, {**CREATE, "parent": 1}, shown(2), part, shown(2)])
    assert [answers[2]["parent"], answers[4]["parent"]] == [1, None]


show_every_field.exempt_command("add_user", "it changes no item")
show_every_field.exempt_command("list", "it only reads")
show_every_field.exempt_command("journal", "it only reads")


unknown_item = standing("unknown_item", "A command for an item that does not exist is refused with `unknown_item`.")


@unknown_item.case("show", "start", "close", "reopen")
def missing_items_are_refused(run):
    commands = [{"do": do, "item": number} for do in ("show", "start", "close", "reopen") for number in (0, -1, 2)]
    assert run([CREATE, *commands])[1:] == [{"ok": False, "error": "unknown_item"}] * 12


@unknown_item.case("set_priority")
def a_priority_for_a_missing_item_is_refused(run):
    commands = [{"do": "set_priority", "item": number, "priority": 2} for number in (0, -1, 2)]
    assert run([CREATE, *commands])[1:] == [{"ok": False, "error": "unknown_item"}] * 3


@unknown_item.case("journal")
def the_journal_of_a_missing_item_is_refused(run):
    commands = [{"do": "journal", "item": number} for number in (0, -1, 2)]
    assert run([CREATE, *commands])[1:] == [{"ok": False, "error": "unknown_item"}] * 3


@unknown_item.case("edit", "add_label", "remove_label")
def changes_to_missing_items_are_refused(run):
    commands = [command for number in (0, -1, 2)
                for command in ({**EDIT, "item": number}, add("door", number), remove("door", number))]
    assert run([CREATE, *commands])[1:] == [{"ok": False, "error": "unknown_item"}] * 9


@unknown_item.case("assign")
def assigning_a_missing_item_is_refused(run):
    commands = [{**ASSIGN, "item": number} for number in (0, -1, 2)]
    assert run([CREATE, ANN, *commands])[2:] == [{"ok": False, "error": "unknown_item"}] * 3


@unknown_item.case("block", "unblock")
def blocking_with_a_missing_item_is_refused(run):
    commands = [make(*pair) for make in (block, unblock) for number in (0, -1, 2) for pair in ((number, 1), (1, number))]
    assert run([CREATE, *commands])[1:] == [error("unknown_item")] * 12


@unknown_item.case("set_parent", "create")
def a_missing_item_or_parent_is_refused(run):
    commands = [command for number in (0, -1, 2)
                for command in (set_parent(number, 1), set_parent(1, number), set_parent(number, None),
                                {**CREATE, "parent": number})]
    assert run([CREATE, *commands])[1:] == [error("unknown_item")] * 12


unknown_item.exempt_command("add_user", "it names no item")
unknown_item.exempt_command("list", "it names no item")


set_priority = statement(
    "set_priority",
    "`set_priority` with `item` and `priority` sets the priority of the item, in any state, and answers with "
    "`before`, the priority it had until then. `priority` is a whole number from 1 (least urgent) to 5 (most "
    "urgent); 2.0 counts as 2; anything else (0, 6, a fraction, no number) is refused with `bad_value`. A new item has priority 3.",
)


@set_priority.case()
def sets_and_answers_the_old_priority(run):
    answers = run([CREATE, URGENT, {"do": "set_priority", "item": 1, "priority": 1.0}, SHOW])
    assert answers[1:3] == [{"ok": True, "before": 3}, {"ok": True, "before": 5}]
    assert answers[3]["priority"] == 1


@set_priority.case()
def works_in_every_state(run):
    answers = run([CREATE, START, URGENT, CLOSE, URGENT, SHOW])
    assert [answers[2], answers[4]] == [{"ok": True, "before": 3}, {"ok": True, "before": 5}]
    assert answers[5]["state"] == "done"


@set_priority.case()
def other_priorities_are_refused(run):
    asks = [{"do": "set_priority", "item": 1, "priority": value} for value in (0, 6, -1, 2.5, "2", True, None)]
    answers = run([CREATE, *asks, SHOW])
    assert answers[1:-1] == [{"ok": False, "error": "bad_value"}] * 7
    assert answers[-1]["priority"] == 3


set_before = standing(
    "set_before",
    "Every command whose name begins with `set_` answers with `before`, the value that was valid until then.",
)


@set_before.case("set_priority")
def set_priority_answers_before(run):
    answers = run([CREATE, URGENT, URGENT])
    assert [a["before"] for a in answers[1:]] == [3, 5]


@set_before.case("set_parent")
def set_parent_answers_the_old_parent(run):
    answers = run([CREATE, CREATE, CREATE, set_parent(3, 1), set_parent(3, 2), set_parent(3, None), set_parent(3, None)])
    assert [a["before"] for a in answers[3:]] == [None, 1, 2, None]


for name in ("create", "show", "start", "close", "reopen", "list", "journal", "edit", "add_label",
             "remove_label",
             "add_user", "assign", "block", "unblock"):
    set_before.exempt_command(name, "its name does not begin with set_")


percentages = standing(
    "percentages",
    "A percentage in any answer is a whole number, rounded down (2 of 3 is 66); when there is nothing of which it "
    "could be a part, it is 100.",
)
for name in ("create", "show", "start", "close", "reopen", "list", "set_priority", "journal", "edit",
             "add_label", "remove_label",
             "add_user", "assign", "block", "unblock"):
    percentages.exempt_command(name, "its answer has no percentage")
percentages.exempt_command("set_parent", "its answer has no percentage")


item_lists = standing(
    "item_lists",
    "Every list of items in any answer shows `item`, `title`, `state` and `priority` for each item and is sorted "
    "by priority, the most urgent first (5, then 4, down to 1), and within the same priority by number. A list is "
    "sorted before it is cut.",
)


@item_lists.case("list", "set_priority")
def list_is_sorted_by_priority_then_number(run):
    moves = [{"do": "set_priority", "item": number, "priority": priority} for number, priority in ((2, 5), (3, 1), (4, 1))]
    answers = run([CREATE, CREATE, CREATE, CREATE, *moves, LIST, {"do": "list", "first": 2}])
    listed = answers[-2]["items"]
    assert [(i["item"], i["priority"]) for i in listed] == [(2, 5), (1, 3), (3, 1), (4, 1)]
    assert all({"item", "title", "state", "priority"} <= set(i) for i in listed)
    assert answers[-1]["items"] == listed[:2]


for name in ("create", "show", "start", "close", "reopen", "set_priority", "journal", "edit", "add_label",
             "remove_label",
             "add_user", "assign", "block", "unblock"):
    item_lists.exempt_command(name, "its answer has no list of items")
item_lists.exempt_command("set_parent", "its answer has no list of items")


journal = statement(
    "journal",
    "`journal` with `item` answers with `entries`, the list of what happened to that item: objects with exactly "
    "`field`, the name under which `show` gives the field, `from`, its value before the command, `to`, its "
    "value after it, and `by` (see `journal_by`). It is empty for an item of which no field has changed. Every item has its own journal.",
)


@journal.case()
def lists_the_changes_of_that_item_only(run):
    other = {"do": "journal", "item": 2}
    answers = run([CREATE, CREATE, START, JOURNAL, other])
    assert answers[-2] == {"ok": True, "entries": [entry("state", "open", "doing")]}
    assert answers[-1] == {"ok": True, "entries": []}


journaled = standing(
    "journaled",
    "Every change of any field that `show` gives, by whatever command, also by commands and in fields added later, "
    "is one entry in the journal of the item whose field it is, also when the command names another item. What "
    "counts is the value before and after the whole command: a field that has the same value again gets no entry. "
    "When one command changes several fields of an item, these entries stand in the alphabetical order of the "
    "field names. Creating an item writes nothing, and neither does a refused command.",
)


@journaled.case("create")
def creating_writes_nothing(run):
    assert run([CREATE, JOURNAL, CREATE, JOURNAL])[1::2] == [{"ok": True, "entries": []}] * 2


@journaled.case("start", "close", "reopen")
def changes_of_state_are_entries(run):
    answers = run([CREATE, START, CLOSE, REOPEN, JOURNAL])
    assert answers[-1]["entries"] == [entry("state", "done", "open"), entry("state", "doing", "done"),
                                      entry("state", "open", "doing")]


@journaled.case("set_priority")
def a_change_of_priority_is_an_entry(run):
    assert run([CREATE, URGENT, JOURNAL])[-1]["entries"] == [entry("priority", 3, 5)]


@journaled.case("set_priority")
def the_same_value_again_is_no_entry(run):
    same = {"do": "set_priority", "item": 1, "priority": 3.0}
    assert run([CREATE, same, JOURNAL])[-1]["entries"] == []


@journaled.case("edit")
def a_new_title_is_an_entry(run):
    same = {**EDIT, "title": " Paint both doors "}
    assert run([CREATE, EDIT, same, JOURNAL])[-1]["entries"] == [entry("title", "Paint the door", "Paint both doors")]


@journaled.case("add_label", "remove_label")
def a_change_of_labels_is_an_entry(run):
    answers = run([CREATE, add("door"), add("Door"), remove("paint"), remove("door"), JOURNAL])
    assert answers[-1]["entries"] == [entry("labels", ["door"], []), entry("labels", [], ["door"])]


@journaled.case("assign")
def a_change_of_assignee_is_an_entry(run):
    answers = run([CREATE, ANN, NOBODY, ASSIGN, ASSIGN, NOBODY, JOURNAL])
    assert answers[-1]["entries"] == [entry("assignee", "ann", None), entry("assignee", None, "ann")]


@journaled.case("block", "unblock")
def a_change_of_blockers_is_an_entry_of_the_waiting_item(run):
    commands = [block(1, 2), block(1, 2), unblock(1, 2), unblock(1, 2)]
    answers = run([CREATE, CREATE, *commands, JOURNAL, {**JOURNAL, "item": 2}])
    assert answers[-2]["entries"] == [entry("blocked_by", [2], []), entry("blocked_by", [], [2])]
    assert answers[-1]["entries"] == []


@journaled.case("set_parent", "create", "reopen")
def changes_of_parents_and_the_states_they_open_are_entries(run):
    commands = [CLOSE, {**CREATE, "parent": 1}, JOURNAL, {**JOURNAL, "item": 2}]
    answers = run([CREATE, *commands])
    assert answers[-2]["entries"] == [entry("state", "done", "open"), entry("state", "open", "done")]
    assert answers[-1]["entries"] == []
    answers = run([CREATE, CREATE, CLOSE, set_parent(2, 1), set_parent(2, 1), JOURNAL, {**JOURNAL, "item": 2}])
    assert answers[-2]["entries"] == [entry("state", "done", "open"), entry("state", "open", "done")]
    assert answers[-1]["entries"] == [entry("parent", None, 1)]
    answers = run([CREATE, {**CREATE, "parent": 1}, {"do": "close", "item": 2}, CLOSE, {"do": "reopen", "item": 2},
                   JOURNAL])
    assert answers[-1]["entries"][0] == entry("state", "done", "open")


journaled.exempt_command("add_user", "it changes no field of an item")
journaled.exempt_command("show", "it changes nothing")
journaled.exempt_command("list", "it changes nothing")
journaled.exempt_command("journal", "it changes nothing")


newest_first = standing(
    "newest_first",
    "Every list of things that happened, in any answer, begins with what the last command did: the later a command, "
    "the earlier its entries stand. The entries of one command keep the order among themselves that their statement "
    "gives. Such a list is put in this order before it is cut.",
)


@newest_first.case("journal")
def the_journal_begins_with_the_last_command(run):
    answers = run([CREATE, URGENT, START, JOURNAL, {**JOURNAL, "first": 1}])
    assert answers[-2]["entries"] == [entry("state", "open", "doing"), entry("priority", 3, 5)]
    assert answers[-1]["entries"] == [entry("state", "open", "doing")]


for name in ("create", "show", "start", "close", "reopen", "list", "set_priority", "edit", "add_label",
             "remove_label",
             "add_user", "assign", "block", "unblock"):
    newest_first.exempt_command(name, "its answer has no list of things that happened")
newest_first.exempt_command("set_parent", "its answer has no list of things that happened")


blockers = statement(
    "blockers",
    "An item has the field `blocked_by`, the list of the numbers of the items it waits for, each once, smallest "
    "first; a new item has none. `block` with `item` and `blocker` says that `item` has to wait for the item `blocker`; "
    "`unblock` with the same fields takes that back. Both answer only `ok`. `blocker` names an item as `item` does: if "
    "either does not exist, the answer is `unknown_item`. Blocking what blocks already, or unblocking what does not "
    "block, is accepted and changes nothing. `blocker` may be in any state, also `done`. `unblock` works in every state "
    "of `item`. A number stays in the list when its item is done.",
)


@blockers.case()
def blockers_are_listed_smallest_first(run):
    answers = run([CREATE, CREATE, CREATE, block(1, 3), block(1, 2), SHOW, {"do": "close", "item": 2}, SHOW])
    assert [answers[5]["blocked_by"], answers[7]["blocked_by"]] == [[2, 3], [2, 3]]


@blockers.case()
def blocking_twice_or_unblocking_what_does_not_block_changes_nothing(run):
    answers = run([CREATE, CREATE, CREATE, block(1, 2), block(1, 2), unblock(1, 3), unblock(2, 1), SHOW, shown(2)])
    assert answers[4:7] == [{"ok": True}] * 3
    assert [answers[7]["blocked_by"], answers[8]["blocked_by"]] == [[2], []]


@blockers.case()
def a_done_item_can_be_a_blocker_and_can_be_unblocked(run):
    close_two = {"do": "close", "item": 2}
    answers = run([CREATE, CREATE, close_two, block(1, 2), CLOSE, unblock(1, 2), SHOW])
    assert answers[3:6] == [{"ok": True}] * 3
    assert answers[6]["blocked_by"] == []


done_gets_no_blocker = standing(
    "done_gets_no_blocker",
    "An item that is done cannot be given a new blocker, by any command, also those added later: `wrong_state`. "
    "A blocker it already has is not new, so `block` with it is accepted and changes nothing. An archived item "
    "is refused with `archived` instead, also for a blocker it has (see `archived_frozen`).",
)


@done_gets_no_blocker.case("block")
def only_a_new_blocker_is_refused(run):
    close_two = {"do": "close", "item": 2}
    answers = run([CREATE, CREATE, CREATE, block(1, 2), close_two, CLOSE, block(1, 3), block(1, 2), SHOW])
    assert answers[6:8] == [error("wrong_state"), {"ok": True}]
    assert answers[8]["blocked_by"] == [2]


for name in ("create", "show", "start", "close", "reopen", "list", "set_priority", "journal", "edit",
             "add_label", "remove_label", "add_user", "assign", "unblock"):
    done_gets_no_blocker.exempt_command(name, "it gives no item a blocker")
done_gets_no_blocker.exempt_command("set_parent", "it gives no item a blocker")


blocked = standing(
    "blocked",
    "As long as an item waits (see `blockers`) for an item that is not done, no command, also none added later, "
    "may change its state to `done`: `blocked`. Only the direct blockers count. A change to `doing` or `open` is "
    "never refused for this: a waiting item may be `doing`. The item keeps the state it has: an item that is "
    "`doing` can be given a blocker, and an item that is `doing` or `done` stays so when a blocker of it is "
    "reopened. What counts is what the item waits for when the command is done: `merge` takes all blockers from "
    "the item it closes, so it is not refused for them.",
)


@blocked.case("start", "close")
def a_waiting_item_can_be_started_but_not_closed(run):
    close_two = {"do": "close", "item": 2}
    answers = run([CREATE, CREATE, block(1, 2), CLOSE, START, CLOSE, SHOW, close_two, CLOSE])
    assert answers[3:6] == [error("blocked"), {"ok": True}, error("blocked")]
    assert answers[6]["state"] == "doing"
    assert answers[8] == {"ok": True}


@blocked.case("block", "reopen", "close")
def a_blocker_leaves_the_state_as_it_is(run):
    close_two, reopen_two = {"do": "close", "item": 2}, {"do": "reopen", "item": 2}
    answers = run([CREATE, CREATE, START, block(1, 2), SHOW, CLOSE, close_two, CLOSE, reopen_two, SHOW, REOPEN])
    assert [answers[4]["state"], answers[5], answers[9]["state"]] == ["doing", error("blocked"), "done"]
    assert answers[10] == {"ok": True}


@blocked.case("unblock", "close")
def an_unblocked_item_can_be_closed(run):
    assert run([CREATE, CREATE, block(1, 2), unblock(1, 2), CLOSE])[-1] == {"ok": True}


@blocked.case("close")
def only_direct_blockers_count_and_wrong_state_comes_first(run):
    close_two, reopen_three = {"do": "close", "item": 2}, {"do": "reopen", "item": 3}
    close_three = {"do": "close", "item": 3}
    answers = run([CREATE, CREATE, CREATE, block(1, 2), block(2, 3), close_three, close_two, reopen_three,
                   CLOSE, CLOSE])
    assert answers[8:] == [{"ok": True}, error("wrong_state")]


for name, reason in (("create", "a new item is open and waits for nothing"), ("show", "it changes nothing"),
                     ("list", "it changes nothing"), ("journal", "it changes nothing"),
                     ("set_priority", "it changes no state"), ("edit", "it changes no state"),
                     ("add_label", "it changes no state"), ("remove_label", "it changes no state"),
                     ("add_user", "it changes no state"), ("assign", "it changes no state")):
    blocked.exempt_command(name, reason)
blocked.exempt_command("set_parent", "the only state it can change to is `open`")


no_cycles = standing(
    "no_cycles",
    "No item may, directly or over other items, wait for itself; a command that would make it do so, also one added "
    "later, is refused with `cycle`. Every entry of `blocked_by` counts, whether that item is done or not.",
)


@no_cycles.case("block")
def no_item_waits_for_itself(run):
    answers = run([CREATE, CREATE, CREATE, block(1, 1), block(1, 2), block(2, 3), block(2, 1), block(3, 1),
                   block(1, 3), shown(3)])
    assert [answers[i] for i in (3, 6, 7)] == [error("cycle")] * 3
    assert [answers[8], answers[9]["blocked_by"]] == [{"ok": True}, []]


@no_cycles.case("block")
def done_items_count_too(run):
    close_two = {"do": "close", "item": 2}
    assert run([CREATE, CREATE, close_two, block(1, 2), {"do": "reopen", "item": 2}, block(2, 1)])[-1] == error("cycle")


for name in ("create", "show", "start", "close", "reopen", "list", "set_priority", "journal", "edit",
             "add_label", "remove_label", "add_user", "assign", "unblock"):
    no_cycles.exempt_command(name, "it makes no item wait for another")
no_cycles.exempt_command("set_parent", "it changes no blocker; cycles of parts are bound by `no_part_of_itself`")


parts = statement(
    "parts",
    "An item has the field `parent`, the number of the item it is a part of, or `null` for none; a new item has "
    "`null` unless `create` says otherwise. An item has at most one parent and any number of parts. `set_parent` "
    "with `item` and `parent` sets it, in any state of either item, replacing the parent there was; `null` sets "
    "none. It answers `before`, the parent until then (see `set_before`). `create` can carry `parent`, a number or "
    "`null`, and still answers only `item`. A `parent` that is a number of no item (for `create` also the number "
    "the new item would get) is refused with `unknown_item`. Setting the parent the item has changes nothing. "
    "`list` does not show `parent`.",
)


@parts.case()
def parents_are_set_replaced_and_cleared(run):
    answers = run([CREATE, CREATE, {**CREATE, "parent": 2}, {**CREATE, "parent": None}, shown(3), shown(4),
                   set_parent(3, 1), shown(3), set_parent(3, None), shown(3)])
    assert [answers[2], answers[3]] == [{"ok": True, "item": 3}, {"ok": True, "item": 4}]
    assert [answers[i]["parent"] for i in (4, 5, 7, 9)] == [2, None, 1, None]


@parts.case()
def a_new_item_cannot_be_its_own_parent(run):
    assert run([{**CREATE, "parent": 1}, LIST]) == [error("unknown_item"), {"ok": True, "items": []}]


no_part_of_itself = standing(
    "no_part_of_itself",
    "No item may, directly or over other items, be a part of itself (see `parts`); a command that would make it so, "
    "also one added later, is refused with `cycle`. Parts and blockers are apart: a `blocked_by` entry is no part, "
    "so an item may wait for an item that is its part or its parent.",
)


@no_part_of_itself.case("set_parent")
def cycles_of_parts_are_refused(run):
    answers = run([CREATE, CREATE, CREATE, set_parent(1, 1), set_parent(2, 1), set_parent(3, 2), set_parent(1, 2),
                   set_parent(1, 3), shown(1), block(1, 2), block(3, 2)])
    assert [answers[i] for i in (3, 6, 7)] == [error("cycle")] * 3
    assert answers[8]["parent"] is None
    assert answers[9:] == [{"ok": True}] * 2


for name in ("show", "start", "close", "reopen", "list", "set_priority", "journal", "edit", "add_label",
             "remove_label", "add_user", "assign", "block", "unblock"):
    no_part_of_itself.exempt_command(name, "it makes no item a part of another")
no_part_of_itself.exempt_command("create", "a new item has no parts, so it cannot be above its parent")


open_parts = standing(
    "open_parts",
    "No command, also none added later, may close an item (change its state to `done`) while one of its parts is "
    "not done: `open_parts`, which comes directly after `blocked`. The part may be `open` or `doing`. Starting such "
    "an item is allowed.",
)


@open_parts.case("close")
def an_item_is_closed_only_after_its_parts(run):
    close_two, start_two = {"do": "close", "item": 2}, {"do": "start", "item": 2}
    answers = run([CREATE, {**CREATE, "parent": 1}, CLOSE, start_two, CLOSE, START, CLOSE, close_two, CLOSE])
    assert [answers[i] for i in (2, 4, 6)] == [error("open_parts")] * 3
    assert [answers[5], answers[7], answers[8]] == [{"ok": True}] * 3


for name, reason in (("create", "a new item is open"), ("show", "it changes nothing"), ("list", "it changes nothing"),
                     ("journal", "it changes nothing"), ("start", "it closes nothing"), ("reopen", "it closes nothing"),
                     ("set_priority", "it changes no state"), ("edit", "it changes no state"),
                     ("add_label", "it changes no state"), ("remove_label", "it changes no state"),
                     ("add_user", "it changes no state"), ("assign", "it changes no state"),
                     ("block", "it changes no state"), ("unblock", "it changes no state"),
                     ("set_parent", "it closes nothing")):
    open_parts.exempt_command(name, reason)


done_has_done_parts = standing(
    "done_has_done_parts",
    "Whenever a command, also one added later, leads to a `done` item having a part that is not done, that item "
    "becomes `open`, and so does every item it is a part of, all the way up, whatever state it was in (also one "
    "that was `doing`). The command itself is accepted, unless refused for another reason. Without such a done item "
    "no state is changed by this: an item that is `doing` stays so when a part of it is reopened or added. "
    "A command that would open an archived item this way is refused as `archived_frozen` says. "
    "Blockers do not stop the change to `open`, and items that merely wait for a reopened item keep their state.",
)


def states(answers):
    return [answer["state"] for answer in answers]


@done_has_done_parts.case("reopen")
def reopening_a_part_opens_all_above(run):
    close = [{"do": "close", "item": number} for number in (3, 2, 1)]
    answers = run([CREATE, {**CREATE, "parent": 1}, {**CREATE, "parent": 2}, {**CREATE, "parent": 1}, *close[:2],
                   {"do": "close", "item": 4}, close[2], {"do": "reopen", "item": 3}, shown(1), shown(2), shown(3),
                   shown(4)])
    assert states(answers[-4:]) == ["open", "open", "open", "done"]


@done_has_done_parts.case("create", "set_parent")
def a_new_open_part_opens_all_above(run):
    build = [CREATE, {**CREATE, "parent": 1}, {"do": "close", "item": 2}, CLOSE]
    look = [shown(1), shown(2)]
    assert states(run([*build, {**CREATE, "parent": 2}, *look])[-2:]) == ["open", "open"]
    assert states(run([*build, CREATE, set_parent(3, 2), *look])[-2:]) == ["open", "open"]


@done_has_done_parts.case("set_parent", "create")
def a_doing_item_above_a_done_one_is_opened_too(run):
    build = [CREATE, {**CREATE, "parent": 1}, {"do": "close", "item": 2}, START]
    assert run([*build, {**CREATE, "parent": 2}, SHOW])[-1]["state"] == "open"
    assert run([*build, CREATE, set_parent(3, 2), SHOW])[-1]["state"] == "open"


@done_has_done_parts.case("create", "set_parent", "reopen")
def without_a_done_item_above_no_state_changes(run):
    done_part = [{**CREATE, "parent": 1}, {"do": "close", "item": 2}]
    reopen_two = {"do": "reopen", "item": 2}
    answers = run([CREATE, START, *done_part, reopen_two, {**CREATE, "parent": 1}, CREATE, set_parent(4, 1), SHOW])
    assert answers[-1]["state"] == "doing"
    close_three = {"do": "close", "item": 3}
    answers = run([CREATE, CLOSE, CREATE, {"do": "close", "item": 2}, set_parent(2, 1), CREATE, close_three,
                   set_parent(3, 1), SHOW])
    assert answers[-1]["state"] == "done"


for name, reason in (("show", "it changes nothing"), ("list", "it changes nothing"), ("journal", "it changes nothing"),
                     ("start", "it takes only an open item, whose parent is not done"),
                     ("close", "it is refused while a part is not done, and makes no item less done"),
                     ("set_priority", "it changes no state or parent"), ("edit", "it changes no state or parent"),
                     ("add_label", "it changes no state or parent"),
                     ("remove_label", "it changes no state or parent"), ("add_user", "it changes no item"),
                     ("assign", "it changes no state or parent"), ("block", "it changes no state or parent"),
                     ("unblock", "it changes no state or parent")):
    done_has_done_parts.exempt_command(name, reason)


def found(answer):
    return [item["item"] for item in answer["items"]]


searching = statement(
    "search",
    "`search` answers with `items`, the list (as `item_lists` says) of all items that are not archived (see "
    "`archived_hidden`) and meet all the conditions given; "
    "it changes nothing. It can carry `text`, `label`, `state` and `assignee`, each of which can be left out; with "
    "none, all items are listed. `text`: the title holds it as one unbroken piece, anywhere, both compared after "
    "Unicode case folding (Python's `str.casefold`); `text` is taken as written, not trimmed, and the empty text is "
    "in every title. `label`: the item has that label, read as `label_form` says; a label too long to be added is "
    "accepted and finds nothing. `state`: as in `list`, one of `open`, `doing`, `done`, anything else is "
    "`bad_value`. `assignee`: the name of a user, exactly as kept (see `unknown_user`), for the items of that user, "
    "or `null` for the items without one; leaving `assignee` out is not the same as `null`. `first` cuts the list "
    "as `first` says.",
)


@searching.case()
def every_condition_given_must_be_met(run):
    outside = [add("outside", number) for number in (1, 2, 3, 4)]
    mine = [{**ASSIGN, "item": number} for number in (1, 2, 3, 5)]
    build = [CREATE, CREATE, CREATE, CREATE, CREATE, {"do": "edit", "item": 2, "title": "Oil"}, ANN, *outside, *mine,
             {"do": "close", "item": 3}]
    ask = search(text="door", label="outside", state="open", assignee="ann")
    assert found(run([*build, ask])[-1]) == [1]


@searching.case()
def without_conditions_all_items_are_found(run):
    answers = run([CREATE, CREATE, CLOSE, LIST, search()])
    assert answers[-1] == answers[-2]


@searching.case()
def text_is_found_anywhere_in_the_title_in_any_case(run):
    titles = ["Paint the DOOR", "Doorbell", "Do or die", "Straße"]
    build = [{"do": "create", "title": title} for title in titles]
    asks = [search(text=text) for text in ("dOoR", "STRASSE", "", " door", "door ", "window")]
    assert [found(a) for a in run([*build, *asks])[4:]] == [[1, 2], [4], [1, 2, 3, 4], [1], [], []]


@searching.case()
def a_label_is_matched_whole(run):
    asks = [search(label=label) for label in (" OutSide ", "out", "abcdefghijklm")]
    answers = run([CREATE, CREATE, add("outside", 2), *asks])
    assert [found(a) for a in answers[3:]] == [[2], [], []]


@searching.case()
def a_state_is_one_of_the_three(run):
    asks = [search(state=state) for state in ("open", "doing", "done", "Open", "")]
    answers = run([CREATE, CREATE, CREATE, {"do": "start", "item": 2}, {"do": "close", "item": 3}, *asks])[5:]
    assert [found(a) for a in answers[:3]] == [[1], [2], [3]]
    assert answers[3:] == [error("bad_value")] * 2


@searching.case()
def null_finds_the_items_without_assignee(run):
    answers = run([CREATE, CREATE, ANN, ASSIGN, search(assignee="ann"), search(assignee=None), search()])
    assert [found(a) for a in answers[4:]] == [[1], [2], [1, 2]]


@unknown_user.case("search")
def searching_for_a_missing_user_is_refused(run):
    asks = [search(assignee=name) for name in ("bob", "Ann", " ann", "")]
    assert run([ANN, *asks])[1:] == [error("unknown_user")] * 4


@label_form.case("search", "add_label")
def a_searched_label_is_trimmed_lowered_and_not_empty(run):
    answers = run([CREATE, add("outside"), search(label="\t OUTSIDE "), search(label=""), search(label=" \n")])
    assert found(answers[2]) == [1]
    assert answers[3:] == [error("bad_value")] * 2


@first.case("search")
def search_is_filtered_before_it_is_cut(run):
    answers = run([CREATE, CREATE, CREATE, CLOSE, search(state="open", first=1), search(first=9), search()])
    assert found(answers[4]) == [2]
    assert answers[5] == answers[6]


@first.case("search")
def a_bad_first_for_search_is_refused(run):
    asks = [search(first=value) for value in (0, -1, 1.5, "2", True, None)]
    assert run([CREATE, *asks])[1:] == [error("bad_value")] * 6


@item_lists.case("search", "set_priority")
def search_is_sorted_by_priority_then_number(run):
    urgent = {"do": "set_priority", "item": 3, "priority": 5}
    answers = run([CREATE, CREATE, CREATE, urgent, LIST, search(text="door"), search(text="door", first=2)])
    assert found(answers[-2]) == [3, 1, 2]
    assert answers[-2] == answers[-3]
    assert answers[-1]["items"] == answers[-2]["items"][:2]


for rule, reason in (
        (show_every_field, "it only reads"), (unknown_item, "it names no item"),
        (set_before, "its name does not begin with set_"), (percentages, "its answer has no percentage"),
        (journaled, "it changes nothing"), (newest_first, "its answer has no list of things that happened"),
        (done_gets_no_blocker, "it gives no item a blocker"), (blocked, "it changes nothing"),
        (no_cycles, "it changes nothing"), (no_part_of_itself, "it changes nothing"),
        (open_parts, "it changes nothing"), (done_has_done_parts, "it changes nothing")):
    rule.exempt_command("search", reason)


archiving = statement(
    "archive",
    "An item has the field `archived`, true or false; a new item has false. `archive` with `item` sets it to true: "
    "the item must be `done`, otherwise `wrong_state`. `unarchive` with `item` sets it to false; when the item is "
    "not archived, that is `wrong_state`. Both answer only `ok` and change no other field, except that `unarchive` "
    "sets `assignee` to `null` when that user has been removed (see `remove_user`). `archive` of an archived "
    "item is refused with `archived` (see `archived_frozen`).",
)


@archiving.case()
def a_done_item_is_archived_and_brought_back(run):
    answers = run([CREATE, CLOSE, SHOW, archive(), SHOW, unarchive(), SHOW])
    assert [answers[3], answers[5]] == [{"ok": True}] * 2
    assert answers[4] == {**answers[2], "archived": True}
    assert answers[6] == answers[2]


@archiving.case()
def only_done_items_are_archived_and_only_archived_ones_unarchived(run):
    answers = run([CREATE, archive(), unarchive(), START, archive(), CLOSE, unarchive(), archive(), archive()])
    assert [answers[i] for i in (1, 2, 4, 6)] == [error("wrong_state")] * 4
    assert answers[8] == error("archived")


archived_hidden = standing(
    "archived_hidden",
    "An archived item appears in no list of items, search, count or sum, in no answer of any command, also those "
    "added later; only `show` and `journal` still give it (and `blocked_by` and `parent` of other items keep its "
    "number). Such an item is left out before `first` cuts a list. After `unarchive` it appears again.",
)


@archived_hidden.case("list", "search", "archive", "unarchive")
def archived_items_are_neither_listed_nor_found(run):
    asks = [LIST, search(), search(state="done", text="door")]
    cut = [{**LIST, "first": 1}, search(first=1)]
    answers = run([CREATE, CREATE, CLOSE, archive(), *asks, *cut, SHOW, JOURNAL, unarchive(), LIST])
    assert [found(a) for a in answers[4:9]] == [[2], [2], [], [2], [2]]
    assert answers[9]["archived"] is True
    assert answers[10]["entries"] == [entry("archived", False, True), entry("state", "open", "done")]
    assert found(answers[-1]) == [1, 2]


@archived_hidden.case("show", "journal")
def show_and_journal_still_give_an_archived_item(run):
    answers = run([CREATE, CLOSE, archive(), SHOW, JOURNAL])
    assert [answers[3]["title"], len(answers[4]["entries"])] == ["Paint the door", 2]


for name in ("create", "start", "close", "reopen", "set_priority", "edit", "add_label", "remove_label", "add_user",
             "assign", "block", "unblock", "set_parent"):
    archived_hidden.exempt_command(name, "its answer has no list, count or sum of items")


archived_frozen = standing(
    "archived_frozen",
    "Except for `unarchive` (and `show` and `journal`, which only read; `bulk` is bound for each item as the "
    "command it gives is), every command, also those added later, "
    "that names an archived item in any field (such as `item`, `blocker` or `parent`; `by` names a user, not an item) or would change any field of one, "
    "directly or by what follows from it (see `done_has_done_parts`), is refused with `archived`, also when it would "
    "otherwise change nothing. In the order of the errors `archived` comes directly before `wrong_state`.",
)


@archived_frozen.case("start", "close", "reopen", "set_priority", "edit", "add_label", "remove_label", "assign",
                      "archive")
def commands_on_an_archived_item_are_refused(run):
    asks = [START, CLOSE, REOPEN, URGENT, EDIT, add("door"), remove("door"), NOBODY, archive()]
    answers = run([CREATE, CLOSE, archive(), SHOW, JOURNAL, *asks, SHOW, JOURNAL])
    assert answers[5:-2] == [error("archived")] * len(asks)
    assert answers[-2:] == answers[3:5]


@archived_frozen.case("block", "unblock", "set_parent", "create")
def naming_an_archived_item_in_any_field_is_refused(run):
    asks = [block(1, 2), block(2, 1), unblock(1, 2), unblock(2, 1), set_parent(1, None), set_parent(1, 2),
            set_parent(2, 1), {**CREATE, "parent": 1}]
    answers = run([CREATE, CREATE, block(2, 1), CLOSE, archive(), *asks, shown(2), LIST])
    assert answers[5:-2] == [error("archived")] * len(asks)
    assert [answers[-2]["blocked_by"], answers[-2]["parent"], found(answers[-1])] == [[1], None, [2]]


@archived_frozen.case("reopen", "create", "set_parent")
def what_would_open_an_archived_item_is_refused(run):
    build = [CREATE, {**CREATE, "parent": 1}, {**CREATE, "parent": 2}, CREATE, {"do": "close", "item": 3},
             {"do": "close", "item": 2}, CLOSE, archive()]
    asks = [{"do": "reopen", "item": 3}, {"do": "reopen", "item": 2}, {**CREATE, "parent": 2},
            {**CREATE, "parent": 3}, set_parent(4, 2)]
    look = [SHOW, shown(2), shown(3), shown(4), JOURNAL, LIST]
    answers = run([*build, *look, *asks, *look, CREATE])
    assert answers[14:19] == [error("archived")] * 5
    assert answers[19:25] == answers[8:14]
    assert answers[-1] == {"ok": True, "item": 5}


@archived_frozen.case("set_parent")
def a_part_can_leave_an_archived_item(run):
    answers = run([CREATE, {**CREATE, "parent": 1}, {"do": "close", "item": 2}, CLOSE, archive(), set_parent(2, None)])
    assert answers[-1] == {"ok": True, "before": 1}


for name, reason in (("show", "it only reads and still gives archived items"),
                     ("journal", "it only reads and still gives archived items"),
                     ("unarchive", "it is the exception"), ("list", "it names no item and changes none"),
                     ("search", "it names no item and changes none"), ("add_user", "it names no item and changes none")):
    archived_frozen.exempt_command(name, reason)


archived_is_done = statement(
    "archived_is_done",
    "For the items that wait for it (see `blocked`), an archived item still counts as done.",
)


@archived_is_done.case()
def an_item_waiting_for_an_archived_one_can_be_closed(run):
    two = [{"do": "start", "item": 2}, {"do": "close", "item": 2}]
    assert run([CREATE, CREATE, block(2, 1), CLOSE, archive(), *two])[-2:] == [{"ok": True}] * 2


@show_every_field.case("archive", "unarchive")
def whether_an_item_is_archived_is_shown(run):
    answers = run([CREATE, CLOSE, archive(), SHOW, unarchive(), SHOW])
    assert [answers[3]["archived"], answers[5]["archived"]] == [True, False]


@unknown_item.case("archive", "unarchive")
def archiving_missing_items_is_refused(run):
    commands = [make(number) for make in (archive, unarchive) for number in (0, -1, 2)]
    assert run([CREATE, *commands])[1:] == [error("unknown_item")] * 6


@journaled.case("archive", "unarchive")
def archiving_is_an_entry(run):
    answers = run([CREATE, CLOSE, archive(), unarchive(), JOURNAL])
    assert answers[-1]["entries"][:2] == [entry("archived", True, False), entry("archived", False, True)]


for name in ("archive", "unarchive"):
    for rule, reason in (
            (label_form, "it carries no label"),
            (first, "it does not only read"), (set_before, "its name does not begin with set_"),
            (percentages, "its answer has no percentage"), (item_lists, "its answer has no list of items"),
            (newest_first, "its answer has no list of things that happened"),
            (done_gets_no_blocker, "it gives no item a blocker"), (blocked, "it changes no state"),
            (no_cycles, "it makes no item wait for another"), (no_part_of_itself, "it makes no item a part of another"),
            (open_parts, "it changes no state"), (done_has_done_parts, "it changes no state or parent")):
        rule.exempt_command(name, reason)


def give(item, user="ann"):
    return {"do": "assign", "item": item, "user": user}


def load(hours, count, share):
    return {"ok": True, "hours": hours, "count": count, "share": share}


estimates = statement(
    "estimate",
    "An item has the field `estimate`, its hours; a new item has 0. `set_estimate` with `item` and `hours` sets it, "
    "in any state (also `done`), and answers with `before` (see `set_before`). `hours` is a whole number of at least "
    "0, with no upper limit; 2.0 counts as 2; anything else (a negative number, a fraction, no number) is refused "
    "with `bad_value`. An item keeps its estimate when its state changes. `list` and `search` do not show it.",
)


@estimates.case()
def sets_and_keeps_the_estimate(run):
    answers = run([CREATE, SHOW, estimate(5), estimate(7.0), CLOSE, estimate(0), estimate(10**6), REOPEN, SHOW])
    assert answers[1]["estimate"] == 0
    assert [answers[i] for i in (2, 3, 5, 6)] == [{"ok": True, "before": before} for before in (0, 5, 7, 0)]
    assert answers[-1]["estimate"] == 10**6


@estimates.case()
def other_hours_are_refused(run):
    asks = [estimate(hours) for hours in (-1, 1.5, "2", True, None)]
    answers = run([CREATE, *asks, SHOW])
    assert answers[1:-1] == [error("bad_value")] * 5
    assert answers[-1]["estimate"] == 0


loads = statement(
    "load",
    "`load` with `user`, the name of a user, answers with `hours`, `count` and `share`, and changes nothing. Done "
    "items count nowhere here (see `done_hours_count_nowhere`). `hours` is the sum of the estimates of the items "
    "assigned to that user that are not done, `count` the number of those items (also those with estimate 0). "
    "`share` is the percentage (see `percentages`) that `hours` is of the sum of the estimates of all items that are "
    "not done, whoever they are assigned to, also nobody; it is 100 when that sum is 0, also for a user without items.",
)


@loads.case()
def sums_the_open_and_doing_items_of_the_user(run):
    build = [CREATE, CREATE, CREATE, CREATE, CREATE, ANN, BOB, give(1), give(2), give(3), give(4, "bob"),
             estimate(1, 1), estimate(1, 2), estimate(4, 4), estimate(3, 5), {"do": "start", "item": 2}]
    answers = run([*build, LOAD, {**LOAD, "user": "bob"}])
    assert answers[-2:] == [load(2, 3, 22), load(4, 1, 44)]


@loads.case()
def the_share_is_full_without_any_hours(run):
    bob = {**LOAD, "user": "bob"}
    answers = run([CREATE, ANN, BOB, LOAD, ASSIGN, LOAD, estimate(2), bob])
    assert [answers[3], answers[5], answers[7]] == [load(0, 0, 100), load(0, 1, 100), load(0, 0, 0)]


done_hours = standing(
    "done_hours_count_nowhere",
    "The hours (`estimate`) of a done item count nowhere: in no sum of hours, neither in a part nor in the whole of "
    "a percentage, and towards no limit on hours, also in commands and limits added later. The item keeps its "
    "`estimate`, and its hours count again when it is no longer done.",
)


@done_hours.case("load", "close", "reopen")
def done_hours_are_left_out_until_reopened(run):
    build = [CREATE, CREATE, ANN, ASSIGN, estimate(3), estimate(1, 2)]
    answers = run([*build, LOAD, CLOSE, LOAD, {**ASSIGN, "item": 2}, LOAD, REOPEN, LOAD])
    assert [answers[i] for i in (6, 8, 10, 12)] == [load(3, 1, 75), load(0, 0, 0), load(1, 1, 100), load(4, 2, 100)]


for name in ("create", "show", "start", "list", "set_priority", "journal", "edit", "add_label", "remove_label",
             "block", "unblock", "add_user", "assign", "set_parent", "search", "archive", "unarchive", "set_estimate"):
    done_hours.exempt_command(name, "it sums no hours and has no limit on them")


@unknown_user.case("load")
def the_load_of_a_missing_user_is_refused(run):
    asks = [{**LOAD, "user": name} for name in ("bob", "Ann", " ann", "")]
    assert run([ANN, *asks])[1:] == [error("unknown_user")] * 4


@show_every_field.case("set_estimate")
def a_set_estimate_is_shown(run):
    assert run([CREATE, estimate(5), SHOW])[-1]["estimate"] == 5


@unknown_item.case("set_estimate")
def an_estimate_for_a_missing_item_is_refused(run):
    assert run([CREATE, *[estimate(1, number) for number in (0, -1, 2)]])[1:] == [error("unknown_item")] * 3


@set_before.case("set_estimate")
def set_estimate_answers_the_old_hours(run):
    assert [a["before"] for a in run([CREATE, estimate(5), estimate(2), estimate(2)])[1:]] == [0, 5, 2]


@percentages.case("load")
def the_share_is_rounded_down(run):
    build = [CREATE, CREATE, ANN, ASSIGN, estimate(2), estimate(1, 2)]
    assert run([*build, LOAD])[-1]["share"] == 66


@journaled.case("set_estimate")
def a_change_of_estimate_is_an_entry(run):
    assert run([CREATE, estimate(5), estimate(5), JOURNAL])[-1]["entries"] == [entry("estimate", 0, 5)]


@archived_hidden.case("load")
def archived_items_are_not_in_the_load(run):
    build = [CREATE, CREATE, ANN, ASSIGN, estimate(3), estimate(1, 2), CLOSE, archive()]
    assert run([*build, LOAD])[-1] == load(0, 0, 0)


@archived_frozen.case("set_estimate")
def an_archived_item_gets_no_estimate(run):
    answers = run([CREATE, CLOSE, archive(), estimate(5), estimate(0), SHOW])
    assert answers[3:5] == [error("archived")] * 2
    assert answers[5]["estimate"] == 0


for rule, reason in (
        (percentages, "its answer has no percentage"),
        (archived_hidden, "its answer has no list, count or sum of items")):
    rule.exempt_command("set_estimate", reason)
for rule, reason in (
        (show_every_field, "it only reads"), (unknown_item, "it names no item"),
        (set_before, "its name does not begin with set_"), (journaled, "it changes nothing"),
        (archived_frozen, "it names no item and changes none")):
    rule.exempt_command("load", reason)
for name in ("set_estimate", "load"):
    for rule, reason in (
            (label_form, "it carries no label"), (first, "its answer has no list"),
            (item_lists, "its answer has no list of items"),
            (newest_first, "its answer has no list of things that happened"),
            (done_gets_no_blocker, "it gives no item a blocker"), (blocked, "it changes no state"),
            (no_cycles, "it makes no item wait for another"), (no_part_of_itself, "it makes no item a part of another"),
            (open_parts, "it changes no state"), (done_has_done_parts, "it changes no state or parent")):
        rule.exempt_command(name, reason)


roles = statement(
    "roles",
    "Every user has a role, `member` or `guest`; a new user is a `member`. `set_role` with `user` and `role` sets it "
    "and answers with `before`, the role until then (see `set_before`). Any other `role` is refused with `bad_value`, "
    "a `user` that does not exist with `unknown_user`. Setting the role the user has is accepted. Roles matter only "
    "while protection is on (see `protected`).",
)


@roles.case()
def a_new_user_is_a_member_and_the_role_can_be_set(run):
    asks = [set_role("ann", role) for role in ("guest", "guest", "member", "member")]
    answers = run([ANN, *asks])[1:]
    assert [answer["before"] for answer in answers] == ["member", "guest", "guest", "member"]


@roles.case()
def only_the_two_roles_and_existing_users(run):
    asks = [*[set_role("ann", role) for role in ("admin", "", "Guest", " member")], set_role("bob", "admin"),
            set_role("bob", "guest")]
    answers = run([ANN, *asks, set_role("ann", "member")])
    assert answers[1:-1] == [*[error("bad_value")] * 5, error("unknown_user")]
    assert answers[-1] == {"ok": True, "before": "member"}


protection = statement(
    "protection",
    "`protect` with `on`, true or false, switches protection on or off and answers only `ok`; at the start it is "
    "off. Switching to what it already is, is accepted. What protection does is said by `protected`. `protect` "
    "and `set_role` are bound by it like every command that does more than read, so it can be switched off only by "
    "a member, and when there is no member it stays on.",
)


@protection.case()
def it_is_off_at_the_start_and_switched_by_members(run):
    answers = run([CREATE, ANN, protect(False), protect(True), CREATE, protect(False), by("ann", protect(True)),
                   by("ann", protect(False)), CREATE])
    assert answers[2:4] == [OK] * 2
    assert answers[4:6] == [error("not_allowed")] * 2
    assert answers[6:8] == [OK] * 2
    assert answers[8] == {"ok": True, "item": 2}


protected = standing(
    "protected",
    "While protection is on, every command that is not only for reading, also those added later, must have a `by` "
    "that names a user with the role `member`; otherwise (no `by`, `null`, a name of no user, a guest) it is "
    "refused with `not_allowed`, which comes directly after `unknown_command`, before every other error. The one "
    "exceptions are `create`, `watch` and `unwatch`, which a guest may give too (each still needs a `by` that names "
    "a user; a guest may name any user in `user`). `bulk` is no exception, whatever its `change`. Commands that "
    "only read (`show`, `list`, `journal`, `search`, `load`, `sprint`, `inbox`) are not restricted by protection.",
)


@protected.case(*CHANGING)
def only_members_change_things(run):
    on = by("ann", protect(True))
    members_only = [command for command in CHANGES if command["do"] not in ("create", "watch", "unwatch")]
    for user, refused in ((None, CHANGES), ("eve", CHANGES), ("bob", members_only)):
        asks = [by(user, command) for command in refused]
        assert after_world(run, [on, *asks])[1:] == [error("not_allowed")] * len(asks)
    answers = after_world(run, [on, *[by("ann", command) for command in CHANGES]])
    assert all(answer["ok"] for answer in answers), answers


@protected.case("create")
def guests_may_create(run):
    answers = after_world(run, [by("ann", protect(True)), by("bob", CREATE)])
    assert answers[-1] == {"ok": True, "item": 4}


@protected.case(*READING)
def reading_is_not_restricted(run):
    on = by("ann", protect(True))
    for user in (None, "ann", "bob"):
        assert all(answer["ok"] for answer in after_world(run, [on, *[by(user, command) for command in READS]]))
    assert after_world(run, [on, by("eve", LIST)])[-1] == error("unknown_user")


journal_by = standing(
    "journal_by",
    "Every entry of a journal, whatever command caused it, also commands added later, has the field `by`: the `by` "
    "of that command, or `null` when it had none. This also holds for changes that follow from a command (see "
    "`done_has_done_parts`), and whether protection is on or off.",
)


@journal_by.case("start", "close", "reopen", "set_priority", "edit", "add_label", "remove_label", "assign",
                 "set_estimate", "block", "unblock", "set_parent", "archive", "unarchive", "journal")
def every_entry_names_who_gave_the_command(run):
    build = [ANN, CREATE, CREATE]
    close_two = {"do": "close", "item": 2}
    changes = [START, block(1, 2), unblock(1, 2), URGENT, EDIT, add("door"), remove("door"), ASSIGN, estimate(2),
               set_parent(1, 2), CLOSE, REOPEN, CLOSE, close_two, {"do": "archive", "item": 1}, unarchive(1)]
    for user in ("ann", None):
        entries = run([*build, *[by(user, command) for command in changes], JOURNAL])[-1]["entries"]
        assert len(entries) >= len(changes) - 1
        assert {made["by"] for made in entries} == {user}
    assert [made["by"] for made in run([*build, START, by("ann", CLOSE), JOURNAL])[-1]["entries"]] == ["ann", None]


@journal_by.case("create")
def what_follows_from_a_command_names_its_giver(run):
    answers = run([ANN, CREATE, CLOSE, by("ann", {**CREATE, "parent": 1}), JOURNAL])
    assert answers[-1]["entries"][0] == entry("state", "done", "open", "ann")


for name, reason in (("show", "it only reads"), ("list", "it only reads"), ("search", "it only reads"),
                     ("load", "it only reads"), ("add_user", "it changes no item"),
                     ("set_role", "it changes no item"), ("protect", "it changes no item")):
    journal_by.exempt_command(name, reason)


@unknown_user.case(*CHANGING, *READING)
def every_command_names_its_giver(run):
    commands = [*READS, *CHANGES]
    for command in commands:
        assert after_world(run, [by("eve", command)]) == [error("unknown_user")], command
    assert after_world(run, [by("Ann", CREATE), by(" ann", CREATE), by("", CREATE)]) == [error("unknown_user")] * 3
    assert all(answer["ok"] for answer in after_world(run, [by(None, command) for command in commands]))
    assert all(answer["ok"] for answer in after_world(run, [by("bob", command) for command in commands]))


@unknown_user.case("set_role")
def the_role_of_a_missing_user_is_refused(run):
    assert run([set_role("bob", "guest")]) == [error("unknown_user")]


@set_before.case("set_role")
def set_role_answers_the_old_role(run):
    answers = run([ANN, set_role("ann", "guest"), set_role("ann", "member")])
    assert [answer["before"] for answer in answers[1:]] == ["member", "guest"]


for name in ("set_role", "protect"):
    for rule, reason in (
            (label_form, "it carries no label"),
            (first, "it does not only read"), (show_every_field, "it changes no item"),
            (unknown_item, "it names no item"), (percentages, "its answer has no percentage"),
            (item_lists, "its answer has no list of items"), (journaled, "it changes no field of an item"),
            (newest_first, "its answer has no list of things that happened"),
            (done_gets_no_blocker, "it gives no item a blocker"), (blocked, "it changes no state"),
            (no_cycles, "it makes no item wait for another"), (no_part_of_itself, "it makes no item a part of another"),
            (open_parts, "it changes no state"), (done_has_done_parts, "it changes no item"),
            (archived_hidden, "its answer has no list, count or sum of items"),
            (archived_frozen, "it names no item and changes none"), (done_hours, "it sums no hours and has no limit on them")):
        rule.exempt_command(name, reason)
set_before.exempt_command("protect", "its name does not begin with set_")


limits = statement(
    "set_limit",
    "Every user has a limit on work: how many items assigned to the user can be `doing` at the same time, or `null` "
    "for no limit; a new user has `null`. `set_limit` with `user` and `limit` sets it and answers with `before`, the "
    "limit until then (see `set_before`). `limit` is `null` or a whole number of at least 0, with no upper limit; "
    "2.0 counts as 2; anything else (a negative number, a fraction, no number) is refused with `bad_value`. A `user` "
    "that does not exist is refused with `unknown_user`. A limit below the present number of `doing` items is "
    "accepted and changes no item. What the limit does is said by `work_limit`.",
)


@limits.case()
def a_limit_is_set_answered_and_removed(run):
    asks = [set_limit("ann", limit) for limit in (2, 0, 3.0, 10**6, None, None)]
    assert [answer["before"] for answer in run([ANN, *asks])[1:]] == [None, 2, 0, 3, 10**6, None]


@limits.case()
def other_limits_are_refused(run):
    asks = [set_limit("ann", limit) for limit in (-1, 1.5, "2", True)]
    answers = run([ANN, set_limit("ann", 4), *asks, set_limit("ann", None)])
    assert answers[2:-1] == [error("bad_value")] * 4
    assert answers[-1] == {"ok": True, "before": 4}


@limits.case()
def a_lower_limit_leaves_the_items(run):
    build = [ANN, CREATE, CREATE, give(1), give(2), START, {"do": "start", "item": 2}]
    answers = run([*build, LIST, set_limit("ann", 0), LIST])
    assert answers[-2] == {"ok": True, "before": None}
    assert answers[-1] == answers[-3]


work_limit = standing(
    "work_limit",
    "No command, also none added later, may raise the number of a user's items that are `doing` when that number is "
    "then above the limit of the user (see `set_limit`): `too_much_work`, which comes directly after `open_parts`. "
    "What counts is the number before and after the whole command. A command that does not raise the number is not "
    "refused for this, also while the number is above the limit. Items without assignee count for nobody, and only "
    "items in the state `doing` count.",
)


@work_limit.case("start", "set_limit")
def no_item_is_started_beyond_the_limit(run):
    start_two = {"do": "start", "item": 2}
    build = [ANN, CREATE, CREATE, give(1), give(2), set_limit("ann", 1), START]
    answers = run([*build, start_two, shown(2), {**JOURNAL, "item": 2}, set_limit("ann", 2), start_two])
    assert answers[7] == error("too_much_work")
    assert answers[8]["state"] == "open"
    assert answers[9]["entries"] == [entry("assignee", None, "ann")]
    assert answers[-1] == OK


@work_limit.case("assign")
def a_doing_item_is_not_assigned_beyond_the_limit(run):
    build = [ANN, BOB, CREATE, CREATE, set_limit("ann", 0), give(2), START, give(1, "bob")]
    answers = run([*build, give(1), SHOW])
    assert answers[5:8] == [OK] * 3
    assert answers[-2] == error("too_much_work")
    assert answers[-1]["assignee"] == "bob"


@work_limit.case("assign", "close", "reopen", "start", "edit")
def above_the_limit_only_a_raise_is_refused(run):
    start_two, start_three = {"do": "start", "item": 2}, {"do": "start", "item": 3}
    build = [ANN, CREATE, CREATE, CREATE, give(1), give(2), give(3), START, start_two, set_limit("ann", 0)]
    answers = run([*build, give(1), EDIT, CLOSE, REOPEN, START, start_three, NOBODY, START, ASSIGN])
    assert answers[10:14] == [OK] * 4
    assert answers[14:16] == [error("too_much_work")] * 2
    assert answers[16:18] == [OK] * 2
    assert answers[18] == error("too_much_work")


for name, reason in (
        ("create", "a new item is open and assigned to nobody"), ("show", "it only reads"), ("list", "it only reads"),
        ("search", "it only reads"), ("journal", "it only reads"), ("load", "it only reads"),
        ("set_priority", "it changes no state or assignee"), ("add_label", "it changes no state or assignee"),
        ("remove_label", "it changes no state or assignee"), ("block", "it changes no state or assignee"),
        ("unblock", "it changes no state or assignee"), ("set_parent", "the only state it can change to is `open`"),
        ("add_user", "a new user has no items"), ("archive", "it takes only a done item and leaves it done"),
        ("unarchive", "an archived item is done, so it comes back done"),
        ("set_estimate", "it changes no state or assignee"), ("set_role", "it changes no item"),
        ("protect", "it changes no item")):
    work_limit.exempt_command(name, reason)


@set_before.case("set_limit")
def set_limit_answers_the_old_limit(run):
    assert run([ANN, set_limit("ann", 2), set_limit("ann", 2)])[-1] == {"ok": True, "before": 2}


@unknown_user.case("set_limit")
def the_limit_of_a_missing_user_is_refused(run):
    asks = [set_limit(name, 1) for name in ("bob", "Ann", " ann", "")]
    assert run([ANN, *asks])[1:] == [error("unknown_user")] * 4


for rule, reason in (
        (label_form, "it carries no label"), (first, "it does not only read"),
        (show_every_field, "it changes no item"), (unknown_item, "it names no item"),
        (percentages, "its answer has no percentage"), (item_lists, "its answer has no list of items"),
        (journaled, "it changes no field of an item"),
        (newest_first, "its answer has no list of things that happened"),
        (done_gets_no_blocker, "it gives no item a blocker"), (blocked, "it changes no state"),
        (no_cycles, "it makes no item wait for another"), (no_part_of_itself, "it makes no item a part of another"),
        (open_parts, "it changes no state"), (done_has_done_parts, "it changes no item"),
        (archived_hidden, "its answer has no list, count or sum of items"),
        (archived_frozen, "it names no item and changes none"),
        (done_hours, "it limits a number of items, not hours"), (journal_by, "it changes no item")):
    rule.exempt_command("set_limit", reason)


merging = statement(
    "merge",
    "`merge` with `item` and `into`, the numbers of two items that turned out to be the same, answers only `ok`. "
    "`into` names an item as `item` does. The same number twice is `bad_value` (also when no item has it); a number "
    "of no item is `unknown_item`; when either of the two is done, it is `wrong_state` (`open` and `doing` are both "
    "accepted). In one command: the item `into` gets the labels of `item` in addition to its own; every direct part "
    "of `item`, done or not, becomes a part of `into`; every item that waits for `item`, done or not, waits for "
    "`into` instead (once, also when it waited for both); `item` no longer waits for anything and becomes `done`, "
    "also when it waited for an item that is not done. Nothing else changes: `item` keeps its labels, title, "
    "priority, assignee, estimate and parent, and `into` keeps its state, blockers and parent. When a done item "
    "waits for `item` and not for `into`, the merge would give it a new blocker and is refused with `wrong_state` "
    "(see `done_gets_no_blocker`). It is refused with `cycle` when it would make an item wait for itself (`into` "
    "waits for `item`, directly or over other items) or be a part of itself (`into` is a part of `item`, directly or "
    "over other items). An archived item that is named, or that waits for `item` or is a part of it, gives "
    "`archived` (see `archived_frozen`).",
)


@merging.case()
def labels_parts_and_waiting_items_move_over(run):
    build = [CREATE, CREATE, CREATE, CREATE, CREATE, add("door"), add("paint"), add("door", 2), add("oil", 2),
             set_parent(3, 1), set_parent(4, 1), {"do": "close", "item": 4}, block(5, 1), block(5, 2), block(3, 1),
             block(1, 4), block(2, 4), set_parent(1, 5), START]
    answers = run([*build, merge(1, 2), SHOW, shown(2), shown(3), shown(4), shown(5)])[len(build):]
    assert answers[0] == OK
    one, two, three, four, five = answers[1:]
    assert [one["state"], one["blocked_by"], one["labels"], one["parent"]] == ["done", [], ["door", "paint"], 5]
    assert [two["state"], two["blocked_by"], two["labels"], two["parent"]] == ["open", [4], ["door", "oil", "paint"], None]
    assert [three["parent"], four["parent"], three["blocked_by"], five["blocked_by"]] == [2, 2, [2], [2]]


@merging.case()
def both_must_be_there_differ_and_not_be_done(run):
    asks = [merge(1, 1), merge(9, 9), merge(9, 1), merge(1, 9), merge(1, 2), merge(2, 1)]
    answers = run([CREATE, CREATE, {"do": "close", "item": 2}, *asks])[3:]
    assert answers == [*[error("bad_value")] * 2, *[error("unknown_item")] * 2, *[error("wrong_state")] * 2]


@merging.case()
def an_item_may_be_merged_into_its_blocker_or_its_parent(run):
    answers = run([CREATE, CREATE, block(1, 2), set_parent(1, 2), merge(1, 2), SHOW, shown(2)])
    assert answers[4] == OK
    assert [answers[5]["blocked_by"], answers[6]["blocked_by"], answers[6]["parent"]] == [[], [], None]


@merging.case()
def a_done_item_that_waits_for_both_loses_one_blocker(run):
    build = [CREATE, CREATE, CREATE, block(3, 1), block(3, 2), {"do": "close", "item": 1}, {"do": "close", "item": 2},
             {"do": "close", "item": 3}, REOPEN, {"do": "reopen", "item": 2}]
    assert run([*build, merge(1, 2), shown(3)])[-1]["blocked_by"] == [2]


@show_every_field.case("merge")
def what_merge_changes_is_shown(run):
    answers = run([CREATE, CREATE, add("door"), merge(1, 2), SHOW, shown(2)])
    assert [answers[4]["state"], answers[5]["labels"]] == ["done", ["door"]]


@unknown_item.case("merge")
def merging_with_a_missing_item_is_refused(run):
    asks = [command for number in (0, -1, 3) for command in (merge(number, 1), merge(1, number))]
    assert run([CREATE, CREATE, *asks])[2:] == [error("unknown_item")] * 6


@journaled.case("merge")
def a_merge_writes_to_every_item_it_changes(run):
    build = [CREATE, CREATE, CREATE, add("door"), set_parent(3, 1), block(3, 1)]
    answers = run([*build, merge(1, 2), JOURNAL, {**JOURNAL, "item": 2}, {**JOURNAL, "item": 3}])
    assert answers[-3]["entries"][0] == entry("state", "open", "done")
    assert answers[-2]["entries"] == [entry("labels", [], ["door"])]
    assert answers[-1]["entries"][:2] == [entry("blocked_by", [1], [2]), entry("parent", 1, 2)]


@journal_by.case("merge")
def a_merge_names_its_giver(run):
    answers = run([ANN, CREATE, CREATE, add("door"), by("ann", merge(1, 2)), {**JOURNAL, "item": 2}])
    assert answers[-1]["entries"] == [entry("labels", [], ["door"], "ann")]


@done_gets_no_blocker.case("merge")
def a_merge_gives_a_done_item_no_blocker(run):
    build = [CREATE, CREATE, CREATE, block(3, 1), {"do": "close", "item": 1}, {"do": "close", "item": 3}, REOPEN]
    answers = run([*build, merge(1, 2), shown(3)])[len(build):]
    assert answers[0] == error("wrong_state")
    assert answers[1]["blocked_by"] == [1]


@blocked.case("merge")
def a_waiting_item_is_merged_and_its_waiters_wait_on(run):
    answers = run([CREATE, CREATE, CREATE, CREATE, block(1, 3), block(4, 1), merge(1, 2), {"do": "close", "item": 4}])
    assert answers[-2:] == [OK, error("blocked")]


@no_cycles.case("merge")
def a_merge_makes_no_item_wait_for_itself(run):
    build = [CREATE, CREATE, CREATE, CREATE, block(2, 3), block(3, 1), block(4, 2)]
    answers = run([*build, merge(1, 2), merge(1, 4), merge(2, 1)])[len(build):]
    assert answers == [error("cycle"), error("cycle"), OK]


@no_part_of_itself.case("merge")
def a_merge_makes_no_item_a_part_of_itself(run):
    build = [CREATE, {**CREATE, "parent": 1}, {**CREATE, "parent": 2}]
    answers = run([*build, merge(1, 2), merge(1, 3), merge(3, 1)])[len(build):]
    assert answers == [error("cycle"), error("cycle"), OK]


@open_parts.case("merge")
def the_merged_item_leaves_its_open_parts_behind(run):
    answers = run([CREATE, CREATE, {**CREATE, "parent": 1}, merge(1, 2), {"do": "close", "item": 2}])
    assert answers[-2:] == [OK, error("open_parts")]


@archived_frozen.case("merge")
def a_merge_that_reaches_an_archived_item_is_refused(run):
    closed = [{"do": "close", "item": 3}, archive(3)]
    one, reopen_one = {"do": "close", "item": 1}, REOPEN
    for build in ([set_parent(3, 1), *closed], [block(3, 1), one, *closed, reopen_one]):
        answers = run([CREATE, CREATE, CREATE, *build, merge(1, 2), shown(1)])
        assert answers[-2] == error("archived")
        assert answers[-1]["state"] == "open"
    answers = run([CREATE, CREATE, CREATE, set_parent(3, 1), *closed, block(2, 1), merge(1, 2)])
    assert answers[-1] == error("archived")
    assert run([CREATE, CREATE, CLOSE, archive(), merge(2, 1)])[-1] == error("archived")


@done_hours.case("merge")
def the_hours_of_a_merged_item_no_longer_count(run):
    build = [CREATE, CREATE, ANN, ASSIGN, estimate(3), estimate(1, 2)]
    assert run([*build, merge(1, 2), LOAD])[-1] == load(0, 0, 0)


for rule, reason in (
        (label_form, "it carries no label"), (first, "it does not only read"),
        (set_before, "its name does not begin with set_"), (percentages, "its answer has no percentage"),
        (item_lists, "its answer has no list of items"),
        (newest_first, "its answer has no list of things that happened"),
        (done_has_done_parts, "only an item that is not done gets parts, and it makes no item less done"),
        (archived_hidden, "its answer has no list, count or sum of items"),
        (work_limit, "it starts and assigns nothing; the only state it changes to is `done`")):
    rule.exempt_command("merge", reason)


def on(item, answer):
    return {**answer, "item": item}


@show_every_field.case("bulk")
def what_bulk_changes_is_shown(run):
    answers = run([CREATE, CREATE, bulk([2, 1], "add_label", label="door"), SHOW, shown(2)])
    assert [answers[3]["labels"], answers[4]["labels"]] == [["door"], ["door"]]


@unknown_item.case("bulk")
def a_missing_item_in_bulk_is_refused(run):
    asks = [bulk([1, number], "start") for number in (0, -1, 2)]
    assert run([CREATE, *asks])[1:] == [on(number, error("unknown_item")) for number in (0, -1, 2)]


@unknown_user.case("bulk")
def a_missing_user_in_or_for_bulk_is_refused(run):
    asks = [bulk([1], "assign", user="bob"), by("bob", bulk([1], "start"))]
    assert run([CREATE, *asks])[1:] == [on(1, error("unknown_user")), error("unknown_user")]


@label_form.case("bulk", "add_label", "remove_label")
def a_label_in_bulk_is_trimmed_lowered_and_not_empty(run):
    asks = [bulk([1], "add_label", label=" OutSide "), SHOW, bulk([1], "remove_label", label="OUTSIDE\t"), SHOW,
            bulk([1], "add_label", label=" ")]
    answers = run([CREATE, *asks])
    assert [answers[2]["labels"], answers[4]["labels"]] == [["outside"], []]
    assert answers[5] == on(1, error("bad_value"))


@journaled.case("bulk")
def a_bulk_is_journaled_as_one_command(run):
    same_twice = bulk([1, 1], "set_priority", priority=1)
    there_and_back = bulk([1, 2, 1], "set_priority", priority=2)
    answers = run([CREATE, CREATE, same_twice, JOURNAL, bulk([1], "set_priority", priority=3), JOURNAL,
                   there_and_back, {**JOURNAL, "item": 2}])
    assert answers[3]["entries"] == [entry("priority", 3, 1)]
    assert answers[5]["entries"] == [entry("priority", 1, 3), entry("priority", 3, 1)]
    assert answers[7]["entries"] == [entry("priority", 3, 2)]
    # Item 1 is opened by the reopened part and closed again within one command, so only the part keeps an entry.
    build = [CREATE, {**CREATE, "parent": 1}, {"do": "close", "item": 2}, CLOSE]
    answers = run([*build, bulk([2, 2], "set_estimate", hours=0), JOURNAL])
    assert answers[-1]["entries"] == [entry("state", "open", "done")]


@journal_by.case("bulk")
def a_bulk_names_its_giver(run):
    inside = by("eve", {"do": "start"})
    answers = run([ANN, CREATE, by("ann", {"do": "bulk", "items": [1], "change": inside}), JOURNAL])
    assert answers[-1]["entries"] == [entry("state", "open", "doing", "ann")]


@done_gets_no_blocker.case("bulk")
def bulk_gives_a_done_item_no_blocker(run):
    answers = run([CREATE, CREATE, CREATE, {"do": "close", "item": 2}, bulk([1, 2], "block", blocker=3), SHOW])
    assert answers[4] == on(2, error("wrong_state"))
    assert answers[5]["blocked_by"] == []


@blocked.case("bulk")
def bulk_starts_but_does_not_close_a_waiting_item(run):
    answers = run([CREATE, CREATE, block(2, 1), bulk([1, 2], "start"), bulk([2, 1], "close"), shown(2),
                   bulk([1, 2], "close")])
    assert [answers[3], answers[4], answers[5]["state"]] == [OK, on(2, error("blocked")), "doing"]
    assert answers[6] == OK


@no_cycles.case("bulk")
def bulk_makes_no_item_wait_for_itself(run):
    answers = run([CREATE, CREATE, bulk([1, 2], "block", blocker=2), SHOW])
    assert [answers[2], answers[3]["blocked_by"]] == [on(2, error("cycle")), []]


@no_part_of_itself.case("bulk")
def bulk_makes_no_item_a_part_of_itself(run):
    answers = run([CREATE, CREATE, bulk([1, 2], "set_parent", parent=2), SHOW])
    assert [answers[2], answers[3]["parent"]] == [on(2, error("cycle")), None]


@open_parts.case("bulk")
def bulk_closes_an_item_only_after_its_parts(run):
    build = [CREATE, {**CREATE, "parent": 1}]
    answers = run([*build, bulk([1, 2], "close"), shown(2), bulk([2, 1], "close")])
    assert [answers[2], answers[3]["state"], answers[4]] == [on(1, error("open_parts")), "open", OK]


@done_has_done_parts.case("bulk")
def a_part_reopened_in_bulk_opens_all_above(run):
    build = [CREATE, {**CREATE, "parent": 1}, {"do": "close", "item": 2}, CLOSE]
    assert states(run([*build, bulk([2], "reopen"), SHOW, shown(2)])[-2:]) == ["open", "open"]


@archived_frozen.case("bulk", "unarchive")
def bulk_reaches_archived_items_only_as_its_command_may(run):
    build = [CREATE, CREATE, {"do": "close", "item": 1}, {"do": "close", "item": 2}, archive(2)]
    answers = run([*build, bulk([1, 2], "reopen"), SHOW, bulk([2], "unarchive"), shown(2)])[len(build):]
    assert [answers[0], answers[1]["state"]] == [on(2, error("archived")), "done"]
    assert [answers[2], answers[3]["archived"]] == [OK, False]


@protected.case("bulk")
def only_members_give_bulk(run):
    on_it = by("ann", protect(True))
    ask = bulk([1], "set_priority", priority=1)
    answers = after_world(run, [on_it, ask, by("bob", ask), by("eve", bulk([9], "create")),
                                {**ask, "change": by("ann", ask["change"])}, by("ann", ask)])[1:]
    assert answers == [*[error("not_allowed")] * 4, OK]


@work_limit.case("bulk")
def bulk_starts_no_item_beyond_the_limit(run):
    build = [ANN, CREATE, CREATE, bulk([1, 2], "assign", user="ann"), set_limit("ann", 1)]
    answers = run([*build, bulk([1, 2], "start"), SHOW])
    assert [answers[5], answers[6]["state"]] == [on(2, error("too_much_work")), "open"]


for rule, reason in (
        (first, "it does not only read"), (set_before, "its name does not begin with set_"),
        (percentages, "its answer has no percentage"), (item_lists, "its answer has no list of items"),
        (newest_first, "its answer has no list of things that happened"),
        (archived_hidden, "its answer has no list, count or sum of items"),
        (done_hours, "it sums no hours and has no limit on them")):
    rule.exempt_command("bulk", reason)


def estimated(*hours):
    """A sprint `may` with room for 10 hours and one item for each number of hours, not yet planned."""
    return [add_sprint("may", 10), *[CREATE for _ in hours],
            *[estimate(value, number) for number, value in enumerate(hours, 1)]]


def overview(items, hours, progress):
    return {"items": items, "hours": hours, "progress": progress}


def of_sprint(answer):
    return overview(found(answer), answer["hours"], answer["progress"])


sprints = statement(
    "add_sprint",
    "A sprint is a period of work with room for so many hours; there are none at the start. `add_sprint` with "
    "`sprint`, its name, and `capacity`, those hours, adds one and answers only `ok`. The name is bound by "
    "`own_names` (trimmed; empty or longer than 12 characters is `bad_value`) and is otherwise kept as written: "
    "`May` and `may` are two sprints. Sprint names and user names are apart. `capacity` is a whole number of at "
    "least 0, with no upper limit; 2.0 counts as 2; anything else is `bad_value`. A name (compared after trimming) "
    "that a sprint already has is refused with `exists`, and the sprint keeps its capacity.",
)


@sprints.case()
def a_name_is_taken_only_once(run):
    asks = [add_sprint(name, 1) for name in ("may", " may\n", "May")]
    assert run(asks) == [OK, error("exists"), OK]


@sprints.case()
def the_capacity_is_a_whole_number_of_at_least_0(run):
    bad = [add_sprint("may", value) for value in (-1, 1.5, "2", True, None)]
    answers = run([*bad, add_sprint("may", 0), add_sprint("june", 2.0), add_sprint("july", 10**6)])
    assert answers == [*[error("bad_value")] * 5, *[OK] * 3]


planning = statement(
    "plan",
    "An item has the field `sprint`, the name of a sprint or `null` for none; a new item has `null`. `plan` with "
    "`item` and `sprint` sets it, in any state, replacing the sprint there was, and answers only `ok`; `null` sets "
    "none. Setting the sprint the item has is accepted and changes nothing, unless that sprint is closed (see "
    "`unknown_sprint`). `list` and `search` do not show it.",
)


@planning.case()
def items_are_planned_moved_and_taken_out(run):
    answers = run([CREATE, add_sprint("may", 0), add_sprint("june", 0), SHOW, plan(1), plan(1), SHOW,
                   plan(1, "june"), SHOW, sprint(), plan(1, None), SHOW])
    assert [answers[i]["sprint"] for i in (3, 6, 8, 11)] == [None, "may", "june", None]
    assert found(answers[9]) == []


@planning.case()
def a_done_item_can_be_planned(run):
    assert run([CREATE, add_sprint("may", 0), CLOSE, plan(1)])[-1] == OK


sprint_view = statement(
    "sprint",
    "`sprint` with `sprint`, the name of a sprint, closed or not, changes nothing and answers with `items`, the list (as "
    "`item_lists` says) of the items in the sprint that are not archived; `hours`, the sum of the estimates of those "
    "items that are not done (see `done_hours_count_nowhere`); and `progress`, the percentage (see `percentages`) "
    "of the number of those items that is `done`, so 100 for a sprint without items. `first` cuts `items` only.",
)


@sprint_view.case()
def items_hours_and_progress_of_one_sprint(run):
    build = [*estimated(1, 2, 3, 4), plan(1), plan(2), plan(3), {"do": "close", "item": 2}, START]
    answers = run([*build, sprint(), {**sprint(), "first": 1}])
    assert of_sprint(answers[-2]) == overview([1, 2, 3], 4, 33)
    assert answers[-1] == {**answers[-2], "items": answers[-2]["items"][:1]}


unknown_sprint = standing(
    "unknown_sprint",
    "A command that names a sprint that does not exist is refused with `unknown_sprint`, also in commands added "
    "later (`add_sprint` names the sprint it is about to add). A closed sprint (see `close_sprint`) is in the same "
    "way an unknown one for every command, also those added later, in whatever field the command names it, also "
    "when it would change nothing; the only exceptions are `sprint`, which still answers it, and `add_sprint`, for "
    "which its name stays taken (`exists`). The name must be exactly the one kept: it is not "
    "trimmed and its case counts. `null` names no sprint. In `error_order` it comes directly after `unknown_user`.",
)


@unknown_sprint.case("plan", "sprint")
def only_the_kept_name_is_a_sprint(run):
    names = ("june", "May", " may", "")
    asks = [*[plan(1, name) for name in names], *[sprint(name) for name in names]]
    answers = run([CREATE, add_sprint("may", 1), *asks, SHOW])
    assert answers[2:-1] == [error("unknown_sprint")] * 8
    assert answers[-1]["sprint"] is None


sprint_full = standing(
    "sprint_full",
    "No command, also none added later, may raise the sum of the estimates in a sprint (of its items that are not "
    "done, see `done_hours_count_nowhere`) when that sum is then above the capacity: `sprint_full`, which comes "
    "directly after `too_much_work`. A command that does not raise the sum is not refused for this, also while the "
    "sum is above the capacity; reaching the capacity exactly is allowed. What follows from a command counts with "
    "it (see `done_has_done_parts`). In `bulk` each single command is checked.",
)


@sprint_full.case("plan")
def no_item_is_planned_beyond_the_capacity(run):
    answers = run([*estimated(6, 4, 1), plan(1), plan(2), plan(3), shown(3), {**JOURNAL, "item": 3}])[-5:]
    assert answers[:3] == [OK, OK, error("sprint_full")]
    assert answers[3]["sprint"] is None
    assert answers[4]["entries"] == [entry("estimate", 0, 1)]


@sprint_full.case("set_estimate", "plan")
def at_the_capacity_only_a_raise_is_refused(run):
    build = [*estimated(5, 5), plan(1), plan(2)]
    asks = [estimate(6), estimate(5), estimate(2), estimate(5), plan(1), plan(1, None), plan(1)]
    assert [a["ok"] for a in run([*build, *asks])[len(build):]] == [False, True, True, True, True, True, True]


@sprint_full.case("reopen", "close")
def a_reopened_item_needs_room(run):
    build = [*estimated(6, 6), plan(1), CLOSE, plan(2), plan(1)]
    answers = run([*build, REOPEN, SHOW, {"do": "close", "item": 2}, REOPEN])[len(build):]
    assert [answers[0], answers[1]["state"], answers[3]] == [error("sprint_full"), "done", OK]


@sprint_full.case("create", "set_parent")
def opening_a_done_item_above_needs_room(run):
    build = [add_sprint("may", 0), CREATE, estimate(1), CLOSE, plan(1), CREATE]
    answers = run([*build, {**CREATE, "parent": 1}, set_parent(2, 1), SHOW, CREATE])[len(build):]
    assert answers[:2] == [error("sprint_full")] * 2
    assert [answers[2]["state"], answers[3]["item"]] == ["done", 3]


@sprint_full.case("bulk")
def bulk_is_checked_item_by_item(run):
    build = [*estimated(2, 8), plan(1), plan(2)]
    answers = run([*build, bulk([1, 2], "set_estimate", hours=5), bulk([2, 1], "set_estimate", hours=5)])
    assert answers[-2:] == [{**error("sprint_full"), "item": 1}, OK]


@unknown_sprint.case("bulk", "plan")
def a_missing_sprint_in_bulk_is_refused(run):
    answers = run([CREATE, bulk([1], "plan", sprint="june")])
    assert answers[-1] == {**error("unknown_sprint"), "item": 1}


@show_every_field.case("plan")
def the_sprint_is_shown(run):
    assert run([CREATE, add_sprint("may", 1), plan(1), SHOW])[-1]["sprint"] == "may"


@unknown_item.case("plan")
def planning_a_missing_item_is_refused(run):
    asks = [plan(number) for number in (0, -1, 2)]
    assert run([CREATE, add_sprint("may", 1), *asks])[2:] == [error("unknown_item")] * 3


@journaled.case("plan")
def a_change_of_sprint_is_an_entry(run):
    answers = run([CREATE, add_sprint("may", 0), plan(1), plan(1), JOURNAL])
    assert answers[-1]["entries"] == [entry("sprint", None, "may")]


@journal_by.case("plan")
def planning_names_its_giver(run):
    answers = run([ANN, CREATE, add_sprint("may", 0), by("ann", plan(1)), JOURNAL])
    assert answers[-1]["entries"] == [entry("sprint", None, "may", "ann")]


@archived_frozen.case("plan")
def an_archived_item_is_not_planned(run):
    answers = run([CREATE, add_sprint("may", 0), CLOSE, archive(), plan(1), plan(1, None)])
    assert answers[-2:] == [error("archived")] * 2


@archived_hidden.case("sprint")
def archived_items_are_not_in_a_sprint(run):
    build = [*estimated(1, 1), plan(1), plan(2), CLOSE, archive()]
    assert of_sprint(run([*build, sprint()])[-1]) == overview([2], 1, 0)


@done_hours.case("sprint", "plan")
def done_hours_count_in_no_sprint(run):
    build = [*estimated(10, 7), CLOSE, plan(2)]
    answers = run([*build, plan(1), sprint()])
    assert answers[-2] == OK
    assert of_sprint(answers[-1]) == overview([1, 2], 7, 50)


@percentages.case("sprint")
def the_progress_is_rounded_down(run):
    build = [*estimated(0, 0, 0), plan(1), plan(2), plan(3), CLOSE, {"do": "close", "item": 2}]
    assert run([*build, sprint()])[-1]["progress"] == 66


@item_lists.case("sprint")
def a_sprint_is_sorted_by_priority_then_number(run):
    urgent = {"do": "set_priority", "item": 3, "priority": 5}
    build = [*estimated(0, 0, 0), plan(1), plan(2), plan(3), urgent]
    answers = run([*build, sprint(), {**sprint(), "first": 2}, LIST])
    assert answers[-3]["items"] == answers[-1]["items"]
    assert answers[-2]["items"] == answers[-1]["items"][:2]
    assert [i["item"] for i in answers[-3]["items"]] == [3, 1, 2]


@first.case("sprint")
def a_bad_first_for_a_sprint_is_refused(run):
    asks = [{**sprint(), "first": value} for value in (0, -1, 1.5, "2", True, None)]
    assert run([add_sprint("may", 0), *asks])[1:] == [error("bad_value")] * 6


closing = statement(
    "close_sprint",
    "`close_sprint` with `sprint`, the name of a sprint, and `into`, the name of another sprint or `null`, closes "
    "`sprint` and answers only `ok`. Every item of `sprint` that is not done gets `into` as its sprint (`null`: none); "
    "its done items, also the archived ones, keep `sprint`. Items of other sprints stay as they are. When `sprint` "
    "and `into` are equal (also both `null`), the command is refused with `bad_value`, whether such a sprint exists "
    "or not. `sprint` must name a sprint that is not closed (`null` is none: `unknown_sprint`), and so must `into` "
    "unless it is `null`. A closed sprint stays closed for good; see `unknown_sprint` for what it is to commands. "
    "Its name stays taken, and items keep showing it in `show`. It keeps its capacity: an item of it that is no "
    "longer done stays in it, its hours count there again, and `sprint_full` binds that as for any sprint. The items "
    "moved into `into` are bound by `sprint_full` too: when they do not fit, nothing is closed or moved.",
)


@closing.case()
def only_items_that_are_not_done_move(run):
    build = [*estimated(1, 2, 3, 4), add_sprint("june", 10), plan(1), plan(2), plan(3), plan(4, "june"), START,
             {"do": "close", "item": 3}]
    answers = run([*build, close_sprint("may", "june"), shown(1), shown(2), shown(3), shown(4), sprint(),
                   sprint("june")])[len(build):]
    assert answers[0] == OK
    assert [answer["sprint"] for answer in answers[1:5]] == ["june", "june", "may", "june"]
    assert of_sprint(answers[5]) == overview([3], 0, 100)
    assert of_sprint(answers[6]) == overview([1, 2, 4], 7, 0)


@closing.case()
def into_null_takes_them_out_of_every_sprint(run):
    answers = run([CREATE, add_sprint("may", 0), plan(1), close_sprint(), SHOW])
    assert [answers[3], answers[4]["sprint"]] == [OK, None]


@closing.case()
def the_same_sprint_twice_is_a_bad_value(run):
    asks = [close_sprint(name, name) for name in ("may", "no", None)]
    assert run([add_sprint("may", 0), *asks])[1:] == [error("bad_value")] * 3


@closing.case()
def a_reopened_item_of_a_closed_sprint_stays_there_within_its_capacity(run):
    build = [*estimated(6), plan(1), CLOSE, close_sprint()]
    answers = run([*build, REOPEN, sprint(), CLOSE, estimate(11), REOPEN, SHOW])[len(build):]
    assert answers[0] == OK
    assert of_sprint(answers[1]) == overview([1], 6, 0)
    assert answers[4] == error("sprint_full")
    assert [answers[5]["state"], answers[5]["sprint"]] == ["done", "may"]


@unknown_sprint.case("close_sprint", "plan", "add_sprint", "sprint", "bulk")
def a_closed_sprint_is_unknown_to_all_but_sprint(run):
    build = [CREATE, add_sprint("may", 0), add_sprint("june", 0), plan(1), CLOSE, close_sprint()]
    asks = [plan(1), close_sprint(), close_sprint("may", "june"), close_sprint("june", "may"), bulk([1], "plan", sprint="may")]
    answers = run([*build, *asks, add_sprint("may", 0), sprint(), plan(1, None)])[len(build):]
    assert answers[:4] == [error("unknown_sprint")] * 4
    assert answers[4] == {**error("unknown_sprint"), "item": 1}
    assert answers[5] == error("exists")
    assert answers[6]["ok"] and answers[7] == OK


@unknown_sprint.case("close_sprint")
def closing_names_sprints_that_exist(run):
    asks = [close_sprint("june"), close_sprint("may", "june"), close_sprint(None, "may"), close_sprint("May")]
    assert run([add_sprint("may", 0), *asks, close_sprint()])[1:] == [*[error("unknown_sprint")] * 4, OK]


@sprint_full.case("close_sprint")
def the_moved_items_need_room(run):
    build = [*estimated(4, 4), add_sprint("june", 5), plan(1), plan(2)]
    answers = run([*build, close_sprint("may", "june"), SHOW, plan(1), estimate(1), close_sprint("may", "june")])
    answers = answers[len(build):]
    assert answers[0] == error("sprint_full")
    assert answers[1]["sprint"] == "may"
    assert [answer["ok"] for answer in answers[2:]] == [True] * 3


@done_hours.case("close_sprint")
def done_items_need_no_room_in_the_next_sprint(run):
    build = [*estimated(9, 1), add_sprint("june", 1), plan(1), plan(2), CLOSE]
    assert run([*build, close_sprint("may", "june")])[-1] == OK


@journaled.case("close_sprint")
def every_moved_item_gets_an_entry(run):
    build = [CREATE, CREATE, add_sprint("may", 0), add_sprint("june", 0), plan(1), plan(2), {"do": "close", "item": 2}]
    answers = run([*build, close_sprint("may", "june"), JOURNAL, {**JOURNAL, "item": 2}])
    assert answers[-2]["entries"][0] == entry("sprint", "may", "june")
    assert answers[-1]["entries"][0] == entry("state", "open", "done")


@journal_by.case("close_sprint")
def closing_a_sprint_names_its_giver(run):
    answers = run([ANN, CREATE, add_sprint("may", 0), plan(1), by("ann", close_sprint()), JOURNAL])
    assert answers[-1]["entries"][0] == entry("sprint", "may", None, "ann")


@archived_frozen.case("close_sprint")
def archived_items_stay_in_the_closed_sprint(run):
    build = [CREATE, add_sprint("may", 0), plan(1), CLOSE, archive()]
    answers = run([*build, close_sprint(), SHOW])
    assert [answers[-2], answers[-1]["sprint"]] == [OK, "may"]


for rule, reason in (
        (label_form, "it carries no label"), (first, "it does not only read"),
        (show_every_field, "it adds no field"), (unknown_item, "it names no item"),
        (set_before, "its name does not begin with set_"), (percentages, "its answer has no percentage"),
        (item_lists, "its answer has no list of items"), (newest_first, "its answer has no list of things that happened"),
        (done_gets_no_blocker, "it gives no item a blocker"), (blocked, "it changes no state"),
        (no_cycles, "it makes no item wait for another"), (no_part_of_itself, "it makes no item a part of another"),
        (open_parts, "it changes no state"), (done_has_done_parts, "it changes no state or parent"),
        (archived_hidden, "its answer has no list, count or sum of items"),
        (work_limit, "it changes no state or assignee")):
    rule.exempt_command("close_sprint", reason)

for rule, reasons in (
        (label_form, ("it carries no label",) * 3),
        (first, ("it does not only read", "it does not only read", None)),
        (show_every_field, ("it changes no item", None, "it only reads")),
        (unknown_item, ("it names no item", None, "it names no item")),
        (set_before, ("its name does not begin with set_",) * 3),
        (percentages, ("its answer has no percentage", "its answer has no percentage", None)),
        (item_lists, ("its answer has no list of items", "its answer has no list of items", None)),
        (journaled, ("it changes no field of an item", None, "it changes nothing")),
        (newest_first, ("its answer has no list of things that happened",) * 3),
        (done_gets_no_blocker, ("it gives no item a blocker",) * 3),
        (blocked, ("it changes no state",) * 3),
        (no_cycles, ("it makes no item wait for another",) * 3),
        (no_part_of_itself, ("it makes no item a part of another",) * 3),
        (open_parts, ("it changes no state",) * 3),
        (done_has_done_parts, ("it changes no item", "it changes no state or parent", "it changes nothing")),
        (archived_hidden, ("its answer has no list, count or sum of items",) * 2 + (None,)),
        (archived_frozen, ("it names no item and changes none", None, "it names no item and changes none")),
        (done_hours, ("a new sprint has no items", None, None)),
        (journal_by, ("it changes no item", None, "it only reads")),
        (work_limit, ("it changes no item", "it changes no state or assignee", "it only reads")),
        (unknown_sprint, (None, None, None)),
        (sprint_full, ("a new sprint has no items", None, "it only reads"))):
    for name, reason in zip(("add_sprint", "plan", "sprint"), reasons):
        if reason:
            rule.exempt_command(name, reason)

for name, reason in (
        ("add_sprint", "it adds the sprint it names"), ("show", "it names no sprint"), ("start", "it names no sprint"),
        ("close", "it names no sprint"), ("reopen", "it names no sprint"), ("list", "it names no sprint"),
        ("set_priority", "it names no sprint"), ("journal", "it names no sprint"), ("edit", "it names no sprint"),
        ("add_label", "it names no sprint"), ("remove_label", "it names no sprint"), ("block", "it names no sprint"),
        ("unblock", "it names no sprint"), ("add_user", "it names no sprint"), ("assign", "it names no sprint"),
        ("set_parent", "it names no sprint"), ("search", "it names no sprint"), ("archive", "it names no sprint"),
        ("unarchive", "it names no sprint"), ("set_estimate", "it names no sprint"), ("load", "it names no sprint"),
        ("set_role", "it names no sprint"), ("protect", "it names no sprint"), ("set_limit", "it names no sprint"),
        ("merge", "it names no sprint"), ("create", "it names no sprint")):
    unknown_sprint.exempt_command(name, reason)
for name, reason in (
        ("show", "it only reads"), ("list", "it only reads"), ("journal", "it only reads"),
        ("search", "it only reads"), ("load", "it only reads"), ("edit", "it changes no hours, state or sprint"),
        ("set_priority", "it changes no hours, state or sprint"), ("add_label", "it changes no hours, state or sprint"),
        ("remove_label", "it changes no hours, state or sprint"), ("block", "it changes no hours, state or sprint"),
        ("unblock", "it changes no hours, state or sprint"), ("add_user", "it changes no item"),
        ("set_role", "it changes no item"), ("protect", "it changes no item"), ("set_limit", "it changes no item"),
        ("archive", "it takes only a done item and leaves it done"),
        ("unarchive", "an archived item is done, so it comes back done"),
        ("merge", "it moves no item into a sprint and makes no item less done"),
        ("start", "an item that is not done counts already"), ("assign", "it changes no hours, state or sprint")):
    sprint_full.exempt_command(name, reason)


@protected.case("watch", "unwatch", "bulk")
def guests_may_watch_and_unwatch(run):
    asks = [by("bob", watch(1, "bob")), by("bob", watch(1, "ann")), by("bob", unwatch(1, "ann")), watch(), by("eve", unwatch()),
            by("bob", bulk([1], "watch", user="bob"))]
    answers = after_world(run, [by("ann", protect(True)), *asks])[1:]
    assert answers == [OK, OK, OK, *[error("not_allowed")] * 3]


watching = statement(
    "watch",
    "`watch` with `item` and `user` makes the user watch the item, `unwatch` with the same fields ends that; both "
    "answer only `ok`. At the start nobody watches anything, and nothing but these two commands (also given by "
    "`bulk`) starts or ends watching, except that `remove_user` ends all watching of that user: not creating, assigning, parts or `merge`. Watching an item the user watches, "
    "and unwatching one they do not, is accepted and changes nothing. Any user can be named, whoever gives the "
    "command, and the item may be in any state but archived (see `archived_frozen`). Watching is no field of the "
    "item: `show` does not give it and it writes nothing into the journal. A watch of an item that is later "
    "archived is kept.",
)


@watching.case()
def watching_twice_is_watching_once(run):
    commands = [ANN, CREATE, watch(), watch(), START, inbox(), unwatch(), unwatch(), CLOSE, inbox()]
    answers = run(commands)
    assert answers[2:4] == answers[6:8] == [OK, OK]
    assert answers[5] == answers[-1] == {"ok": True, "notices": [{"item": 1, "field": "state"}]}


@watching.case()
def watching_shows_in_neither_item_nor_journal(run):
    answers = run([ANN, CREATE, SHOW, watch(), SHOW, JOURNAL])
    assert answers[4] == answers[2]
    assert answers[-1] == {"ok": True, "entries": []}


inbox_of = statement(
    "inbox",
    "`inbox` with `user` changes nothing and answers with `notices`, a list of objects with exactly `item`, the "
    "number of an item, and `field` (see `notified`). The notices of the latest command come first (see "
    "`newest_first`). Within one command they stand in the order of the item numbers, and those of one item in the "
    "order of its journal entries (by field name). Notices stay: reading does not remove them, nor does `unwatch`; "
    "only `remove_user` drops those of the removed user. "
    "Notices of an item that is archived are left out as long as it is (see `archived_hidden`). Any user's inbox "
    "can be asked for.",
)


@inbox_of.case()
def one_command_lists_items_by_number_and_fields_by_name(run):
    commands = [ANN, CREATE, CREATE, CREATE, CREATE, block(1, 3), block(2, 3), watch(2), watch(1), watch(3),
                {"do": "merge", "item": 3, "into": 4}, inbox(), inbox()]
    answers = run(commands)
    expected = [{"item": 1, "field": "blocked_by"}, {"item": 2, "field": "blocked_by"}, {"item": 3, "field": "state"}]
    assert answers[-1] == answers[-2] == {"ok": True, "notices": expected}


@inbox_of.case()
def a_bulk_is_one_command_in_the_order_of_numbers(run):
    commands = [ANN, CREATE, CREATE, watch(1), watch(2), bulk([2, 1], "start"), inbox()]
    assert [notice["item"] for notice in run(commands)[-1]["notices"]] == [1, 2]


notified = standing(
    "notified",
    "Every entry written into the journal of an item, whatever command caused it, also commands added later and "
    "changes that follow from a command, gives one notice with the number of the item and the `field` of the entry "
    "to every user who is watching that item when the command is done, except the user named by its `by`. "
    "Entries written before the user watched or after they unwatched give none, and a refused command gives none.",
)


@notified.case(*CHANGING)
def every_entry_is_told_to_the_watcher(run):
    journals = [JOURNAL, {**JOURNAL, "item": 2}]
    steps = [command for change in CHANGES for command in (change, *journals)]
    answers = after_world(run, [watch(1, "bob"), watch(2, "bob"), *journals, *steps, inbox("bob")])
    seen, expected = [answer["entries"] for answer in answers[2:4]], []
    for start in range(4, len(answers) - 1, 3):
        new = []
        for number, answer in enumerate(answers[start + 1:start + 3]):
            added = answer["entries"][:len(answer["entries"]) - len(seen[number])]
            seen[number] = answer["entries"]
            new += [{"item": number + 1, "field": entry["field"]} for entry in added]
        expected = new + expected
    assert expected and answers[-1]["notices"] == expected


@notified.case("close", "reopen", "set_parent")
def the_giver_is_not_told_but_others_are(run):
    commands = [ANN, BOB, CREATE, CREATE, set_parent(2, 1), {"do": "close", "item": 2}, CLOSE, watch(1, "ann"),
                watch(1, "bob"), by("ann", {"do": "reopen", "item": 2}), inbox("ann"), inbox("bob")]
    answers = run(commands)
    assert [answer["notices"] for answer in answers[-2:]] == [[], [{"item": 1, "field": "state"}]]


@notified.case("start")
def refused_commands_and_other_times_give_no_notice(run):
    commands = [ANN, CREATE, START, watch(), START, unwatch(), CLOSE, inbox()]
    assert run(commands)[-1]["notices"] == []


for name in READING:
    notified.exempt_command(name, "it only reads, so it writes no journal entry")


@unknown_user.case("watch", "unwatch", "inbox")
def watchers_must_exist(run):
    asks = [command for user in ("eve", None, "Ann") for command in (watch(1, user), unwatch(1, user), inbox(user))]
    assert after_world(run, asks) == [error("unknown_user")] * len(asks)


@unknown_item.case("watch", "unwatch")
def only_items_that_exist_are_watched(run):
    assert run([ANN, watch(), unwatch()])[1:] == [error("unknown_item")] * 2


unknown_item.exempt_command("inbox", "it names no item")


@first.case("inbox")
def first_cuts_the_inbox(run):
    commands = [ANN, CREATE, watch(), START, CLOSE, inbox(first=1), inbox(first=0)]
    assert run(commands)[-2:] == [{"ok": True, "notices": [{"item": 1, "field": "state"}]}, error("bad_value")]


@newest_first.case("inbox")
def the_inbox_begins_with_the_last_command(run):
    commands = [ANN, CREATE, watch(), START, URGENT, inbox()]
    assert [notice["field"] for notice in run(commands)[-1]["notices"]] == ["priority", "state"]


@archived_hidden.case("inbox")
def notices_of_archived_items_are_hidden(run):
    commands = [ANN, CREATE, CREATE, watch(1), watch(2), CLOSE, {**START, "item": 2}, archive(1), inbox(first=1),
                unarchive(1), inbox()]
    answers = run(commands)
    assert answers[-3]["notices"] == [{"item": 2, "field": "state"}]
    assert [notice["item"] for notice in answers[-1]["notices"]] == [1, 1, 2, 1]


@archived_frozen.case("watch", "unwatch", "bulk")
def archived_items_are_not_watched_or_unwatched(run):
    asks = [watch(3), unwatch(3), bulk([3], "watch", user="ann")]
    assert after_world(run, asks) == [error("archived"), error("archived"), {**error("archived"), "item": 3}]


archived_frozen.exempt_command("inbox", "it names no item and changes none")


@journaled.case("watch", "unwatch")
def watching_is_not_journaled(run):
    assert run([ANN, CREATE, watch(), unwatch(), JOURNAL])[-1]["entries"] == []


journaled.exempt_command("inbox", "it changes nothing")
for name in ("watch", "unwatch", "inbox"):
    for rule, reason in ((label_form, "it carries no label"), (set_before, "its name does not begin with set_"),
                         (percentages, "its answer has no percentage"), (item_lists, "its answer has no list of items"),
                         (show_every_field, "it changes no item"), (done_gets_no_blocker, "it gives no item a blocker"),
                         (blocked, "it changes no state"), (no_cycles, "it makes no item wait for another"),
                         (no_part_of_itself, "it makes no item a part of another"), (open_parts, "it closes no item"),
                         (done_has_done_parts, "it changes no state and no part"),
                         (done_hours, "it sums no hours and has no limit on them"),
                         (journal_by, "it writes no journal entry"), (work_limit, "it starts and assigns nothing"),
                         (unknown_sprint, "it names no sprint"), (sprint_full, "it changes no sprint and no hours")):
        rule.exempt_command(name, reason)
for name in ("watch", "unwatch"):
    first.exempt_command(name, "it does not only read")
    newest_first.exempt_command(name, "its answer has no list of things that happened")
    archived_hidden.exempt_command(name, "its answer has no list, count or sum of items")
