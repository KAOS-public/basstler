"""Items that wait for other items."""

from kit import standing, statement

CREATE = {"do": "create", "title": "Paint the door"}
OK = {"ok": True}


def on(do, item):
    return {"do": do, "item": item}


def block(item, blocker):
    return {"do": "block", "item": item, "blocker": blocker}


def unblock(item, blocker):
    return {"do": "unblock", "item": item, "blocker": blocker}


def refusal(code):
    return {"ok": False, "error": code}


blocking = statement(
    "block_and_unblock",
    "Each item has the field `blocked_by`, the list of the numbers of the items it waits for, smallest first, each once, "
    "at first empty. `block` with `item` and `blocker`, two item numbers, puts `blocker` into the list of `item`; `unblock` with "
    "the same fields takes it out, whatever the state of `item` (but see `no_new_blocker_when_done`) and of `blocker`. "
    "Blocking with a number that is in the list, or unblocking one that is not, is accepted and changes nothing. If "
    "`item` or `blocker` is a number without an item, the command is refused with `unknown_item`. A change of state keeps "
    "the list.",
)


@blocking.case()
def blockers_are_sorted_and_each_stands_once(run):
    answers = run([*[CREATE] * 12, on("show", 1), block(1, 11), block(1, 2), block(1, 9), block(1, 2), on("show", 1),
                   unblock(1, 9), unblock(1, 9), unblock(1, 3), on("show", 1), on("show", 2)])[12:]
    assert [answers[i]["blocked_by"] for i in (0, 5, 9, 10)] == [[], [2, 9, 11], [2, 11], []]
    assert [answers[i] for i in (4, 7, 8)] == [OK] * 3


@blocking.case()
def works_on_started_items_and_with_done_blockers_and_is_kept(run):
    answers = run([CREATE, CREATE, CREATE, on("start", 1), on("close", 2), block(1, 2), block(1, 3), unblock(1, 3),
                   on("close", 1), on("show", 1), on("reopen", 1), on("show", 1)])
    assert answers[5:8] == [OK] * 3
    assert [answers[9]["blocked_by"], answers[11]["blocked_by"]] == [[2], [2]]


@blocking.case()
def numbers_without_an_item_are_unknown(run):
    commands = [command(*pair) for command in (block, unblock) for n in (0, -1, 3) for pair in ((n, 1), (1, n))]
    assert run([CREATE, CREATE, *commands])[2:] == [refusal("unknown_item")] * len(commands)


done = statement(
    "no_new_blocker_when_done",
    "`block` on an `item` that is `done`, with a `blocker` that is not yet in its `blocked_by`, is refused with "
    "`wrong_state`. With a `blocker` that is in the list it is accepted and changes nothing, and `unblock` works on a done "
    "item.",
)


@done.case()
def done_items_keep_and_lose_but_do_not_gain_blockers(run):
    answers = run([CREATE, CREATE, CREATE, block(1, 2), on("close", 2), on("close", 1), block(1, 3), block(1, 2),
                   on("show", 1), unblock(1, 2), on("show", 1)])
    assert answers[6] == refusal("wrong_state")
    assert answers[7] == answers[9] == OK
    assert [answers[8]["blocked_by"], answers[10]["blocked_by"]] == [[2], []]


waiting = standing(
    "blocked_items_do_not_advance",
    "As long as an item waits for an item (one in its `blocked_by`) that is not `done`, no command, also none added "
    "later, may change its state to `doing` or `done`: it is refused with `blocked`. Only the items in its own list "
    "count, not what those wait for. Blocking changes no state: a `doing` item stays `doing` when it is blocked, and a "
    "`done` item stays `done` when a blocker is reopened, unless that blocker is also one of its parts (see "
    "`done_items_have_only_done_parts`). Design: `_move` in `commands.py` makes every change of state that a command "
    "asks for.",
)


@waiting.case("start", "close")
def waits_until_every_blocker_is_done(run):
    answers = run([CREATE, CREATE, CREATE, block(1, 2), block(1, 3), on("start", 1), on("close", 1), on("close", 2),
                   on("start", 1), on("close", 3), on("start", 1), on("close", 1)])
    assert [answers[i] for i in (5, 6, 8)] == [refusal("blocked")] * 3
    assert answers[10:] == [OK] * 2


@waiting.case("start", "close")
def only_direct_blockers_count(run):
    answers = run([CREATE, CREATE, CREATE, block(2, 3), on("close", 3), on("close", 2), on("reopen", 3),
                   block(1, 2), on("start", 1), on("close", 1)])
    assert answers[-2:] == [OK] * 2


@waiting.case("block", "unblock", "reopen")
def blocking_and_reopening_change_no_other_state(run):
    answers = run([CREATE, CREATE, on("start", 1), block(1, 2), on("show", 1), on("close", 2), on("close", 1),
                   on("reopen", 2), on("show", 1), on("reopen", 1), on("show", 1), on("start", 1), unblock(1, 2),
                   on("start", 1)])
    assert [answers[i]["state"] for i in (4, 8, 10)] == ["doing", "done", "open"]
    assert answers[9] == answers[13] == OK
    assert answers[11] == refusal("blocked")


acyclic = standing(
    "no_item_waits_for_itself",
    "No item may wait for itself, directly or over other items, whether those are done or not. A command, also one "
    "added later, that would bring this about is refused with `cycle`. Design: `_add_blocker` in `commands.py` adds "
    "every blocker.",
)


@acyclic.case("block")
def direct_and_indirect_cycles_are_refused(run):
    answers = run([CREATE, CREATE, CREATE, block(1, 1), block(1, 2), block(2, 1), block(2, 3), on("close", 3),
                   block(3, 1), on("reopen", 3), block(3, 1), block(1, 3), unblock(2, 3), block(3, 1)])
    assert [answers[i] for i in (3, 5, 10)] == [refusal("cycle")] * 3
    assert answers[8] == refusal("wrong_state")
    assert answers[11] == OK
    assert answers[13] == refusal("cycle")


for command in ("create", "show", "list", "set_priority", "journal", "edit", "add_label", "remove_label", "add_user",
                "assign", "set_parent", "archive", "unarchive"):
    waiting.exempt_command(command, "it changes no state to `doing` or `done`")

for command in ("create", "show", "start", "close", "reopen", "list", "set_priority", "journal", "edit", "add_label",
                "remove_label", "add_user", "assign", "unblock", "set_parent", "archive", "unarchive"):
    acyclic.exempt_command(command, "it adds no blocker")
waiting.exempt_command("search", "it changes no state to `doing` or `done`")
acyclic.exempt_command("search", "it adds no blocker")

for command in ("set_estimate", "load"):
    waiting.exempt_command(command, "it changes no state to `doing` or `done`")
    acyclic.exempt_command(command, "it adds no blocker")

for command in ("set_role", "protect"):
    waiting.exempt_command(command, "it changes no state to `doing` or `done`")
    acyclic.exempt_command(command, "it adds no blocker")
