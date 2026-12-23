from kit import standing, statement


def created(count):
    return [{"do": "create", "title": "a"} for _ in range(count)]


def block(item, blocker):
    return {"do": "block", "item": item, "blocker": blocker}


blocking = statement(
    "blocking",
    "Every item has the field `blocked_by`, the list of the numbers of the items it waits for, different and smallest "
    "first, empty for a new item. `block` with `item` and `blocker` says that `item` waits for the item `blocker`: it adds it "
    "to that list. `unblock` with `item` and `blocker` takes it out of it, in every state. Blocking what already blocks "
    "(also on a done item) or unblocking what does not block is accepted and changes nothing. Both `item` and `blocker` "
    "must be items that exist: a missing or unknown one is refused with `unknown_item`, also in `unblock`.")


@blocking.case()
def blockers_are_a_sorted_set(run):
    answers = run([*created(3), block(1, 3), block(1, 2), block(1, 3), {"do": "show", "item": 1},
                   {"do": "close", "item": 1 + 1}, {"do": "close", "item": 3}, {"do": "close", "item": 1},
                   block(1, 2), {"do": "unblock", "item": 1, "blocker": 3}, {"do": "unblock", "item": 1, "blocker": 3},
                   {"do": "show", "item": 1}])
    assert all(a["ok"] for a in answers)
    assert answers[6]["blocked_by"] == [2, 3]
    assert answers[-1]["blocked_by"] == [2]


no_new_blocker_when_done = statement(
    "no_new_blocker_when_done",
    "An item that is done cannot be given a new blocker (one not yet in its `blocked_by`), whatever the state of that "
    "blocker: `wrong_state`. An item that is open or doing can; one that is doing stays doing. The one exception is "
    "`merge` (see `merging`), which moves a done item's waiting from one item to the other.")


@no_new_blocker_when_done.case()
def only_a_done_item_gets_no_new_blocker(run):
    answers = run([*created(3), {"do": "close", "item": 1}, {"do": "close", "item": 2}, block(1, 2),
                   {"do": "start", "item": 3}, block(3, 1), {"do": "show", "item": 3}])
    assert answers[5] == {"ok": False, "error": "wrong_state"}
    assert answers[7] == {"ok": True}
    assert (answers[8]["state"], answers[8]["blocked_by"]) == ("doing", [1])


waiting = standing(
    "waiting",
    "As long as an item waits for an item (one in its `blocked_by`) that is not done, no command, also none added "
    "later, may change its state to `done`: it is refused with `blocked`. Waiting does not keep it from being `doing`: "
    "it can be started, and stays `doing` when it gets a blocker. Only the items it waits for directly count. Other "
    "changes are allowed, also to `open`; a blocker that is reopened blocks again but leaves the state of the items "
    "waiting for it as it is (unless they become open by `done_parts`). What an item waits for is what it waits for "
    "after the command: `merge` can close a waiting item because it takes its blockers away.")


@waiting.case("start", "close", "block", "unblock")
def a_waiting_item_is_started_but_not_closed(run):
    answers = run([*created(2), block(1, 2), {"do": "start", "item": 1}, {"do": "close", "item": 1},
                   {"do": "start", "item": 2}, {"do": "close", "item": 1}, {"do": "show", "item": 1},
                   {"do": "unblock", "item": 1, "blocker": 2}, {"do": "start", "item": 1}])
    assert answers[3] == {"ok": True}
    assert [answers[i]["error"] for i in (4, 6)] == ["blocked"] * 2
    assert answers[7]["state"] == "doing"
    assert answers[9] == {"ok": False, "error": "wrong_state"}


@waiting.case("close", "reopen")
def only_direct_blockers_that_are_not_done_block(run):
    answers = run([*created(3), block(2, 3), {"do": "close", "item": 3}, {"do": "close", "item": 2}, block(1, 2),
                   {"do": "reopen", "item": 3}, {"do": "close", "item": 1}, {"do": "reopen", "item": 1},
                   {"do": "reopen", "item": 2}, {"do": "close", "item": 1}, {"do": "show", "item": 1}])
    assert all(a["ok"] for a in answers[:-2])
    assert answers[-2] == {"ok": False, "error": "blocked"}
    assert answers[-1]["state"] == "open"


