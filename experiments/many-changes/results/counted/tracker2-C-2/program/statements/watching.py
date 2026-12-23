"""Watching items and the inbox."""

from kit import STATEMENTS, standing, statement

ANN = {"do": "add_user", "user": "ann"}
BOB = {"do": "add_user", "user": "bob"}
CREATE = {"do": "create", "title": "a"}
WATCH = {"do": "watch", "item": 1, "user": "ann"}
UNWATCH = {**WATCH, "do": "unwatch"}
INBOX = {"do": "inbox", "user": "ann"}
CLOSE = {"do": "close", "item": 1}
REOPEN = {"do": "reopen", "item": 1}
START = {"do": "start", "item": 1}
OK = {"ok": True}
EMPTY = {"ok": True, "notices": []}


def rejected(code):
    return {"ok": False, "error": code}


BAD = rejected("bad_value")


def watch_of(item, user="ann"):
    return {**WATCH, "item": item, "user": user}


def told(run, commands):
    """The notices of ann after the commands, as pairs of item and field."""
    return [(notice["item"], notice["field"]) for notice in run([*commands, INBOX])[-1]["notices"]]


watching = statement(
    "watch",
    "Every user watches any number of items; at first none. `watch` with `item`, the number of an item, and `user`, "
    "the name of an existing user (see `unknown-user`; null is `bad_value`), makes that user watch that item, and "
    "`unwatch` with the same fields ends it; both answer with no further field. Watching what is watched already, and "
    "unwatching what is not watched, is accepted and changes nothing: one `unwatch` ends any number of `watch`. Items "
    "in every state can be watched, archived ones are refused (see `archived-is-refused`). Watching is no field of an "
    "item: `show` does not give it and no journal entry is written. The user need not be the one in `by`.")


@watching.case()
def twice_is_the_same_as_once(run):
    answers = run([ANN, CREATE, UNWATCH, WATCH, WATCH, CLOSE, INBOX, UNWATCH, UNWATCH, REOPEN, INBOX])
    assert answers[2:5] == [OK] * 3 and answers[7:9] == [OK] * 2
    assert answers[6] == answers[10] == {"ok": True, "notices": [{"item": 1, "field": "state"}]}


@watching.case()
def done_items_can_be_watched_and_every_user_watches_alone(run):
    answers = run([ANN, BOB, CREATE, CREATE, CLOSE, WATCH, watch_of(2, " bob "), REOPEN, INBOX,
                   {**INBOX, "user": "bob"}])
    assert answers[-2] == {"ok": True, "notices": [{"item": 1, "field": "state"}]}
    assert answers[-1] == EMPTY


inbox = statement(
    "inbox",
    "`inbox` with `user`, the name of an existing user (see `unknown-user`; null is `bad_value`), answers with exactly "
    "`notices`, a list of `{\"item\": <number>, \"field\": <name>}`, what that user was told (see `notices`). It is a "
    "list of things that happened (see `newest-first`): the notices of the last command come first. It can carry "
    "`first`. Reading takes nothing away and `inbox` changes nothing.")


@inbox.case()
def reading_takes_nothing_away(run):
    answers = run([ANN, CREATE, INBOX, WATCH, CLOSE, INBOX, INBOX])
    assert answers[2] == EMPTY
    assert answers[-1] == answers[-2] == {"ok": True, "notices": [{"item": 1, "field": "state"}]}


notices = standing(
    "notices",
    "Every entry written to the journal of an item (see `journalled`), by whatever command, also one added later, "
    "gives one notice with the item's number and the entry's `field` to every user who watches that item when it is "
    "written, except to the user whose name is the `by` of the command (white space around it dropped, see "
    "`journal-by`). Entries from before a `watch` give none, and `unwatch` keeps the notices already given. The "
    "notices of one command stand in the order of the item numbers, and those of one item in the order of its journal "
    "entries (the alphabetical order of the fields). Each command that `bulk` gives counts as a command of its own, "
    "with the `by` of the `bulk`, so the notices of a later one stand first. A refused command, also a refused `bulk` "
    "as a whole, gives none. In the program `record` in items.py does this, so no command does it itself.")


