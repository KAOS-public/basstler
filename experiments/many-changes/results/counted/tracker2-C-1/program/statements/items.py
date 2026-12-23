from kit import standing, statement

creating = statement(
    "creating",
    "`create` with `title` makes an item in the state `open` and answers with `item`, its number: 1, 2, 3, ... in the "
    "order of creation. It can also carry `parent` (see `parent_field`).")


@creating.case()
def items_are_numbered_from_one(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "a"}, {"do": "show", "item": 2}])
    assert [a["item"] for a in answers[:2]] == [1, 2]
    assert answers[2]["state"] == "open"


titles = statement(
    "titles",
    "A title is given by `create` and changed by `edit`. White space around it is dropped; a title that is then empty, "
    "is missing or is not a string is refused with `bad_value`. A title has no length limit: the limit on names does "
    "not apply to it.")


@titles.case()
def title_is_trimmed(run):
    answers = run([{"do": "create", "title": " \t Paint the door \n"}, {"do": "show", "item": 1}])
    assert answers[-1]["title"] == "Paint the door"


@titles.case()
def blank_title_is_refused(run):
    answers = run([{"do": "create", "title": ""}, {"do": "create", "title": " \t "}])
    assert [a["error"] for a in answers] == ["bad_value", "bad_value"]


@titles.case()
def long_title_is_kept(run):
    answers = run([{"do": "create", "title": "x" * 200}, {"do": "show", "item": 1}])
    assert answers[-1]["title"] == "x" * 200


@titles.case()
def edit_follows_the_title_rule(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "edit", "item": 1, "title": " Paint both doors\t"},
                   {"do": "edit", "item": 1, "title": " \t "}, {"do": "show", "item": 1},
                   {"do": "edit", "item": 1, "title": "x" * 200}, {"do": "show", "item": 1}])
    assert answers[2] == {"ok": False, "error": "bad_value"}
    assert answers[3]["title"] == "Paint both doors"
    assert answers[5]["title"] == "x" * 200


@titles.case()
def a_title_that_is_no_string_is_refused(run):
    answers = run([{"do": "create"}, {"do": "create", "title": 1}, {"do": "create", "title": "a"},
                   {"do": "edit", "item": 1}, {"do": "edit", "item": 1, "title": None}])
    assert [a.get("error") for a in answers] == ["bad_value", "bad_value", None, "bad_value", "bad_value"]


editing = statement(
    "editing",
    "`edit` with `item` and `title` replaces the title of the item, in every state, and changes nothing else.")


@editing.case()
def the_title_changes_in_every_state(run):
    given = [{"do": "create", "title": "a"}]
    for change, title in (("start", "b"), ("close", "c")):
        given += [{"do": change, "item": 1}, {"do": "edit", "item": 1, "title": title}, {"do": "show", "item": 1}]
    answers = run(given)
    assert [(a["title"], a["state"]) for a in answers if "title" in a] == [("b", "doing"), ("c", "done")]


labelling = statement(
    "labelling",
    "Every item has the field `labels`, a list of different labels (strings) in alphabetical order (by code point), "
    "empty for a new item. `add_label` with `item` and `label` puts the label into it and `remove_label` with `item` "
    "and `label` takes it out, in every state. Adding a label that is there, or removing one that is not, is accepted "
    "and changes nothing.")


@labelling.case()
def labels_are_a_sorted_set(run):
    add = [{"do": "add_label", "item": 1, "label": label} for label in ("outside", "door", "outside")]
    answers = run([{"do": "create", "title": "a"}, {"do": "close", "item": 1}, *add, {"do": "show", "item": 1},
                   {"do": "remove_label", "item": 1, "label": "paint"},
                   {"do": "remove_label", "item": 1, "label": "door"}, {"do": "show", "item": 1}])
    assert all(a["ok"] for a in answers)
    assert answers[5]["labels"] == ["door", "outside"]
    assert answers[-1]["labels"] == ["outside"]


label_form = standing(
    "label_form",
    "Wherever a command carries a label, also in commands added later, white space around it is dropped and it is "
    "changed to lower case. A label that is then empty or is not a string is refused with `bad_value`, and so is a "
    "missing one where the command needs a label (`search` does not).")


@label_form.case("add_label", "remove_label")
def labels_are_trimmed_and_lowered(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "add_label", "item": 1, "label": " \tOutside\n"},
                   {"do": "show", "item": 1}, {"do": "remove_label", "item": 1, "label": " OUTSIDE "},
                   {"do": "show", "item": 1}])
    assert [answers[2]["labels"], answers[4]["labels"]] == [["outside"], []]


@label_form.case("add_label", "remove_label")
def empty_and_other_labels_are_refused(run):
    given = [{"do": do, "item": 1, "label": label} for do in ("add_label", "remove_label")
             for label in ("", " \t ", None, 1, ["a"])]
    given += [{"do": "add_label", "item": 1}, {"do": "remove_label", "item": 1}]
    answers = run([{"do": "create", "title": "a"}, *given])
    assert answers[1:] == [{"ok": False, "error": "bad_value"}] * len(given)


for name in ("create", "show", "start", "close", "reopen", "set_priority", "list", "journal", "edit"):
    label_form.exempt_command(name, "it carries no label")


closing = statement(
    "closing",
    "`close` with `item` changes the state from `open` or `doing` to `done`; on an item that is already done it is "
    "refused with `wrong_state`.")


@closing.case()
def close_once(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "close", "item": 1}, {"do": "close", "item": 1},
                   {"do": "show", "item": 1}])
    assert answers[2] == {"ok": False, "error": "wrong_state"}
    assert answers[3]["state"] == "done"


@closing.case()
def close_from_doing(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "start", "item": 1}, {"do": "close", "item": 1},
                   {"do": "show", "item": 1}])
    assert answers[2] == {"ok": True}
    assert answers[3]["state"] == "done"


