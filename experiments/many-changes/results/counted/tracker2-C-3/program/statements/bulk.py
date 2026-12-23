"""One command for many items."""

from kit import standing, statement
from world import CREATE, JOURNAL, LIST, OK, SHOW, ANN, add, block, bulk, by, error, protect, set_parent, shown, add_sprint, START

FOUR = [CREATE] * 4


def refused(code, item):
    return {**error(code), "item": item}


many = statement(
    "bulk",
    "`bulk` with `items`, a list of item numbers, and `change`, a command without the field `item`, gives that "
    "command once for each number, one after the other in the order of `items`, with the field `item` set to the "
    "number (replacing an `item` that `change` may hold). It answers only `ok`, whatever the single commands would "
    "answer. Each single command is bound by every rule as if it were given alone at that moment, so it sees what "
    "those before it did, and a number that stands twice is given twice; an empty `items` is accepted and changes "
    "nothing (the other fields of `change` are then not checked). `change` must pass `bulk_change`. When the command "
    "is refused for one item, `bulk` changes nothing at all and answers the error of that item with the additional "
    "field `item`, its number; no later item is tried. For the journal, and for every rule that compares before and "
    "after a command, the whole `bulk` is one command: a field that ends with the value it had gets no entry. The "
    "limits (`work_limit`, `sprint_full`) are however checked after each single command, also when a later one "
    "would have made room again. A `by` "
    "stands in `bulk` itself and counts for all; a `by` inside `change` is ignored. Errors of `bulk` itself have no "
    "`item`: `not_allowed`, the `bad_value` of `bulk_change`, and `unknown_user` for its `by`. "
    "With an unknown `by` the first item is always the one refused: its "
    "`bad_value` or `unknown_item` is answered with `item`, and anything else is `unknown_user` without `item`, "
    "which is also the answer for an empty `items`.",
)


@many.case()
def the_items_are_taken_in_the_order_given(run):
    close = bulk([1, 2], "close")
    answers = run([CREATE, {**CREATE, "parent": 1}, close, shown(2), bulk([2, 1], "close"), SHOW])
    assert answers[2] == refused("open_parts", 1)
    assert answers[3]["state"] == "open"
    assert [answers[4], answers[5]["state"]] == [OK, "done"]


@many.case()
def the_first_refused_item_is_answered_and_all_is_taken_back(run):
    look = [LIST, JOURNAL]
    answers = run([*FOUR, *look, bulk([1, 2, 9, 8], "start"), bulk([3, 3], "start"), *look])
    assert answers[6:8] == [refused("unknown_item", 9), refused("wrong_state", 3)]
    assert answers[-2:] == answers[4:6]


@many.case()
def no_items_change_nothing(run):
    answers = run([CREATE, bulk([], "set_priority", priority=0), JOURNAL])
    assert answers[1:] == [OK, {"ok": True, "entries": []}]


@many.case()
def the_item_and_the_giver_inside_change_are_replaced(run):
    change = by("eve", {"do": "start", "item": 2})
    answers = run([CREATE, CREATE, {"do": "bulk", "items": [1], "change": change}, SHOW, shown(2), JOURNAL])
    assert [answers[2], answers[3]["state"], answers[4]["state"]] == [OK, "doing", "open"]
    assert answers[5]["entries"][0]["by"] is None


@many.case()
def an_unknown_giver_has_no_item_unless_an_earlier_error_applies(run):
    asks = [bulk([1, 9], "start"), bulk([9, 1], "start"), bulk([1], "set_priority", priority=0), bulk([], "start")]
    answers = run([CREATE, *[by("eve", ask) for ask in asks]])[1:]
    assert answers == [error("unknown_user"), refused("unknown_item", 9), refused("bad_value", 1),
                       error("unknown_user")]


bulk_change = standing(
    "bulk_change",
    "The `change` of `bulk` can be every command, also one added later, that has a field `item` and does not only "
    "read. Every other `change`, also one naming no command or `bulk` itself, is refused with `bad_value`.",
)


@bulk_change.case("start", "close", "reopen", "set_priority", "edit", "add_label", "remove_label", "block", "unblock",
                  "assign", "set_parent", "set_estimate", "archive", "unarchive", "merge", "bulk")
def every_command_for_one_item_can_be_given(run):
    changes = [("start", {}), ("close", {}), ("reopen", {}), ("set_priority", {"priority": 1}),
               ("edit", {"title": "Oil"}), ("add_label", {"label": "a"}), ("remove_label", {"label": "a"}),
               ("block", {"blocker": 3}), ("unblock", {"blocker": 3}), ("assign", {"user": "ann"}),
               ("set_parent", {"parent": 3}), ("set_estimate", {"hours": 2}), ("close", {}), ("archive", {}),
               ("unarchive", {}), ("reopen", {}), ("merge", {"into": 4})]
    asks = [bulk([1, 2], do, **fields) for do, fields in changes]
    assert run([ANN, *FOUR, *asks])[5:] == [OK] * len(asks)


@bulk_change.case("create", "show", "journal", "list", "search", "load", "add_user", "set_role", "protect",
                  "set_limit", "bulk")
def other_commands_are_refused(run):
    names = ("create", "show", "journal", "list", "search", "load", "add_user", "set_role", "protect", "set_limit",
             "bulk", "fly")
    asks = [bulk(items, name) for name in names for items in ([1], [])]
    assert run([CREATE, *asks])[1:] == [error("bad_value")] * len(asks)


@bulk_change.case("plan", "bulk")
def plan_can_be_given_for_many_items(run):
    answers = run([*FOUR[:2], add_sprint("may", 0), bulk([1, 2], "plan", sprint="may"), shown(2)])
    assert [answers[3], answers[4]["sprint"]] == [OK, "may"]


@bulk_change.case("add_sprint", "sprint", "bulk")
def sprint_commands_without_item_are_refused(run):
    asks = [bulk([], "add_sprint", sprint="may", capacity=1), bulk([1], "sprint", sprint="may")]
    assert run([CREATE, *asks])[1:] == [error("bad_value")] * 2


@bulk_change.case("close_sprint", "bulk")
def closing_a_sprint_is_not_for_one_item(run):
    ask = bulk([1], "close_sprint", sprint="may", into=None)
    assert run([CREATE, add_sprint("may", 0), ask])[-1] == error("bad_value")


@bulk_change.case("watch", "unwatch", "bulk")
def watching_can_be_given_for_many_items(run):
    commands = [*FOUR[:2], ANN, bulk([1, 2], "watch", user="ann"), bulk([1], "unwatch", user="ann"), START,
                {**START, "item": 2}, {"do": "inbox", "user": "ann"}]
    answers = run(commands)
    assert answers[3:5] == [OK, OK]
    assert answers[-1]["notices"] == [{"item": 2, "field": "state"}]


@bulk_change.case("inbox", "bulk")
def the_inbox_is_not_for_one_item(run):
    assert run([CREATE, ANN, bulk([1], "inbox", user="ann")])[-1] == error("bad_value")
