"""Items that are put away."""

from kit import standing, statement

CREATE = {"do": "create", "title": "Paint the door"}
OK = {"ok": True}
ARCHIVED = {"ok": False, "error": "archived"}
WRONG_STATE = {"ok": False, "error": "wrong_state"}
UNKNOWN = {"ok": False, "error": "unknown_item"}


def on(do, item=1, **fields):
    return {"do": do, "item": item, **fields}


def child(parent):
    return {**CREATE, "parent": parent}


# Item 1 is archived.
PUT_AWAY = [CREATE, on("close"), on("archive")]


def looks(*numbers):
    return [on(do, n) for n in numbers for do in ("show", "journal")]


def refused_without_change(run, setup, commands, numbers=(1,)):
    """Each command is answered with `archived`, and the items `numbers` and their journals stay as they were."""
    before = looks(*numbers)
    answers = run([*setup, *before, *commands, *before])[len(setup):]
    assert answers[len(before):-len(before)] == [ARCHIVED] * len(commands)
    assert answers[-len(before):] == answers[:len(before)]


archiving = statement(
    "archive_and_unarchive",
    "Each item has the field `archived`, `true` or `false`, at first `false`. `archive` with `item` sets it to `true`; "
    "the item must be `done`, otherwise `wrong_state`. `unarchive` with `item` sets it back to `false`; on an item that "
    "is not archived it is refused with `wrong_state`. Neither changes anything else. Both refuse a number without an "
    "item with `unknown_item`. (`archive` on an archived item is refused with `archived`.)",
)


@archiving.case()
def only_done_items_are_archived_and_brought_back(run):
    answers = run([CREATE, on("unarchive"), on("archive"), on("start"), on("archive"), on("close"), on("show"),
                   on("archive"), on("show"), on("unarchive"), on("show"), on("unarchive")])
    assert [answers[i] for i in (1, 2, 4, 11)] == [WRONG_STATE] * 4
    assert answers[7] == answers[9] == OK
    assert answers[8] == {**answers[6], "archived": True}
    assert answers[10] == answers[6]


@archiving.case()
def numbers_without_an_item_are_unknown(run):
    commands = [on(do, n) for do in ("archive", "unarchive") for n in (0, -1, 2)]
    assert run([CREATE, *commands])[1:] == [UNKNOWN] * len(commands)


done = statement(
    "archived_counts_as_done",
    "An archived item stays `done`. For the items that wait for it, and for the item it is a part of, it counts as done: "
    "they can be started and closed. `blocked_by` and `parent` of other items keep its number.",
)


@done.case()
def waiting_items_and_the_whole_go_on(run):
    answers = run([CREATE, CREATE, child(1), on("block", blocker=2), on("close", 2), on("close", 3), on("archive", 2),
                   on("archive", 3), on("start"), on("close"), on("show"), on("show", 3)])
    assert answers[8:10] == [OK] * 2
    assert [answers[10]["blocked_by"], answers[11]["parent"]] == [[2], 1]


hidden = standing(
    "archived_items_are_in_no_list",
    "An archived item appears in no list, search, count or sum of any answer, also not in those of commands added later; "
    "only `show` and `journal` still give it (the fields `blocked_by` and `parent` of other items, and their journals, "
    "keep its number). After `unarchive` it appears again. Design: `Items.all` in `items.py` leaves archived items out, "
    "and every list, count and sum is made from it.",
)


@hidden.case("list", "search", "archive", "unarchive")
def lists_and_searches_leave_it_out_until_it_is_back(run):
    lists = [{"do": "list"}, {"do": "list", "state": "done"}, {"do": "search"}, {"do": "search", "text": "door"},
             {"do": "search", "state": "done"}, {"do": "search", "assignee": None}]
    answers = run([*PUT_AWAY, *lists, on("unarchive"), *lists])
    assert [a["items"] for a in answers[3:9]] == [[]] * 6
    assert [[i["item"] for i in a["items"]] for a in answers[-6:]] == [[1]] * 6


for command in ("create", "start", "close", "reopen", "set_priority", "edit", "add_label", "remove_label", "add_user",
                "assign", "block", "unblock", "set_parent"):
    hidden.exempt_command(command, "its answer holds no list, count or sum of items")