@notices.case("close", "reopen", "start", "watch", "unwatch", "inbox")
def only_what_happens_while_watching_is_told(run):
    commands = [ANN, CREATE, START, WATCH, CLOSE, UNWATCH, REOPEN]
    assert told(run, commands) == [(1, "state")]


@notices.case("set_priority", "set_estimate", "edit", "add_label", "remove_label", "assign", "archive", "unarchive",
              "set_parent", "block", "unblock", "add_sprint", "plan")
def every_entry_is_a_notice(run):
    changes = [{"do": "set_priority", "item": 1, "priority": 5}, {"do": "set_estimate", "item": 1, "hours": 2},
               {"do": "edit", "item": 1, "title": "b"}, {"do": "add_label", "item": 1, "label": "x"},
               {"do": "remove_label", "item": 1, "label": "x"}, {"do": "assign", "item": 1, "user": "ann"},
               {"do": "set_parent", "item": 1, "parent": 2}, {"do": "block", "item": 1, "blocker": 2},
               {"do": "unblock", "item": 1, "blocker": 2}, {"do": "add_sprint", "sprint": "may", "capacity": 9},
               {"do": "plan", "item": 1, "sprint": "may"}, CLOSE, {"do": "archive", "item": 1},
               {"do": "unarchive", "item": 1}]
    answers = run([ANN, CREATE, CREATE, WATCH, *changes, {"do": "journal", "item": 1}, INBOX])
    entries, given = answers[-2]["entries"], answers[-1]["notices"]
    assert len(entries) == 13
    assert given == [{"item": 1, "field": entry["field"]} for entry in entries]


@notices.case("merge", "block")
def several_items_stand_in_the_order_of_their_numbers(run):
    setup = [ANN, CREATE, CREATE, CREATE, {"do": "add_label", "item": 3, "label": "x"},
             {"do": "block", "item": 1, "blocker": 3}, watch_of(3), watch_of(2), watch_of(1)]
    merge = {"do": "merge", "item": 3, "into": 2}
    assert told(run, [*setup, merge]) == [(1, "blocked_by"), (2, "labels"), (3, "state")]


@notices.case("close_sprint")
def closing_a_sprint_tells_about_every_moved_item(run):
    plan = {"do": "plan", "sprint": "may"}
    setup = [ANN, {"do": "add_sprint", "sprint": "may", "capacity": 9}, CREATE, CREATE, {**plan, "item": 2},
             {**plan, "item": 1}, watch_of(2), watch_of(1)]
    assert told(run, [*setup, {"do": "close_sprint", "sprint": "may", "into": None}]) == [(1, "sprint"), (2, "sprint")]


@notices.case("create")
def what_a_command_reopens_is_told(run):
    assert told(run, [ANN, CREATE, CLOSE, WATCH, {**CREATE, "parent": 1}]) == [(1, "state")]


@notices.case("close", "reopen")
def the_giver_is_not_told(run):
    commands = [ANN, BOB, CREATE, WATCH, {**CLOSE, "by": " ann "}, {**REOPEN, "by": "bob"}, {**CLOSE, "by": "Ann"}]
    assert told(run, commands) == [(1, "state")] * 2


@notices.case("bulk", "watch")
def each_command_of_a_bulk_counts_for_itself(run):
    def bulk(numbers, do, **more):
        return {"do": "bulk", "items": numbers, "change": {"do": do}, **more}

    setup = [ANN, BOB, CREATE, CREATE, bulk([1, 2], "watch")]
    setup[-1]["change"]["user"] = "ann"
    assert told(run, [*setup, bulk([1, 2], "close")]) == [(2, "state"), (1, "state")]
    assert told(run, [*setup, bulk([1, 2], "close", by="ann")]) == []
    assert told(run, [*setup, bulk([1, 9], "close")]) == []