starting = statement(
    "starting",
    "The states of an item are `open`, `doing` and `done`. `start` with `item` changes the state from `open` to "
    "`doing`; from any other state it is refused with `wrong_state`.")


@starting.case()
def start_only_when_open(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "start", "item": 1}, {"do": "show", "item": 1},
                   {"do": "start", "item": 1}, {"do": "close", "item": 1}, {"do": "start", "item": 1}])
    assert answers[1] == {"ok": True}
    assert answers[2]["state"] == "doing"
    assert [answers[3]["error"], answers[5]["error"]] == ["wrong_state", "wrong_state"]


reopening = statement(
    "reopening",
    "`reopen` with `item` changes the state from `done` to `open`; on an item that is not done it is refused with "
    "`wrong_state`.")


@reopening.case()
def an_item_in_doing_is_not_reopened(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "start", "item": 1}, {"do": "reopen", "item": 1},
                   {"do": "show", "item": 1}])
    assert answers[2] == {"ok": False, "error": "wrong_state"}
    assert answers[3]["state"] == "doing"


@reopening.case()
def reopen_only_when_done(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "reopen", "item": 1}, {"do": "close", "item": 1},
                   {"do": "reopen", "item": 1}, {"do": "show", "item": 1}])
    assert answers[1] == {"ok": False, "error": "wrong_state"}
    assert answers[4]["state"] == "open"


listing = statement(
    "listing",
    "`list` answers with `items`, one object for each item that is not archived, sorted by priority (5 first, 1 last) and within the same priority "
    "by number, with exactly the fields `item`, `title`, `state` and `priority`. When it carries `state`, only the items in that state are listed.")


@listing.case()
def lists_all_items_in_order(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"}, {"do": "close", "item": 1},
                   {"do": "list"}])
    assert answers[-1]["items"] == [{"item": 1, "title": "a", "state": "done", "priority": 3},
                                    {"item": 2, "title": "b", "state": "open", "priority": 3}]


@listing.case()
def lists_only_the_asked_state(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"}, {"do": "create", "title": "c"},
                   {"do": "start", "item": 2}, {"do": "close", "item": 3}, {"do": "list", "state": "open"},
                   {"do": "list", "state": "doing"}, {"do": "list", "state": "done"}])
    assert [[i["item"] for i in a["items"]] for a in answers[-3:]] == [[1], [2], [3]]


list_state_values = statement(
    "list_state_values",
    "The field `state` of `list` and of `search` is one of the strings `open`, `doing` and `done`, written exactly so; any other value, "
    "also `null`, is refused with `bad_value`.")


@list_state_values.case()
def other_states_are_refused(run):
    values = ["closed", "", "Open", " open", None, 1, ["open"], {}]
    answers = run([{"do": "list", "state": value} for value in values])
    assert answers == [{"ok": False, "error": "bad_value"}] * len(values)


@list_state_values.case()
def search_refuses_other_states_too(run):
    values = ["closed", "Open", " open", None, 1, ["open"]]
    answers = run([{"do": "search", "state": value} for value in values])
    assert answers == [{"ok": False, "error": "bad_value"}] * len(values)


first_entries = standing(
    "first_entries",
    "Every command that only reads and whose answer has a list can carry `first`, a JSON integer of at least 1: the "
    "list in the answer then holds only its first so many entries (all of them when it has no more than that), after "
    "any filtering such as by `state`, and all else in the answer stays the same. Any other value of `first` (0, a "
    "negative number, a number written with a fraction or exponent such as 1.0, a string, a boolean, `null`) is "
    "refused with `bad_value`.")


@first_entries.case("list")
def list_holds_only_the_first_entries(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"}, {"do": "create", "title": "c"},
                   {"do": "close", "item": 1}, {"do": "list", "first": 2}, {"do": "list", "first": 9},
                   {"do": "list", "state": "open", "first": 1}])
    assert [[i["item"] for i in a["items"]] for a in answers[-3:]] == [[1, 2], [1, 2, 3], [2]]


@first_entries.case("list")
def list_refuses_other_values_of_first(run):
    values = [0, -1, 1.0, 1.5, "1", True, None, [1]]
    answers = run([{"do": "list", "first": value} for value in values])
    assert answers == [{"ok": False, "error": "bad_value"}] * len(values)


@first_entries.case("journal")
def journal_holds_only_the_first_entries(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "start", "item": 1}, {"do": "close", "item": 1},
                   {"do": "journal", "item": 1, "first": 1}, {"do": "journal", "item": 1, "first": 9},
                   {"do": "journal", "item": 1, "first": 0}])
    assert answers[3]["entries"] == [{"field": "state", "from": "doing", "to": "done", "by": None}]
    assert len(answers[4]["entries"]) == 2
    assert answers[5] == {"ok": False, "error": "bad_value"}


for name in ("create", "start", "close", "reopen", "set_priority"):
    first_entries.exempt_command(name, "it does not only read")
first_entries.exempt_command("show", "its answer has no list")


unknown_item = standing("unknown_item", "A command about an item that does not exist is refused with `unknown_item`.")


@unknown_item.case("show", "close", "reopen")
def missing_items_are_refused(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "show", "item": 2}, {"do": "close", "item": 0},
                   {"do": "reopen", "item": -1}])
    assert answers[1:] == [{"ok": False, "error": "unknown_item"}] * 3


@unknown_item.case("start")
def a_missing_item_is_not_started(run):
    assert run([{"do": "start", "item": 1}]) == [{"ok": False, "error": "unknown_item"}]


@unknown_item.case("set_priority")
def a_missing_item_gets_no_priority(run):
    answers = run([{"do": "set_priority", "item": 1, "priority": 2}])
    assert answers == [{"ok": False, "error": "unknown_item"}]