hidden.exempt_command("show", "it still gives an archived item")
hidden.exempt_command("journal", "it still gives an archived item")


untouched = standing(
    "archived_items_are_not_changed",
    "Except for `unarchive`, every command, also one added later, that names an archived item (in any field, also when "
    "it would change nothing) or would change it in any way (also by opening it because of an unfinished part further "
    "down) is refused with `archived`. `show` and `journal` only read and are accepted. Taking a part away from an "
    "archived item (`set_parent` on the part) does not change it. Design: `Items.changeable`, `require_unarchived` and "
    "`require_reopenable` in `items.py` refuse.",
)


@untouched.case("start", "close", "reopen", "set_priority", "edit", "add_label", "remove_label", "assign", "archive")
def commands_on_the_item_are_refused(run):
    commands = [on("start"), on("close"), on("reopen"), on("archive"), on("set_priority", priority=3),
                on("set_priority", priority=1), on("edit", title="x"), on("edit", title="Paint the door"),
                on("add_label", label="a"), on("remove_label", label="a"), on("assign", user=None),
                on("assign", user="ann")]
    refused_without_change(run, [*PUT_AWAY, {"do": "add_user", "user": "ann"}], commands)


@untouched.case("block", "unblock", "set_parent", "create")
def commands_naming_it_in_another_field_are_refused(run):
    setup = [CREATE, CREATE, on("block", 2, blocker=1), on("close"), on("archive")]
    commands = [on("block", blocker=2), on("block", 2, blocker=1), on("unblock", 2, blocker=1), on("unblock", blocker=2),
                on("set_parent", parent=None), on("set_parent", parent=2), on("set_parent", 2, parent=1), child(1)]
    refused_without_change(run, setup, commands, (1, 2))


# 1 is archived and holds 2, which holds 3; 4 is open.
TREE = [CREATE, child(1), child(2), CREATE, on("close", 3), on("close", 2), on("close"), on("archive")]


@untouched.case("reopen", "create", "set_parent")
def nothing_below_may_open_it(run):
    commands = [on("reopen", 2), on("reopen", 3), child(2), child(3), on("set_parent", 4, parent=3)]
    refused_without_change(run, TREE, commands, (1, 2, 3, 4))
    assert run([*TREE, child(3), CREATE])[-1] == {"ok": True, "item": 5}


@untouched.case("set_parent")
def parts_that_do_not_open_it_may_come_and_go(run):
    answers = run([*TREE, CREATE, on("close", 5), on("set_parent", 5, parent=3), on("set_parent", 2, parent=None),
                   on("reopen", 3), on("show")])
    assert answers[-4:-1] == [OK] * 3
    assert [answers[-1]["state"], answers[-1]["archived"]] == ["done", True]


@untouched.case("unarchive", "show", "journal")
def reading_and_bringing_back_are_accepted(run):
    answers = run([*PUT_AWAY, *looks(1), on("unarchive"), on("reopen")])
    assert [a["ok"] for a in answers[3:]] == [True] * 4


for command in ("list", "search", "add_user"):
    untouched.exempt_command(command, "it names no item and changes none")


@hidden.case("load")
def the_load_leaves_it_out(run):
    # An archived item is done, so it is left out of the load for that reason too.
    load = {"do": "load", "user": "ann"}
    answers = run([{"do": "add_user", "user": "ann"}, CREATE, on("assign", user="ann"),
                   on("set_estimate", hours=5), on("close"), on("archive"), load])
    assert answers[-1] == {"ok": True, "hours": 0, "count": 0}


@untouched.case("set_estimate")
def its_estimate_cannot_be_set(run):
    refused_without_change(run, PUT_AWAY, [on("set_estimate", hours=0), on("set_estimate", hours=3)])


hidden.exempt_command("set_estimate", "its answer holds no list, count or sum of items")
untouched.exempt_command("load", "it names no item and changes none")

for command in ("set_role", "protect"):
    hidden.exempt_command(command, "its answer holds no list, count or sum of items")
    untouched.exempt_command(command, "it names no item and changes none")