for name in ("show", "list", "search", "journal", "load", "sprint"):
    notices.exempt_command(name, "it only reads, so it causes no entry")
for name in ("set_role", "set_limit", "protect", "add_user"):
    notices.exempt_command(name, "it changes no item, so it causes no entry")


@STATEMENTS["answer-shape"].case("watch", "unwatch", "inbox")
def watching_answers_only_ok_notices_or_an_error(run):
    assert run([WATCH, ANN, CREATE, WATCH, UNWATCH, INBOX]) == [rejected("unknown_item"), OK,
                                                                {"ok": True, "item": 1}, OK, OK, EMPTY]


@STATEMENTS["one-line-each"].case("watch", "unwatch", "inbox")
def watching_gets_one_answer(run):
    assert [a["ok"] for a in run([INBOX, UNWATCH, ANN, CREATE, WATCH, INBOX])] == [False, False, True, True, True, True]


@STATEMENTS["in-memory"].case("watch", "unwatch", "inbox")
def watching_is_forgotten(run):
    run([ANN, CREATE, WATCH, CLOSE, UNWATCH])
    assert run([ANN, CREATE, CLOSE, INBOX])[-1] == EMPTY


@STATEMENTS["refused-changes-nothing"].case("watch", "unwatch", "inbox")
def refused_watching_changes_nothing(run):
    commands = [ANN, CREATE, WATCH, {**UNWATCH, "item": 2}, {**UNWATCH, "user": "bob"}, {**INBOX, "first": 0}, CLOSE]
    assert told(run, commands) == [(1, "state")]
    archived = [ANN, CREATE, CLOSE, {"do": "archive", "item": 1}, WATCH, {"do": "unarchive", "item": 1}, REOPEN]
    assert told(run, archived) == []


@STATEMENTS["error-order"].case("watch", "unwatch", "inbox")
def watching_checks_value_item_user_then_archived(run):
    away = [CREATE, CLOSE, {"do": "archive", "item": 1}]
    for command in (WATCH, UNWATCH):
        answers = run([*away, {**command, "item": 9, "user": ""}, {**command, "item": 9}, command, ANN, command])
        assert [a.get("error") for a in answers[3:]] == ["bad_value", "unknown_item", "unknown_user", None, "archived"]
    assert run([{**INBOX, "first": 0}])[-1] == BAD


@STATEMENTS["unknown-item"].case("watch", "unwatch")
def watching_a_missing_number_is_unknown(run):
    commands = [{**command, "item": number} for command in (WATCH, UNWATCH) for number in (0, -1, 2)]
    assert run([ANN, CREATE, *commands])[2:] == [rejected("unknown_item")] * 6


@STATEMENTS["unknown-user"].case("watch", "unwatch", "inbox")
def only_added_users_watch(run):
    for command in (WATCH, UNWATCH, INBOX):
        answers = run([ANN, CREATE, {**command, "user": "Ann"}, {**command, "user": None}, {**command, "user": 1},
                       {**command, "user": " "}, {**command, "user": " ann "}])
        assert answers[2:6] == [rejected("unknown_user")] + [BAD] * 3 and answers[6]["ok"]


@STATEMENTS["first"].case("inbox")
def first_cuts_the_notices(run):
    commands = [ANN, CREATE, CREATE, WATCH, watch_of(2), CLOSE, {**CLOSE, "item": 2}, {**INBOX, "first": 1}]
    assert run(commands)[-1]["notices"] == [{"item": 2, "field": "state"}]


@STATEMENTS["newest-first"].case("inbox")
def the_later_notice_comes_first(run):
    commands = [ANN, CREATE, CREATE, WATCH, watch_of(2), {**CLOSE, "item": 2}, CLOSE]
    assert told(run, commands) == [(1, "state"), (2, "state")]


