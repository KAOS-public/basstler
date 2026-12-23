from kit import standing, statement


def entry(field, old, new, by=None):
    return {"field": field, "from": old, "to": new, "by": by}


journal = statement(
    "journal",
    "`journal` with `item` answers with `entries`, the list of what commands changed in that item (and in no other), "
    "each entry an object with exactly the fields `by` (see `journal_by`), `field` (the name of the field as `show` gives it), `from` (its value "
    "before the command) and `to` (its value after it), for example "
    "`{\"field\": \"state\", \"from\": \"open\", \"to\": \"doing\", \"by\": null}`. An item that nothing has changed has an empty "
    "list.")


@journal.case()
def each_item_has_its_own_journal(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"}, {"do": "start", "item": 2},
                   {"do": "journal", "item": 1}, {"do": "journal", "item": 2}])
    assert answers[-2] == {"ok": True, "entries": []}
    assert answers[-1] == {"ok": True, "entries": [entry("state", "open", "doing")]}


journaled = standing(
    "journaled",
    "Every change of any field that `show` gives, by whatever command, also by commands and in fields added later, is "
    "one entry in the journal of that item. What counts is the value before and after the whole command: a field that "
    "has the same value again gets no entry. Creating an item writes nothing in the journal of the new item (what it changes in other items is written), and a refused command writes nothing.")


@journaled.case("create", "journal")
def creating_writes_nothing(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "journal", "item": 1}])
    assert answers[-1]["entries"] == []


@journaled.case("start", "close", "reopen")
def state_changes_are_written(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "start", "item": 1}, {"do": "close", "item": 1},
                   {"do": "reopen", "item": 1}, {"do": "reopen", "item": 1}, {"do": "journal", "item": 1}])
    assert answers[-1]["entries"] == [entry("state", "done", "open"), entry("state", "doing", "done"),
                                      entry("state", "open", "doing")]


@journaled.case("set_priority")
def only_a_new_priority_is_written(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "set_priority", "item": 1, "priority": 3},
                   {"do": "set_priority", "item": 1, "priority": 1}, {"do": "set_priority", "item": 1, "priority": 1},
                   {"do": "set_priority", "item": 1, "priority": 9}, {"do": "journal", "item": 1}])
    assert answers[-1]["entries"] == [entry("priority", 3, 1)]


@journaled.case("edit", "add_label", "remove_label")
def title_and_label_changes_are_written(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "edit", "item": 1, "title": "b"},
                   {"do": "edit", "item": 1, "title": " b "}, {"do": "add_label", "item": 1, "label": "c"},
                   {"do": "add_label", "item": 1, "label": "C"}, {"do": "remove_label", "item": 1, "label": "d"},
                   {"do": "remove_label", "item": 1, "label": "c"}, {"do": "journal", "item": 1}])
    assert answers[-1]["entries"] == [entry("labels", ["c"], []), entry("labels", [], ["c"]), entry("title", "a", "b")]


@journaled.case("assign")
def only_a_new_assignee_is_written(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "add_user", "user": "ann"},
                   {"do": "assign", "item": 1, "user": None}, {"do": "assign", "item": 1, "user": "ann"},
                   {"do": "assign", "item": 1, "user": "ann"}, {"do": "assign", "item": 1, "user": "bob"},
                   {"do": "assign", "item": 1, "user": None}, {"do": "journal", "item": 1}])
    assert answers[-1]["entries"] == [entry("assignee", "ann", None), entry("assignee", None, "ann")]


journaled.exempt_command("add_user", "it changes no item")
journaled.exempt_command("show", "it only reads")
journaled.exempt_command("list", "it only reads")


newest_first = standing(
    "newest_first",
    "Every list of things that happened in any answer, the journal and those added later, begins with what the last "
    "command did: what a later command did stands before what an earlier one did.")


@newest_first.case("journal")
def journal_begins_with_the_last_command(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "start", "item": 1},
                   {"do": "set_priority", "item": 1, "priority": 2}, {"do": "journal", "item": 1}])
    assert answers[-1]["entries"] == [entry("priority", 3, 2), entry("state", "open", "doing")]


for name in ("create", "show", "start", "close", "reopen", "set_priority", "list"):
    newest_first.exempt_command(name, "its answer has no list of things that happened")


journal_field_order = standing(
    "journal_field_order",
    "When one command changes several fields of an item, the entries of that command stand in the journal in the "
    "alphabetical order of the field names (`priority` before `state`), also though the journal as a whole begins with "
    "the last command.")

for name in ("show", "list", "journal"):
    journal_field_order.exempt_command(name, "it changes no field of an existing item")
for name in ("create", "set_parent"):
    journal_field_order.exempt_command(name, "it changes at most one field in each item")
for name in ("start", "close", "reopen", "set_priority"):
    journal_field_order.exempt_command(name, "it changes only one field")
for name in ("edit", "add_label", "remove_label"):
    newest_first.exempt_command(name, "its answer has no list of things that happened")
    journal_field_order.exempt_command(name, "it changes only one field")
newest_first.exempt_command("add_user", "its answer has no list of things that happened")
newest_first.exempt_command("assign", "its answer has no list of things that happened")
journal_field_order.exempt_command("add_user", "it changes no field of an existing item")
journal_field_order.exempt_command("assign", "it changes only one field")