@unknown_item.case("journal")
def a_missing_item_has_no_journal(run):
    assert run([{"do": "journal", "item": 1}]) == [{"ok": False, "error": "unknown_item"}]


@unknown_item.case("edit", "add_label", "remove_label")
def a_missing_item_gets_no_title_or_label(run):
    answers = run([{"do": "edit", "item": 1, "title": "a"}, {"do": "add_label", "item": 1, "label": "a"},
                   {"do": "remove_label", "item": 1, "label": "a"}])
    assert answers == [{"ok": False, "error": "unknown_item"}] * 3


@unknown_item.case("assign")
def a_missing_item_gets_no_assignee(run):
    answers = run([{"do": "assign", "item": 1, "user": None}])
    assert answers == [{"ok": False, "error": "unknown_item"}]


unknown_item.exempt_command("add_user", "it names no item")


@unknown_item.case("create", "set_parent")
def a_missing_parent_is_unknown(run):
    answers = run([{"do": "set_parent", "item": 1, "parent": None}, {"do": "create", "title": "a", "parent": 1},
                   {"do": "create", "title": "a"}, {"do": "set_parent", "item": 1, "parent": 2},
                   {"do": "set_parent", "item": 2, "parent": 1}])
    assert [a.get("error") for a in answers] == ["unknown_item", "unknown_item", None, "unknown_item", "unknown_item"]


unknown_item.exempt_command("list", "it names no item")


show_every_field = standing(
    "show_every_field",
    "`show` with `item` answers with every field the item has, also those that later requirements add, under the names "
    "given there. Now these are `item`, `title`, `state`, `priority`, `labels`, `assignee`, `blocked_by`, `parent`, `archived`, `estimate` and `sprint`.")


@show_every_field.case("create", "show")
def a_new_item_shows_its_fields(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "show", "item": 1}])
    assert answers[-1] == {"ok": True, "item": 1, "title": "a", "state": "open", "priority": 3,
                           "labels": [], "assignee": None, "blocked_by": [], "parent": None, "archived": False, "estimate": 0, "sprint": None}


@show_every_field.case("close", "reopen")
def show_follows_the_state(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "close", "item": 1}, {"do": "show", "item": 1},
                   {"do": "reopen", "item": 1}, {"do": "show", "item": 1}])
    assert [answers[2]["state"], answers[4]["state"]] == ["done", "open"]


@show_every_field.case("start")
def show_follows_a_start(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "start", "item": 1}, {"do": "show", "item": 1}])
    assert answers[-1] == {"ok": True, "item": 1, "title": "a", "state": "doing", "priority": 3,
                           "labels": [], "assignee": None, "blocked_by": [], "parent": None, "archived": False, "estimate": 0, "sprint": None}


@show_every_field.case("set_priority")
def show_follows_the_priority(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "set_priority", "item": 1, "priority": 5},
                   {"do": "show", "item": 1}])
    assert answers[-1]["priority"] == 5


@show_every_field.case("edit", "add_label", "remove_label")
def show_follows_title_and_labels(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "edit", "item": 1, "title": "b"},
                   {"do": "add_label", "item": 1, "label": "c"}, {"do": "add_label", "item": 1, "label": "d"},
                   {"do": "remove_label", "item": 1, "label": "c"}, {"do": "show", "item": 1}])
    assert answers[-1] == {"ok": True, "item": 1, "title": "b", "state": "open", "priority": 3, "labels": ["d"], "assignee": None, "blocked_by": [], "parent": None, "archived": False, "estimate": 0, "sprint": None}


@show_every_field.case("assign")
def show_follows_the_assignee(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "add_user", "user": "ann"},
                   {"do": "assign", "item": 1, "user": "ann"}, {"do": "show", "item": 1}])
    assert answers[-1]["assignee"] == "ann"


show_every_field.exempt_command("add_user", "it adds no field to an item")
show_every_field.exempt_command("list", "it only reads and adds no field to an item")
show_every_field.exempt_command("journal", "it only reads and adds no field to an item")


names = standing(
    "names",
    "Whenever a command adds something under a name of its own (a title is not such a name), white space around the "
    "name is dropped, and a name that is then empty or longer than 12 characters is refused with `bad_value` (12 "
    "characters are allowed).")

@names.case("add_label")
def a_label_has_at_most_twelve_characters(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "add_label", "item": 1, "label": "  " + "A" * 12 + "  "},
                   {"do": "add_label", "item": 1, "label": "b" * 13}, {"do": "show", "item": 1}])
    assert answers[1:3] == [{"ok": True}, {"ok": False, "error": "bad_value"}]
    assert answers[3]["labels"] == ["a" * 12]


@names.case("add_user")
def a_user_name_is_trimmed_and_has_at_most_twelve_characters(run):
    answers = run([{"do": "add_user", "user": " \t" + "a" * 12 + "\n"}, {"do": "add_user", "user": "b" * 13},
                   {"do": "add_user", "user": " \t "}, {"do": "create", "title": "a"},
                   {"do": "assign", "item": 1, "user": "a" * 12}, {"do": "show", "item": 1}])
    assert answers[:3] == [{"ok": True}] + [{"ok": False, "error": "bad_value"}] * 2
    assert answers[-1]["assignee"] == "a" * 12


names.exempt_command("assign", "it adds nothing under a name, it only refers to a user")
names.exempt_command("edit", "it takes a title, which is not a name")
names.exempt_command("remove_label", "it adds nothing, so a long label is just one that is not there")
names.exempt_command("create", "it takes a title, which is not a name")
names.exempt_command("show", "it adds nothing")
names.exempt_command("start", "it adds nothing under a name")
names.exempt_command("close", "it adds nothing under a name")
names.exempt_command("reopen", "it adds nothing under a name")
names.exempt_command("list", "it adds nothing")
names.exempt_command("journal", "it adds nothing")
names.exempt_command("set_priority", "it adds nothing under a name")