@STATEMENTS["journalled"].case("watch", "unwatch", "inbox")
def watching_writes_nothing(run):
    assert run([ANN, CREATE, WATCH, INBOX, UNWATCH, {"do": "journal", "item": 1}])[-1]["entries"] == []


@STATEMENTS["show-every-field"].case("watch", "unwatch")
def watching_is_no_field(run):
    answers = run([ANN, CREATE, {"do": "show", "item": 1}, WATCH, {"do": "show", "item": 1}, UNWATCH,
                   {"do": "show", "item": 1}])
    assert answers[2] == answers[4] == answers[6]


@STATEMENTS["archived-is-refused"].case("watch", "unwatch")
def an_archived_item_is_not_watched(run):
    answers = run([ANN, CREATE, WATCH, CLOSE, {"do": "archive", "item": 1}, WATCH, UNWATCH])
    assert answers[-2:] == [rejected("archived")] * 2


@STATEMENTS["archived-is-hidden"].case("inbox", "archive")
def the_inbox_keeps_what_happened_to_archived_items(run):
    commands = [ANN, CREATE, WATCH, CLOSE, {"do": "archive", "item": 1}]
    assert told(run, commands) == [(1, "archived"), (1, "state")]


@STATEMENTS["protection"].case("watch", "unwatch", "inbox")
def guests_may_watch_and_everybody_may_read_the_inbox(run):
    setup = [ANN, BOB, {"do": "set_role", "user": "bob", "role": "guest"}, CREATE, {"do": "protect", "on": True}]
    for command in (WATCH, UNWATCH):
        commands = [command, {**command, "by": "eve"}, {**command, "by": "bob"}, {**command, "by": " ann "}]
        assert run([*setup, *commands])[len(setup):] == [rejected("not_allowed")] * 2 + [OK] * 2
    assert run([*setup, INBOX, {**INBOX, "by": "eve"}])[len(setup):] == [EMPTY] * 2


@STATEMENTS["bulk-takes-item-commands"].case("watch", "unwatch", "bulk")
def watching_can_be_given_by_bulk(run):
    def bulk(do):
        return {"do": "bulk", "items": [1, 2], "change": {"do": do, "user": "ann"}}

    assert run([ANN, CREATE, CREATE, bulk("watch"), bulk("unwatch")])[-2:] == [OK] * 2


@STATEMENTS["bulk-takes-item-commands"].case("inbox", "bulk")
def bulk_does_not_read_the_inbox(run):
    bulk = {"do": "bulk", "items": [1], "change": INBOX}
    assert run([ANN, CREATE, bulk])[-1] == BAD


for names, statements in {
        ("watch", "unwatch", "inbox"): {
            "names": "it adds nothing under a new name",
            "set-answers-before": "its name does not begin with set_",
            "percentages": "its answer has no percentage",
            "item-lists": "its answer has no list of items",
            "label-form": "it carries no label",
            "blocked": "it changes no state",
            "no-cycles": "it makes no item wait",
            "done-takes-no-blocker": "it gives no item a blocker",
            "no-part-cycles": "it sets no parent",
            "open-parts": "it changes no state to done",
            "reopen-over-open-parts": "it cannot leave a done item with a part that is not done",
            "archived-counts-as-done": "it does not ask whether a blocker or part is done",
            "done-hours-count-nowhere": "its answer has no sum of hours and it has no limit on them",
            "too-much-work": "it makes no item doing and gives no user a doing item",
            "unknown-sprint": "it names no sprint",
            "sprint-full": "it cannot raise the hours of a sprint",
            "journal-by": "it causes no entry",
        },
        ("watch", "unwatch"): {
            "first": "it changes something",
            "newest-first": "its answer has no list of things that happened",
            "archived-is-hidden": "its answer has no list of items, count or sum",
        },
        ("inbox",): {
            "unknown-item": "it names no item",
            "show-every-field": "it changes no field",
            "archived-is-refused": "it names and changes no item",
        },
}.items():
    for name, reason in statements.items():
        for command in names:
            STATEMENTS[name].exempt_command(command, reason)
