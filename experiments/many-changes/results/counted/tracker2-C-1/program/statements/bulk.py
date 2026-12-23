from kit import standing, statement


def created(count):
    return [{"do": "create", "title": "a"} for _ in range(count)]


def bulk(items, name, **fields):
    return {"do": "bulk", "items": items, "change": {"do": name, **fields}}


def show(item):
    return {"do": "show", "item": item}


BAD = {"ok": False, "error": "bad_value"}
ANN = {"do": "add_user", "user": "ann"}


bulking = statement(
    "bulking",
    "`bulk` with `items`, a list, and `change`, an object that is a command without its `item`, gives that command for "
    "each entry of `items`, one after the other in the order of the list, with the field `item` set to the entry (an "
    "`item` that `change` already has is replaced). It answers only `{\"ok\": true}`, without the fields the single "
    "commands would answer. Each single command acts as if given alone, on what the earlier ones left: all that follows "
    "from it (as by `done_parts`) happens and every rule, also `too_much_work`, is applied to it before the next one. "
    "The journal, though, takes the whole `bulk` as one command (see `journaled`). A number may stand more than once; "
    "an empty list is accepted and gives nothing, so values in `change` are then not checked. A `by` inside `change` is "
    "ignored; the `by` of `bulk` itself counts for all.")


@bulking.case()
def the_change_is_given_for_each_item_in_order(run):
    answers = run([*created(3), bulk([3, 1], "set_priority", priority=5, item=2), {"do": "list"}])
    assert answers[-2] == {"ok": True}
    assert [(i["item"], i["priority"]) for i in answers[-1]["items"]] == [(1, 5), (3, 5), (2, 3)]


@bulking.case()
def each_single_command_sees_what_the_earlier_ones_did(run):
    # 2 waits for 1, so closing works only in the order 1, 2
    given = [*created(2), {"do": "block", "item": 2, "blocker": 1}]
    answers = run([*given, bulk([2, 1], "close"), bulk([1, 2], "close")])
    assert answers[-2:] == [{"ok": False, "error": "blocked", "item": 2}, {"ok": True}]


@bulking.case()
def a_limit_holds_after_each_single_command(run):
    # reassigning 2 first would make room, but 1 comes first
    given = [ANN, {"do": "add_user", "user": "bob"}, *created(2), {"do": "start", "item": 1},
             {"do": "start", "item": 2}, {"do": "assign", "item": 2, "user": "ann"},
             {"do": "set_limit", "user": "ann", "limit": 1}]
    answers = run([*given, bulk([1], "assign", user="ann")])
    assert answers[-1] == {"ok": False, "error": "too_much_work", "item": 1}


@bulking.case()
def an_empty_list_and_a_repeated_number(run):
    answers = run([*created(1), bulk([], "set_priority", priority=9), bulk([1, 1], "close")])
    assert answers[1:] == [{"ok": True}, {"ok": False, "error": "wrong_state", "item": 1}]


@bulking.case()
def a_by_inside_the_change_is_ignored(run):
    answers = run([ANN, *created(1), bulk([1], "close", by="bob"), {"do": "journal", "item": 1}])
    assert answers[-2] == {"ok": True}
    assert answers[-1]["entries"][0]["by"] is None


bulk_values = statement(
    "bulk_values",
    "`bulk` is refused with `bad_value`, without the field `item`, when `items` is missing or is not a list of JSON "
    "integers (a boolean, 1.0 or a string is none), or when `change` is missing, is not an object, or its `do` is not "
    "the name of a command that can be given in bulk (see `bulkable`). This is checked before any item.")


@bulk_values.case()
def other_values_are_refused(run):
    close = {"do": "close"}
    given = [{"do": "bulk", "items": items, "change": close} for items in (None, 1, "1", [True], [1.0], ["1"], [1, []])]
    given += [{"do": "bulk", "items": [1], "change": change}
              for change in (None, "close", [close], {}, {"do": 1}, {"do": ["close"]}, {"do": "nope"})]
    given += [{"do": "bulk", "change": close}, {"do": "bulk", "items": [1]}, {"do": "bulk", "items": [9, "a"], "change": close}]
    answers = run([*created(1), *given, show(1)])
    assert answers[1:-1] == [BAD] * len(given)
    assert answers[-1]["state"] == "open"