@journaled.case("block", "unblock")
def only_a_change_of_blockers_is_written(run):
    change = {"item": 1, "blocker": 2}
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"}, {"do": "unblock", **change},
                   {"do": "block", **change}, {"do": "block", **change}, {"do": "unblock", **change},
                   {"do": "journal", "item": 1}, {"do": "journal", "item": 2}])
    assert answers[-2]["entries"] == [entry("blocked_by", [2], []), entry("blocked_by", [], [2])]
    assert answers[-1]["entries"] == []


for name in ("block", "unblock"):
    newest_first.exempt_command(name, "its answer has no list of things that happened")
    journal_field_order.exempt_command(name, "it changes only one field")


@journaled.case("create", "set_parent", "reopen")
def parents_and_the_states_they_open_are_written(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "close", "item": 1},
                   {"do": "create", "title": "b", "parent": 1}, {"do": "journal", "item": 2},
                   {"do": "close", "item": 2}, {"do": "close", "item": 1}, {"do": "reopen", "item": 2},
                   {"do": "set_parent", "item": 2, "parent": None}, {"do": "journal", "item": 1},
                   {"do": "journal", "item": 2}])
    assert answers[3]["entries"] == []
    assert answers[-2]["entries"] == [entry("state", "done", "open"), entry("state", "open", "done"),
                                      entry("state", "done", "open"), entry("state", "open", "done")]
    assert answers[-1]["entries"][0] == entry("parent", 1, None)


newest_first.exempt_command("set_parent", "its answer has no list of things that happened")

journaled.exempt_command("search", "it only reads")
newest_first.exempt_command("search", "its answer has no list of things that happened")
journal_field_order.exempt_command("search", "it changes no field of an existing item")


@journaled.case("archive", "unarchive")
def archiving_is_written(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "close", "item": 1}, {"do": "archive", "item": 1},
                   {"do": "unarchive", "item": 1}, {"do": "journal", "item": 1, "first": 2}])
    assert answers[-1]["entries"] == [entry("archived", True, False), entry("archived", False, True)]


for name in ("archive", "unarchive"):
    newest_first.exempt_command(name, "its answer has no list of things that happened")
journal_field_order.exempt_command("archive", "it changes only one field")


@journaled.case("set_estimate")
def only_a_new_estimate_is_written(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "set_estimate", "item": 1, "hours": 0},
                   {"do": "set_estimate", "item": 1, "hours": 4}, {"do": "set_estimate", "item": 1, "hours": 4},
                   {"do": "journal", "item": 1}])
    assert answers[-1]["entries"] == [entry("estimate", 0, 4)]


journaled.exempt_command("load", "it only reads")
for name in ("set_estimate", "load"):
    newest_first.exempt_command(name, "its answer has no list of things that happened")
journal_field_order.exempt_command("set_estimate", "it changes only one field")
journal_field_order.exempt_command("load", "it changes no field of an existing item")

for name in ("set_role", "protect"):
    journaled.exempt_command(name, "it changes no item")
    newest_first.exempt_command(name, "its answer has no list of things that happened")
    journal_field_order.exempt_command(name, "it changes no field of an item")

journaled.exempt_command("set_limit", "it changes no item")
newest_first.exempt_command("set_limit", "its answer has no list of things that happened")
journal_field_order.exempt_command("set_limit", "it changes no field of an item")


@journaled.case("merge")
def every_change_of_a_merge_is_written(run):
    # 3 is a part of 1 and 4 waits for it
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"},
                   {"do": "create", "title": "c", "parent": 1}, {"do": "create", "title": "d"},
                   {"do": "add_label", "item": 1, "label": "e"}, {"do": "block", "item": 4, "blocker": 1},
                   {"do": "merge", "item": 1, "into": 2},
                   *[{"do": "journal", "item": number, "first": 1} for number in (1, 2, 3, 4)]])
    assert [a["entries"] for a in answers[-4:]] == [
        [entry("state", "open", "done")], [entry("labels", [], ["e"])], [entry("parent", 1, 2)],
        [entry("blocked_by", [1], [2])]]


@journal_field_order.case("merge")
def a_merged_item_has_its_fields_in_order(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"}, {"do": "create", "title": "c"},
                   {"do": "block", "item": 1, "blocker": 3}, {"do": "merge", "item": 1, "into": 2},
                   {"do": "journal", "item": 1, "first": 2}])
    assert answers[-1]["entries"] == [entry("blocked_by", [3], []), entry("state", "open", "done")]


newest_first.exempt_command("merge", "its answer has no list of things that happened")



def bulk(items, name, **fields):
    return {"do": "bulk", "items": items, "change": {"do": name, **fields}}


@journaled.case("bulk")
def a_bulk_is_written_as_one_command(run):
    # 1 stands twice but gets one entry
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"}, bulk([1, 1, 2], "set_priority", priority=2),
                   {"do": "journal", "item": 1}, {"do": "journal", "item": 2}])
    assert [a["entries"] for a in answers[-2:]] == [[entry("priority", 3, 2)]] * 2


@journal_field_order.case("bulk")
def a_bulk_keeps_the_order_of_fields(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"}, {"do": "create", "title": "c"},
                   {"do": "block", "item": 1, "blocker": 3}, bulk([1], "merge", into=2), {"do": "journal", "item": 1, "first": 2}])
    assert answers[-1]["entries"] == [entry("blocked_by", [3], []), entry("state", "open", "done")]


newest_first.exempt_command("bulk", "its answer has no list of things that happened")