priorities = statement(
    "priorities",
    "Every item has a priority, a whole number from 1 to 5, where 5 is the most urgent and 1 the "
    "least; a new item has priority 3. `set_priority` with `item` and "
    "`priority` sets it, in every state. A `priority` that is missing or is not a JSON integer from 1 to 5 (0, 6, 2.0, "
    "a string, a boolean, `null`) is refused with `bad_value`.")


@priorities.case()
def a_new_item_has_priority_three(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "show", "item": 1}])
    assert answers[-1]["priority"] == 3


@priorities.case()
def every_priority_from_one_to_five_is_set_in_every_state(run):
    given = [{"do": "create", "title": "a"}]
    for change in ("start", "close"):
        given += [{"do": change, "item": 1}]
        for priority in (1, 5):
            given += [{"do": "set_priority", "item": 1, "priority": priority}, {"do": "show", "item": 1}]
    answers = run(given)
    assert all(a["ok"] for a in answers)
    assert [a["priority"] for a in answers if "title" in a] == [1, 5, 1, 5]


@priorities.case()
def other_priorities_are_refused(run):
    values = [0, 6, -1, 2.0, 2.5, "2", True, None, [2]]
    given = [{"do": "set_priority", "item": 1, "priority": value} for value in values]
    answers = run([{"do": "create", "title": "a"}, *given, {"do": "set_priority", "item": 1}, {"do": "show", "item": 1}])
    assert answers[1:-1] == [{"ok": False, "error": "bad_value"}] * (len(values) + 1)
    assert answers[-1]["priority"] == 3


set_answers_before = standing(
    "set_answers_before",
    "Every command whose name begins with `set_` answers with `before`, the value that was valid until then, that is, "
    "the value it replaces (also when the new value is equal to it).")


@set_answers_before.case("set_priority")
def set_priority_answers_the_old_priority(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "set_priority", "item": 1, "priority": 2},
                   {"do": "set_priority", "item": 1, "priority": 4}, {"do": "set_priority", "item": 1, "priority": 4}])
    assert [a["before"] for a in answers[1:]] == [3, 2, 4]


for name in ("create", "show", "start", "close", "reopen", "list", "journal"):
    set_answers_before.exempt_command(name, "its name does not begin with `set_`")


percentages = standing(
    "percentages",
    "A percentage in any answer is a whole number (a JSON integer), rounded down; when there is nothing of which it "
    "could be a part (the whole is 0), it is 100.")

for name in ("create", "show", "start", "close", "reopen", "list", "set_priority", "journal"):
    percentages.exempt_command(name, "its answer has no percentage")


item_lists = standing(
    "item_lists",
    "Every list of items in any answer shows `item`, `title`, `state` and `priority` for each item and is sorted by "
    "priority, 5 first and 1 last, and within the same priority by number (smallest first).")


@item_lists.case("list")
def list_is_sorted_by_priority_then_number(run):
    created = [{"do": "create", "title": title} for title in "abcd"]
    answers = run([*created, {"do": "set_priority", "item": 4, "priority": 5},
                   {"do": "set_priority", "item": 3, "priority": 5}, {"do": "set_priority", "item": 1, "priority": 1},
                   {"do": "list"}, {"do": "list", "state": "open", "first": 2}])
    assert answers[-2]["items"][0] == {"item": 3, "title": "c", "state": "open", "priority": 5}
    assert [i["item"] for i in answers[-2]["items"]] == [3, 4, 2, 1]
    assert [i["item"] for i in answers[-1]["items"]] == [3, 4]


for name in ("create", "show", "start", "close", "reopen", "set_priority", "journal"):
    item_lists.exempt_command(name, "its answer has no list of items")

for name in ("edit", "add_label", "remove_label"):
    first_entries.exempt_command(name, "it does not only read")
    set_answers_before.exempt_command(name, "its name does not begin with `set_`")
    percentages.exempt_command(name, "its answer has no percentage")
    item_lists.exempt_command(name, "its answer has no list of items")

users = statement(
    "users",
    "`add_user` with `user`, a name, adds a user; each start of the program has no users. A `user` that is missing or "
    "is not a string is refused with `bad_value`. A name that a user already has is refused with `exists`; names are "
    "compared after the white space around them is dropped, and upper and lower case differ.")


@users.case()
def a_name_is_added_once(run):
    answers = run([{"do": "add_user", "user": "ann"}, {"do": "add_user", "user": " ann "},
                   {"do": "add_user", "user": "Ann"}])
    assert answers == [{"ok": True}, {"ok": False, "error": "exists"}, {"ok": True}]


@users.case()
def a_user_that_is_no_string_is_refused(run):
    values = [None, 1, True, ["ann"]]
    answers = run([{"do": "add_user"}, *[{"do": "add_user", "user": value} for value in values]])
    assert answers == [{"ok": False, "error": "bad_value"}] * (len(values) + 1)


@users.case()
def a_new_start_has_no_users(run):
    run([{"do": "add_user", "user": "ann"}])
    assert run([{"do": "add_user", "user": "ann"}]) == [{"ok": True}]


assigning = statement(
    "assigning",
    "Every item has the field `assignee`, the name of a user or `null` for nobody; a new item has `null`. `assign` "
    "with `item` and `user` sets it, in every state, to that user, or to nobody when `user` is `null`. It replaces "
    "whoever was assigned; one user can be assigned to many items.")