bulk_refused = statement(
    "bulk_refused",
    "When a single command of a `bulk` is refused, the whole `bulk` is refused and changes nothing; the answer is the "
    "error of that single command with the additional field `item`, its number. It is the first refused item in the "
    "order of `items` that counts; later ones are not looked at. Errors of the `bulk` itself have no `item`: "
    "`not_allowed`, its own `bad_value` (see `bulk_values`, `by_field`) and `unknown_user` for its `by`. An unknown `by` "
    "is answered so, without `item`, unless the first item that would be refused also with a known `by` gets "
    "`bad_value` or `unknown_item`: these come earlier in the order and are answered, with `item`.")


@bulk_refused.case()
def one_refused_item_undoes_all(run):
    given = [*created(3), {"do": "close", "item": 2}]
    look = [show(1), show(2), show(3), {"do": "journal", "item": 1}]
    answers = run([*given, *look, bulk([1, 2, 3], "start"), *look])
    assert answers[-5] == {"ok": False, "error": "wrong_state", "item": 2}
    assert answers[-4:] == answers[-9:-5]


@bulk_refused.case()
def the_first_refused_item_decides(run):
    answers = run([*created(1), {"do": "close", "item": 1}, bulk([1, 9], "start"), bulk([9, 1], "start")])
    assert answers[-2:] == [{"ok": False, "error": "wrong_state", "item": 1},
                            {"ok": False, "error": "unknown_item", "item": 9}]


@bulk_refused.case()
def an_unknown_giver_in_the_order(run):
    by = {"by": "bob"}
    answers = run([*created(1), {**bulk([1], "close"), **by}, {**bulk([1, 9], "close"), **by},
                   {**bulk([9], "close"), **by}, {**bulk([1], "set_priority", priority=9), **by}])
    assert answers[1] == {"ok": False, "error": "unknown_user"}
    assert answers[2:] == [{"ok": False, "error": "unknown_item", "item": 9}] * 2 + [
        {"ok": False, "error": "bad_value", "item": 1}]


bulkable = standing(
    "bulkable",
    "Every command that has a field `item` and does not only read, also those added later, can be the `change` of "
    "`bulk`; every other command there is refused with `bad_value`.")


@bulkable.case("start", "close", "reopen", "set_priority", "set_estimate", "edit", "add_label", "remove_label",
               "assign", "block", "unblock", "set_parent", "archive", "unarchive", "merge", "bulk")
def commands_that_change_an_item_can_be_given_in_bulk(run):
    changes = [("start", {}), ("close", {}), ("reopen", {}), ("set_priority", {"priority": 1}),
               ("set_estimate", {"hours": 1}), ("edit", {"title": "b"}), ("add_label", {"label": "c"}),
               ("remove_label", {"label": "c"}), ("assign", {"user": None}), ("block", {"blocker": 3}),
               ("unblock", {"blocker": 3}), ("set_parent", {"parent": 3}), ("close", {}), ("archive", {}),
               ("unarchive", {}), ("reopen", {}), ("merge", {"into": 3})]
    answers = run([*created(3), *[bulk([1, 2], name, **fields) for name, fields in changes]])
    assert answers[3:] == [{"ok": True}] * len(changes)


@bulkable.case("create", "show", "load", "list", "search", "journal", "add_user", "set_role", "set_limit", "protect",
               "bulk")
def other_commands_cannot(run):
    changes = [{"do": "create", "title": "a"}, {"do": "show"}, {"do": "load", "user": "ann"}, {"do": "list"},
               {"do": "search"}, {"do": "journal"}, {"do": "add_user", "user": "cy"},
               {"do": "set_role", "user": "ann", "role": "guest"}, {"do": "set_limit", "user": "ann", "limit": 1},
               {"do": "protect", "on": True}, {"do": "bulk", "items": [1], "change": {"do": "close"}}]
    given = [{"do": "bulk", "items": [1], "change": change} for change in changes]
    assert run([ANN, *created(1), *given])[2:] == [BAD] * len(given)
