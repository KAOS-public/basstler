"""Items that are parts of other items."""

from kit import standing, statement

CREATE = {"do": "create", "title": "Paint the door"}
OK = {"ok": True}
BAD = {"ok": False, "error": "bad_value"}
UNKNOWN = {"ok": False, "error": "unknown_item"}
CYCLE = {"ok": False, "error": "cycle"}
OPEN_PARTS = {"ok": False, "error": "open_parts"}


def on(do, item):
    return {"do": do, "item": item}


def part(item, parent):
    return {"do": "set_parent", "item": item, "parent": parent}


def child(parent):
    return {**CREATE, "parent": parent}


def states(answers):
    return [a["state"] for a in answers]


def shows(*numbers):
    return [on("show", n) for n in numbers]


setting = statement(
    "set_parent",
    "Each item has the field `parent`, the number of the item it is a part of, or `null` for none, `null` at first. "
    "`set_parent` with `item` and `parent` makes `item` a part of `parent`, replacing any earlier parent, whatever the "
    "states of both; `parent` `null` sets it to none. An item may have several parts. Setting the parent it already has "
    "is accepted and changes nothing. `item` or `parent` without an item is refused with `unknown_item`. A change of "
    "state keeps the parent. Parents and `blocked_by` are independent of each other.",
)


@setting.case()
def sets_replaces_and_clears(run):
    answers = run([CREATE, CREATE, CREATE, *shows(3), part(3, 1), part(3, 1), *shows(3), part(3, 2), on("start", 3),
                   *shows(3), part(3, None), part(3, None), *shows(3)])
    assert [answers[i]["parent"] for i in (3, 6, 9, 12)] == [None, 1, 2, None]
    assert [answers[i] for i in (4, 5, 7, 10, 11)] == [OK] * 5


@setting.case()
def numbers_without_an_item_are_unknown(run):
    commands = [c for n in (0, -1, 3) for c in (part(n, 1), part(1, n), part(n, None))]
    assert run([CREATE, CREATE, *commands])[2:] == [UNKNOWN] * len(commands)


@setting.case()
def parts_are_independent_of_blockers(run):
    answers = run([CREATE, CREATE, {"do": "block", "item": 1, "blocker": 2}, part(1, 2), part(2, None),
                   {"do": "block", "item": 2, "blocker": 1}])
    assert answers[3] == OK
    assert answers[5] == CYCLE


creating = statement(
    "create_with_parent",
    "`create` may carry `parent`: the new item is then a part of that item. `null` or no `parent` means none. A number "
    "without an item, also the number the new item would get, is refused with `unknown_item`.",
)


@creating.case()
def new_items_can_be_parts(run):
    answers = run([CREATE, child(1), child(None), child(3 + 1), *shows(2, 3)])
    assert answers[3] == UNKNOWN
    assert [a["parent"] for a in answers[-2:]] == [1, None]


values = statement(
    "parent_value",
    "The `parent` of `set_parent` and `create` must be `null` or a JSON number written without fraction or exponent. "
    "Any other value (such as `\"1\"`, 1.0, `true`, a list) is refused with `bad_value`, and so is `set_parent` "
    "without `parent`.",
)


@values.case()
def other_values_are_refused(run):
    others = ["1", 1.0, True, False, [1], {}]
    commands = [c for v in others for c in (part(2, v), child(v))] + [{"do": "set_parent", "item": 2}]
    assert run([CREATE, CREATE, *commands])[2:] == [BAD] * len(commands)


acyclic = standing(
    "no_item_is_part_of_itself",
    "No item may be a part of itself, directly or over other items, whatever their states. A command, also one added "
    "later, that would bring this about is refused with `cycle`. Design: `_attach` in `commands.py` sets every parent.",
)


@acyclic.case("set_parent")
def direct_and_indirect_parts_of_itself_are_refused(run):
    answers = run([CREATE, child(1), child(2), part(1, 1), part(1, 2), part(1, 3), on("close", 3), part(2, 3),
                   part(3, 1), part(2, 3)])
    assert [answers[i] for i in (3, 4, 5, 7)] == [CYCLE] * 4
    assert answers[8] == OK
    assert answers[9] == OK


closing = standing(
    "open_parts_prevent_closing",
    "As long as one of the parts of an item is not `done`, no command, also none added later, may close it (change its "
    "state to `done`): it is refused with `open_parts`. It can still be started. Design: `_move` in `commands.py`.",
)