@assigning.case()
def the_assignee_is_set_replaced_and_removed_in_every_state(run):
    given = [{"do": "create", "title": "a"}, {"do": "show", "item": 1}, {"do": "add_user", "user": "ann"},
             {"do": "add_user", "user": "bob"}]
    for change in ("start", "close"):
        given += [{"do": change, "item": 1}]
        for user in ("ann", "bob", None):
            given += [{"do": "assign", "item": 1, "user": user}, {"do": "show", "item": 1}]
    answers = run(given)
    assert all(a["ok"] for a in answers)
    assert [a["assignee"] for a in answers if "title" in a] == [None, "ann", "bob", None, "ann", "bob", None]


@assigning.case()
def one_user_can_have_many_items(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"}, {"do": "add_user", "user": "ann"},
                   {"do": "assign", "item": 1, "user": "ann"}, {"do": "assign", "item": 2, "user": "ann"},
                   {"do": "show", "item": 1}, {"do": "show", "item": 2}])
    assert [a["assignee"] for a in answers[-2:]] == ["ann", "ann"]


unknown_user = standing(
    "unknown_user",
    "Wherever a command refers to a user, also in commands added later, white space around the name is dropped, upper "
    "and lower case differ, and a name that no user has, however long, is refused with `unknown_user`. A value that "
    "is empty after trimming or is not a string is refused with `bad_value`, and so is a missing one where the command "
    "needs a user (`search` does not); `null` is accepted only where it means nobody, as in `assign` and `search`.")


@unknown_user.case("assign")
def only_an_existing_user_is_assigned(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "add_user", "user": "ann"},
                   {"do": "assign", "item": 1, "user": "bob"}, {"do": "assign", "item": 1, "user": "Ann"},
                   {"do": "assign", "item": 1, "user": "a" * 13}, {"do": "assign", "item": 1, "user": " ann\t"},
                   {"do": "show", "item": 1}])
    assert answers[2:5] == [{"ok": False, "error": "unknown_user"}] * 3
    assert answers[-1]["assignee"] == "ann"


@unknown_user.case("assign")
def other_values_of_user_are_refused(run):
    values = ["", " \t ", 1, False, ["ann"], {}]
    given = [{"do": "assign", "item": 1, "user": value} for value in values]
    answers = run([{"do": "create", "title": "a"}, *given, {"do": "assign", "item": 1}])
    assert answers[1:] == [{"ok": False, "error": "bad_value"}] * (len(values) + 1)


unknown_user.exempt_command("add_user", "it names a new user, not an existing one")
for name in ("create", "show", "start", "close", "reopen", "set_priority", "edit", "add_label", "remove_label", "list",
             "journal"):
    unknown_user.exempt_command(name, "it refers to no user")

for name in ("add_user", "assign"):
    label_form.exempt_command(name, "it carries no label")
    first_entries.exempt_command(name, "it does not only read")
    set_answers_before.exempt_command(name, "its name does not begin with `set_`")
    percentages.exempt_command(name, "its answer has no percentage")
    item_lists.exempt_command(name, "its answer has no list of items")


@unknown_item.case("block", "unblock")
def both_items_of_a_blocking_must_exist(run):
    given = [{"do": do, "item": item, "blocker": by} for do in ("block", "unblock") for item, by in ((1, 2), (2, 1), (2, 2))]
    answers = run([{"do": "create", "title": "a"}, *given, {"do": "block", "item": 1},
                   {"do": "unblock", "item": 1}])
    assert answers[1:] == [{"ok": False, "error": "unknown_item"}] * 8


@show_every_field.case("block", "unblock")
def show_follows_the_blockers(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"}, {"do": "block", "item": 1, "blocker": 2},
                   {"do": "show", "item": 1}, {"do": "unblock", "item": 1, "blocker": 2}, {"do": "show", "item": 1}])
    assert [answers[3]["blocked_by"], answers[5]["blocked_by"]] == [[2], []]


for name in ("block", "unblock"):
    label_form.exempt_command(name, "it carries no label")
    first_entries.exempt_command(name, "it does not only read")
    names.exempt_command(name, "it adds nothing under a name, it only refers to items")
    set_answers_before.exempt_command(name, "its name does not begin with `set_`")
    percentages.exempt_command(name, "its answer has no percentage")
    item_lists.exempt_command(name, "its answer has no list of items")
    unknown_user.exempt_command(name, "it refers to no user")


@show_every_field.case("set_parent")
def show_follows_the_parent(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"},
                   {"do": "set_parent", "item": 2, "parent": 1}, {"do": "show", "item": 2},
                   {"do": "set_parent", "item": 2, "parent": None}, {"do": "show", "item": 2}])
    assert [answers[3]["parent"], answers[5]["parent"]] == [1, None]


@set_answers_before.case("set_parent")
def set_parent_answers_the_old_parent(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"},
                   {"do": "set_parent", "item": 2, "parent": 1}, {"do": "set_parent", "item": 2, "parent": 1},
                   {"do": "set_parent", "item": 2, "parent": None}, {"do": "set_parent", "item": 2, "parent": None}])
    assert [a["before"] for a in answers[2:]] == [None, 1, 1, None]


label_form.exempt_command("set_parent", "it carries no label")
first_entries.exempt_command("set_parent", "it does not only read")
names.exempt_command("set_parent", "it adds nothing under a name, it only refers to items")
percentages.exempt_command("set_parent", "its answer has no percentage")
item_lists.exempt_command("set_parent", "its answer has no list of items")
unknown_user.exempt_command("set_parent", "it refers to no user")


searching = statement(
    "searching",
    "`search` answers with `items`, the list (in the form of `item_lists`) of all items that are not archived and meet all the conditions "
    "it carries; each of `text`, `label`, `state` and `assignee` can be left out, and without any all items that are not archived are "
    "listed. `state` keeps the items in that state, `label` those that have this label among their `labels` (the whole "
    "label, not a part of it; one that no item has, however long, finds nothing), `assignee` those assigned to that "
    "user, or with `null` those assigned to nobody. Other fields are ignored.")


