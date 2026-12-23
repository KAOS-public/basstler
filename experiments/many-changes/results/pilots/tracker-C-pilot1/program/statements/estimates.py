"""Estimates of items and the load of users."""

from kit import statement

CREATE = {"do": "create", "title": "Paint the door"}
SHOW = {"do": "show", "item": 1}
OK = {"ok": True}
BAD = {"ok": False, "error": "bad_value"}
ADD_ANN = {"do": "add_user", "user": "ann"}
LOAD = {"do": "load", "user": "ann"}


def estimate(hours, item=1):
    return {"do": "set_estimate", "item": item, "hours": hours}


def assign(item, user="ann"):
    return {"do": "assign", "item": item, "user": user}


def on(do, item):
    return {"do": do, "item": item}


def loaded(hours, count):
    return {"ok": True, "hours": hours, "count": count}


setting = statement(
    "set_estimate",
    "Each item has the field `estimate`, a whole number of hours, 0 at first. `set_estimate` with `item` and `hours` "
    "sets it, whatever the state of the item. A change of state keeps it. A number without an item is refused with "
    "`unknown_item`.",
)


@setting.case()
def sets_in_every_state_and_is_kept(run):
    answers = run([CREATE, SHOW, estimate(5), SHOW, on("start", 1), estimate(7), on("close", 1), SHOW, estimate(0),
                   SHOW, estimate(10**12), on("reopen", 1), SHOW])
    assert [answers[i]["estimate"] for i in (1, 3, 7, 9, 12)] == [0, 5, 7, 0, 10**12]
    assert [answers[i] for i in (2, 5, 8, 10)] == [OK] * 4


@setting.case()
def numbers_without_an_item_are_unknown(run):
    commands = [estimate(1, n) for n in (0, -1, 2)]
    assert run([CREATE, *commands])[1:] == [{"ok": False, "error": "unknown_item"}] * len(commands)


values = statement(
    "estimate_value",
    "The `hours` of `set_estimate` must be a JSON number written without fraction or exponent, at least 0, with no upper "
    "limit. Any other value (such as -1, 2.0, `\"2\"`, `true`, `null`) and a missing `hours` are refused with "
    "`bad_value`.",
)


@values.case()
def other_values_are_refused(run):
    others = [-1, 2.0, 2.5, "2", True, False, None, [2], {}]
    commands = [*(estimate(v) for v in others), {"do": "set_estimate", "item": 1}]
    answers = run([CREATE, *commands, SHOW])
    assert answers[1:-1] == [BAD] * len(commands)
    assert answers[-1]["estimate"] == 0


load = statement(
    "load_of_a_user",
    "`load` with `user` answers `hours`, the sum of the `estimate` of all items that are assigned to that user and are "
    "not `done` (`open` or `doing`, also blocked ones and parts as well as the items they are parts of, each with its "
    "own estimate only), and `count`, the number of these items, those with estimate 0 included. Without such items "
    "both are 0.",
)


@load.case()
def sums_the_unfinished_items_of_that_user(run):
    setup = [ADD_ANN, {"do": "add_user", "user": "bob"}, *[CREATE] * 6,
             *(estimate(h, n) for n, h in enumerate((1, 2, 4, 8, 16), 1)),
             *(assign(n) for n in (1, 2, 3, 6)), assign(4, "bob"),
             on("start", 2), on("close", 3), {"do": "block", "item": 1, "blocker": 2},
             {"do": "set_parent", "item": 2, "parent": 1}]
    answers = run([LOAD, *setup, LOAD, {**LOAD, "user": "bob"}, on("reopen", 3), LOAD, assign(1, None), LOAD])
    assert answers[0] == {"ok": False, "error": "unknown_user"}
    assert [answers[i] for i in (-6, -5, -3, -1)] == [loaded(3, 3), loaded(8, 1), loaded(7, 4), loaded(6, 3)]