for name in ("show", "list", "journal", "set_priority", "edit", "add_label", "remove_label", "add_user",
             "assign"):
    waiting.exempt_command(name, "it changes no state of an existing item")
for name in ("create", "set_parent"):
    waiting.exempt_command(name, "it changes no state to `done`")


no_cycle = standing(
    "no_cycle",
    "No item may, directly or over other items, wait for itself, whatever the states of the items: a command that "
    "would make it so is refused with `cycle`.")


@no_cycle.case("block")
def no_item_waits_for_itself(run):
    answers = run([*created(3), block(1, 1), block(1, 2), block(2, 3), block(2, 1), block(3, 1), block(1, 3),
                   {"do": "show", "item": 3}])
    assert [a.get("error") for a in answers[3:-1]] == ["cycle", None, None, "cycle", "cycle", None]
    assert answers[-1]["blocked_by"] == []


@no_cycle.case("block", "unblock")
def a_done_item_on_the_way_still_makes_a_cycle(run):
    answers = run([*created(2), block(1, 2), {"do": "close", "item": 2}, block(2, 1),
                   {"do": "reopen", "item": 2}, block(2, 1), {"do": "unblock", "item": 1, "blocker": 2}, block(2, 1)])
    assert [a.get("error") for a in answers[4:]] == ["wrong_state", None, "cycle", None, None]


for name in ("create", "show", "start", "close", "reopen", "list", "journal", "set_priority", "edit", "add_label",
             "remove_label", "add_user", "assign", "unblock", "set_parent"):
    no_cycle.exempt_command(name, "it adds no blocker")

waiting.exempt_command("search", "it changes no state of an existing item")
no_cycle.exempt_command("search", "it adds no blocker")

for name in ("archive", "unarchive"):
    waiting.exempt_command(name, "it changes no state")
    no_cycle.exempt_command(name, "it adds no blocker")

for name in ("set_estimate", "load"):
    waiting.exempt_command(name, "it changes no state")
    no_cycle.exempt_command(name, "it adds no blocker")

for name in ("set_role", "protect"):
    waiting.exempt_command(name, "it changes no item")
    no_cycle.exempt_command(name, "it adds no blocker")

waiting.exempt_command("set_limit", "it changes no item")
no_cycle.exempt_command("set_limit", "it adds no blocker")


@waiting.case("merge")
def merge_closes_only_after_taking_the_blockers_away(run):
    answers = run([*created(3), block(1, 3), {"do": "merge", "item": 1, "into": 2}, {"do": "show", "item": 1}])
    assert (answers[-1]["state"], answers[-1]["blocked_by"]) == ("done", [])


@no_cycle.case("merge")
def a_merge_makes_no_item_wait_for_itself(run):
    # 2 waits for 1 directly, 4 waits for 1 over 3
    answers = run([*created(4), block(2, 1), block(4, 3), block(3, 1), {"do": "merge", "item": 1, "into": 2},
                   {"do": "merge", "item": 1, "into": 4}])
    assert [a.get("error") for a in answers[-2:]] == ["cycle", "cycle"]



def bulk(items, name, **fields):
    return {"do": "bulk", "items": items, "change": {"do": name, **fields}}


@waiting.case("bulk")
def a_bulk_does_not_get_around_blocking(run):
    answers = run([*created(2), block(1, 2), bulk([1], "close")])
    assert answers[-1] == {"ok": False, "error": "blocked", "item": 1}


@no_cycle.case("bulk")
def a_bulk_makes_no_cycle(run):
    answers = run([*created(2), bulk([1, 2], "block", blocker=1)])
    assert answers[-1] == {"ok": False, "error": "cycle", "item": 1}