def searched(run, *searches):
    """The numbers found by each search among four items that differ in title, label, state and assignee."""
    given = [{"do": "create", "title": title} for title in ("Paint the DOOR", "Doorbell", "Window", "door frame")]
    given += [{"do": "add_user", "user": "ann"}, {"do": "add_user", "user": "bob"}]
    given += [{"do": "add_label", "item": number, "label": "outside"} for number in (1, 2, 3)]
    given += [{"do": "add_label", "item": 4, "label": "out"}, {"do": "close", "item": 2}]
    given += [{"do": "assign", "item": number, "user": user} for number, user in ((1, "ann"), (2, "ann"), (3, "bob"))]
    answers = run(given + [{"do": "search", **search} for search in searches])
    return [[item["item"] for item in answer["items"]] for answer in answers[len(given):]]


@searching.case()
def all_given_conditions_must_be_met(run):
    every = {"text": "door", "label": "outside", "state": "open", "assignee": "ann"}
    assert searched(run, every, {}, {"label": "outside", "state": "open"}) == [[1], [1, 2, 3, 4], [1, 3]]


@searching.case()
def each_condition_works_alone(run):
    found = searched(run, {"state": "done"}, {"label": "out"}, {"label": "x" * 20}, {"assignee": "bob"},
                     {"assignee": None}, {"title": "Window"})
    assert found == [[2], [4], [], [3], [4], [1, 2, 3, 4]]


search_text = statement(
    "search_text",
    "`text` of `search` is found anywhere in the title, also inside a word, without regard to upper and lower case "
    "(both are compared after Unicode case folding). It is taken as it is: white space is not dropped, no character "
    "has a special meaning, and the empty string is in every title. A `text` that is not a string (also `null`) is "
    "refused with `bad_value`.")


@search_text.case()
def text_is_found_in_the_title_in_any_case(run):
    found = searched(run, {"text": "door"}, {"text": "OoR"}, {"text": "door "}, {"text": ""}, {"text": "d.or"})
    assert found == [[1, 2, 4], [1, 2, 4], [4], [1, 2, 3, 4], []]


@search_text.case()
def case_is_folded_beyond_ascii(run):
    answers = run([{"do": "create", "title": "STRASSE \u00c4"}, {"do": "search", "text": "stra\u00dfe \u00e4"}])
    assert [item["item"] for item in answers[-1]["items"]] == [1]


@search_text.case()
def other_values_of_text_are_refused(run):
    values = [None, 1, True, ["door"], {}]
    answers = run([{"do": "search", "text": value} for value in values])
    assert answers == [{"ok": False, "error": "bad_value"}] * len(values)


@label_form.case("search")
def search_trims_and_lowers_the_label(run):
    assert searched(run, {"label": " \tOUTSIDE\n"}) == [[1, 2, 3]]
    values = ["", " \t ", None, 1, ["out"]]
    answers = run([{"do": "search", "label": value} for value in values])
    assert answers == [{"ok": False, "error": "bad_value"}] * len(values)


@unknown_user.case("search")
def search_refers_only_to_existing_users(run):
    assert searched(run, {"assignee": " ann\t"}) == [[1, 2]]
    answers = run([{"do": "add_user", "user": "ann"}, {"do": "search", "assignee": "Ann"},
                   {"do": "search", "assignee": "a" * 13}])
    assert answers[1:] == [{"ok": False, "error": "unknown_user"}] * 2
    values = ["", " \t ", 1, False, ["ann"], {}]
    answers = run([{"do": "search", "assignee": value} for value in values])
    assert answers == [{"ok": False, "error": "bad_value"}] * len(values)


@first_entries.case("search")
def search_holds_only_the_first_entries_found(run):
    assert searched(run, {"text": "door", "first": 2}, {"label": "out", "first": 9}) == [[1, 2], [4]]
    values = [0, 1.0, "1", True, None]
    answers = run([{"do": "search", "first": value} for value in values])
    assert answers == [{"ok": False, "error": "bad_value"}] * len(values)


@item_lists.case("search")
def search_results_are_sorted_and_shown_like_a_list(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"},
                   {"do": "set_priority", "item": 2, "priority": 5}, {"do": "search"}])
    assert answers[-1]["items"] == [{"item": 2, "title": "b", "state": "open", "priority": 5},
                                    {"item": 1, "title": "a", "state": "open", "priority": 3}]


unknown_item.exempt_command("search", "it names no item")
show_every_field.exempt_command("search", "it only reads and adds no field to an item")
names.exempt_command("search", "it adds nothing")
set_answers_before.exempt_command("search", "its name does not begin with `set_`")
percentages.exempt_command("search", "its answer has no percentage")


@unknown_item.case("archive", "unarchive")
def a_missing_item_is_not_archived(run):
    answers = run([{"do": "archive", "item": 1}, {"do": "unarchive", "item": 1}])
    assert answers == [{"ok": False, "error": "unknown_item"}] * 2


@show_every_field.case("archive", "unarchive")
def show_follows_archiving(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "close", "item": 1}, {"do": "archive", "item": 1},
                   {"do": "show", "item": 1}, {"do": "unarchive", "item": 1}, {"do": "show", "item": 1}])
    assert [answers[3]["archived"], answers[5]["archived"]] == [True, False]


for name in ("archive", "unarchive"):
    label_form.exempt_command(name, "it carries no label")
    first_entries.exempt_command(name, "it does not only read")
    names.exempt_command(name, "it adds nothing under a name")
    set_answers_before.exempt_command(name, "its name does not begin with `set_`")
    percentages.exempt_command(name, "its answer has no percentage")
    item_lists.exempt_command(name, "its answer has no list of items")
    unknown_user.exempt_command(name, "it refers to no user")