@closing.case("close")
def closes_only_when_all_parts_are_done(run):
    answers = run([CREATE, child(1), child(1), on("start", 1), on("close", 1), on("close", 2), on("close", 1),
                   on("start", 3), on("close", 1), on("close", 3), on("close", 1)])
    assert answers[3] == OK
    assert [answers[i] for i in (4, 6, 8)] == [OPEN_PARTS] * 3
    assert answers[10] == OK


@closing.case("close")
def a_part_taken_away_no_longer_counts(run):
    assert run([CREATE, child(1), part(2, None), on("close", 1)])[-1] == OK


complete = standing(
    "done_items_have_only_done_parts",
    "Whenever a command, also one added later, leads to a `done` item having a part that is not `done`, that item "
    "becomes `open`, and so do the `done` items it is a part of, all the way up. Items that are `open` or `doing` keep "
    "their state, and nothing becomes `done` by itself. The command is accepted, unless it would so open an "
    "archived item: then it is refused with `archived` (see `archived_items_are_not_changed`). Design: `execute` in `commands.py` "
    "does this after every command, with `reopen_incomplete` in `items.py`.",
)

# 1 holds 2, which holds 3; 4 is beside them. All are done.
TREE = [CREATE, child(1), child(2), CREATE, *(on("close", n) for n in (3, 2, 1, 4))]


@complete.case("reopen")
def reopening_a_part_opens_everything_above(run):
    answers = run([*TREE, on("reopen", 3), *shows(1, 2, 3, 4)])
    assert answers[-5] == OK
    assert states(answers[-4:]) == ["open", "open", "open", "done"]


@complete.case("reopen")
def reopening_the_whole_keeps_the_parts(run):
    assert states(run([*TREE, on("reopen", 2), *shows(1, 2, 3)])[-3:]) == ["open", "open", "done"]


@complete.case("set_parent")
def adding_an_unfinished_part_opens_everything_above(run):
    answers = run([*TREE, CREATE, on("start", 5), part(5, 3), *shows(1, 2, 3, 4, 5)])
    assert answers[-6] == OK
    assert states(answers[-5:]) == ["open", "open", "open", "done", "doing"]


@complete.case("set_parent")
def adding_a_done_part_or_taking_one_away_changes_no_state(run):
    answers = run([*TREE, part(4, 3), *shows(1, 2, 3), part(2, None), on("reopen", 3), *shows(1)])
    assert states(answers[-6:-3]) == ["done"] * 3
    assert states(answers[-1:]) == ["done"]


@complete.case("create")
def creating_a_part_opens_everything_above(run):
    assert states(run([*TREE, child(3), *shows(1, 2, 3, 4)])[-4:]) == ["open", "open", "open", "done"]


@complete.case("reopen")
def a_started_item_above_stays_started(run):
    answers = run([CREATE, child(1), on("start", 1), on("close", 2), on("reopen", 2), *shows(1)])
    assert answers[-1]["state"] == "doing"


for command in ("create", "show", "start", "close", "reopen", "list", "set_priority", "journal", "edit", "add_label",
                "remove_label", "add_user", "assign", "block", "unblock", "archive", "unarchive"):
    acyclic.exempt_command(command, "it gives no existing item another parent")

for command in ("create", "show", "start", "reopen", "list", "set_priority", "journal", "edit", "add_label",
                "remove_label", "add_user", "assign", "block", "unblock", "set_parent", "archive", "unarchive"):
    closing.exempt_command(command, "it closes no item")

for command in ("show", "list", "set_priority", "journal", "edit", "add_label", "remove_label", "add_user", "assign",
                "block", "unblock", "archive", "unarchive"):
    complete.exempt_command(command, "it changes no state and no parent")
complete.exempt_command("start", "it starts only open items, and no item above an open one is done")
complete.exempt_command("close", "it is refused while a part is not done")
acyclic.exempt_command("search", "it gives no existing item another parent")
closing.exempt_command("search", "it closes no item")
complete.exempt_command("search", "it changes no state and no parent")

for command in ("set_estimate", "load"):
    acyclic.exempt_command(command, "it gives no existing item another parent")
    closing.exempt_command(command, "it closes no item")
    complete.exempt_command(command, "it changes no state and no parent")

for command in ("set_role", "protect"):
    acyclic.exempt_command(command, "it gives no existing item another parent")
    closing.exempt_command(command, "it closes no item")
    complete.exempt_command(command, "it changes no state and no parent")