@unknown_item.case("set_estimate")
def a_missing_item_gets_no_estimate(run):
    assert run([{"do": "set_estimate", "item": 1, "hours": 2}]) == [{"ok": False, "error": "unknown_item"}]


@show_every_field.case("set_estimate")
def show_follows_the_estimate(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "set_estimate", "item": 1, "hours": 7},
                   {"do": "show", "item": 1}])
    assert answers[-1]["estimate"] == 7


@set_answers_before.case("set_estimate")
def set_estimate_answers_the_old_estimate(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "set_estimate", "item": 1, "hours": 5},
                   {"do": "set_estimate", "item": 1, "hours": 0}, {"do": "set_estimate", "item": 1, "hours": 0}])
    assert [a["before"] for a in answers[1:]] == [0, 5, 0]


@percentages.case("load")
def the_share_is_rounded_down_and_full_when_there_are_no_hours(run):
    load = {"do": "load", "user": "ann"}
    answers = run([{"do": "add_user", "user": "ann"}, load, {"do": "create", "title": "a"},
                   {"do": "create", "title": "b"}, load, {"do": "set_estimate", "item": 2, "hours": 1}, load,
                   {"do": "set_estimate", "item": 1, "hours": 2}, {"do": "assign", "item": 1, "user": "ann"}, load])
    assert [a["share"] for a in answers if "share" in a] == [100, 100, 0, 66]


unknown_item.exempt_command("load", "it names no item")
show_every_field.exempt_command("load", "it only reads and adds no field to an item")
set_answers_before.exempt_command("load", "its name does not begin with `set_`")
percentages.exempt_command("set_estimate", "its answer has no percentage")


@unknown_user.case("load")
def load_refers_only_to_an_existing_user(run):
    values = ["", " \t ", None, 1, False, ["ann"], {}]
    given = [{"do": "load", "user": value} for value in values] + [{"do": "load"}]
    answers = run([{"do": "add_user", "user": "ann"}, *given, {"do": "load", "user": "Ann"},
                   {"do": "load", "user": "a" * 13}, {"do": "load", "user": " ann\t"}])
    assert answers[1:-3] == [{"ok": False, "error": "bad_value"}] * len(given)
    assert answers[-3:-1] == [{"ok": False, "error": "unknown_user"}] * 2
    assert answers[-1]["ok"] is True


unknown_user.exempt_command("set_estimate", "it refers to no user")
for name in ("set_estimate", "load"):
    label_form.exempt_command(name, "it carries no label")
    names.exempt_command(name, "it adds nothing under a name")
    item_lists.exempt_command(name, "its answer has no list of items")
first_entries.exempt_command("set_estimate", "it does not only read")
first_entries.exempt_command("load", "its answer has no list")


estimates = statement(
    "estimates",
    "Every item has the field `estimate`, its hours: a whole number of at least 0; a new item has 0. `set_estimate` "
    "with `item` and `hours` sets it, in every state (on an archived item see `archived_refused`), and answers with "
    "`before`. A `hours` that is missing or is not a JSON integer of at least 0 (-1, 2.0, a string, a boolean, `null`) "
    "is refused with `bad_value`. There is no largest value.")


@estimates.case()
def an_estimate_is_set_in_every_state(run):
    given = [{"do": "create", "title": "a"}, {"do": "show", "item": 1}]
    for change, hours in (("start", 5), ("close", 10 ** 20)):
        given += [{"do": change, "item": 1}, {"do": "set_estimate", "item": 1, "hours": hours},
                  {"do": "show", "item": 1}]
    answers = run(given)
    assert all(a["ok"] for a in answers)
    assert [a["estimate"] for a in answers if "title" in a] == [0, 5, 10 ** 20]


@estimates.case()
def other_hours_are_refused(run):
    values = [-1, 2.0, 2.5, "2", True, False, None, [2]]
    given = [{"do": "set_estimate", "item": 1, "hours": value} for value in values]
    answers = run([{"do": "create", "title": "a"}, *given, {"do": "set_estimate", "item": 1},
                   {"do": "show", "item": 1}])
    assert answers[1:-1] == [{"ok": False, "error": "bad_value"}] * (len(values) + 1)
    assert answers[-1]["estimate"] == 0


loading = statement(
    "loading",
    "`load` with `user` (see `unknown_user`; `null` is refused with `bad_value`) answers with `hours`, `count` and "
    "`share`. `hours` is the sum of the estimates of the items assigned to that user that are not done (see "
    "`done_hours`). `count` is the number of these items, also of those with estimate 0. `share` is the percentage "
    "(see `percentages`) that `hours` is of the sum of the estimates of all items that are not done, whoever they are "
    "assigned to, also nobody.")


@loading.case()
def the_load_of_a_user(run):
    given = [{"do": "add_user", "user": "ann"}, {"do": "add_user", "user": "bob"}]
    given += [{"do": "create", "title": "a"} for _ in range(5)]
    given += [{"do": "set_estimate", "item": item, "hours": hours} for item, hours in ((1, 3), (2, 0), (3, 4), (4, 5))]
    given += [{"do": "assign", "item": item, "user": user} for item, user in ((1, "ann"), (2, "ann"), (3, "bob"))]
    answers = run([*given, {"do": "start", "item": 1}, {"do": "load", "user": "ann"}])
    assert answers[-1] == {"ok": True, "hours": 3, "count": 2, "share": 25}


@unknown_user.case("set_role")
def a_role_is_given_only_to_an_existing_user(run):
    role = {"do": "set_role", "role": "guest"}
    values = ["", " \t ", None, 1, False, ["ann"], {}]
    given = [{**role, "user": value} for value in values] + [role]
    answers = run([{"do": "add_user", "user": "ann"}, *given, {**role, "user": "Ann"}, {**role, "user": "a" * 13},
                   {**role, "user": " ann\t"}])
    assert answers[1:-3] == [{"ok": False, "error": "bad_value"}] * len(given)
    assert answers[-3:-1] == [{"ok": False, "error": "unknown_user"}] * 2
    assert answers[-1]["ok"] is True


@set_answers_before.case("set_role")
def set_role_answers_the_old_role(run):
    role = {"do": "set_role", "user": "ann"}
    answers = run([{"do": "add_user", "user": "ann"}, {**role, "role": "guest"}, {**role, "role": "guest"}])
    assert [a["before"] for a in answers[1:]] == ["member", "guest"]


unknown_user.exempt_command("protect", "it refers to no user but the one in `by` (see `by_field`)")
set_answers_before.exempt_command("protect", "its name does not begin with `set_`")
for name in ("set_role", "protect"):
    label_form.exempt_command(name, "it carries no label")
    first_entries.exempt_command(name, "it does not only read")
    unknown_item.exempt_command(name, "it names no item")
    show_every_field.exempt_command(name, "it adds no field to an item")
    names.exempt_command(name, "it adds nothing under a name")
    percentages.exempt_command(name, "its answer has no percentage")
    item_lists.exempt_command(name, "its answer has no list of items")

label_form.exempt_command("set_limit", "it carries no label")
first_entries.exempt_command("set_limit", "it does not only read")
unknown_item.exempt_command("set_limit", "it names no item")
show_every_field.exempt_command("set_limit", "it adds no field to an item")
names.exempt_command("set_limit", "it adds nothing under a name, it only refers to a user")
percentages.exempt_command("set_limit", "its answer has no percentage")
item_lists.exempt_command("set_limit", "its answer has no list of items")


@unknown_user.case("set_limit")
def a_limit_is_set_only_for_an_existing_user(run):
    limit = {"do": "set_limit", "limit": 1}
    values = ["", " \t ", None, 1, False, ["ann"], {}]
    given = [{**limit, "user": value} for value in values] + [limit]
    answers = run([{"do": "add_user", "user": "ann"}, *given, {**limit, "user": "Ann"}, {**limit, "user": "a" * 13},
                   {**limit, "user": " ann\t"}])
    assert answers[1:-3] == [{"ok": False, "error": "bad_value"}] * len(given)
    assert answers[-3:-1] == [{"ok": False, "error": "unknown_user"}] * 2
    assert answers[-1]["ok"] is True


@set_answers_before.case("set_limit")
def set_limit_answers_the_old_limit(run):
    limit = {"do": "set_limit", "user": "ann"}
    answers = run([{"do": "add_user", "user": "ann"}, {**limit, "limit": 2}, {**limit, "limit": 0},
                   {**limit, "limit": 0}, {**limit, "limit": None}, {**limit, "limit": None}])
    assert [a["before"] for a in answers[1:]] == [None, 2, 0, 0, None]


@unknown_item.case("merge")
def both_items_of_a_merge_must_exist(run):
    given = [{"do": "merge", "item": item, "into": into} for item, into in ((1, 2), (2, 1), (2, 3))]
    answers = run([{"do": "create", "title": "a"}, *given, {"do": "merge", "item": 1}])
    assert answers[1:] == [{"ok": False, "error": "unknown_item"}] * 4


@show_every_field.case("merge")
def show_follows_a_merge(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"},
                   {"do": "add_label", "item": 1, "label": "c"}, {"do": "merge", "item": 1, "into": 2},
                   {"do": "show", "item": 1}, {"do": "show", "item": 2}])
    assert (answers[-2]["state"], answers[-1]["labels"]) == ("done", ["c"])


label_form.exempt_command("merge", "it carries no label and refers to no user")
unknown_user.exempt_command("merge", "it carries no label and refers to no user")
first_entries.exempt_command("merge", "it does not only read")
names.exempt_command("merge", "it adds nothing under a new name, it only copies labels that are there")
set_answers_before.exempt_command("merge", "its name does not begin with `set_`")
percentages.exempt_command("merge", "its answer has no percentage")
item_lists.exempt_command("merge", "its answer has no list of items")



def bulk(items, name, **fields):
    return {"do": "bulk", "items": items, "change": {"do": name, **fields}}


@label_form.case("bulk")
def a_label_given_in_bulk_has_the_same_form(run):
    answers = run([*created_one, bulk([1], "add_label", label=" OUT "), {"do": "show", "item": 1},
                   bulk([1], "add_label", label=" ")])
    assert answers[2]["labels"] == ["out"]
    assert answers[3] == {"ok": False, "error": "bad_value", "item": 1}


@names.case("bulk")
def a_long_label_is_refused_in_bulk(run):
    answers = run([*created_one, bulk([1], "add_label", label="a" * 13)])
    assert answers[-1] == {"ok": False, "error": "bad_value", "item": 1}


@unknown_item.case("bulk")
def a_missing_item_in_bulk_is_unknown(run):
    answers = run([*created_one, bulk([1, 0], "close"), bulk([1], "merge", into=9)])
    assert answers[1:] == [{"ok": False, "error": "unknown_item", "item": item} for item in (0, 1)]


@unknown_user.case("bulk")
def a_user_in_a_bulk_must_exist(run):
    answers = run([*created_one, bulk([1], "assign", user="bob")])
    assert answers[-1] == {"ok": False, "error": "unknown_user", "item": 1}


created_one = [{"do": "create", "title": "a"}]
for standing_statement, reason in ((first_entries, "it does not only read"), (show_every_field, "it adds no field to an item"),
                                   (set_answers_before, "its name does not begin with `set_`"),
                                   (percentages, "its answer has no percentage"),
                                   (item_lists, "its answer has no list of items")):
    standing_statement.exempt_command("bulk", reason)
