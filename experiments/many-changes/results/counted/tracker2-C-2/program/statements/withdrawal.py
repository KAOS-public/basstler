"""Removing users."""

from kit import STATEMENTS, standing, statement

ANN = {"do": "add_user", "user": "ann"}
BOB = {"do": "add_user", "user": "bob"}
REMOVE = {"do": "remove_user", "user": "ann"}
CREATE = {"do": "create", "title": "a"}
ASSIGN = {"do": "assign", "item": 1, "user": "ann"}
START = {"do": "start", "item": 1}
CLOSE = {"do": "close", "item": 1}
REOPEN = {"do": "reopen", "item": 1}
ARCHIVE = {"do": "archive", "item": 1}
UNARCHIVE = {"do": "unarchive", "item": 1}
SHOW = {"do": "show", "item": 1}
JOURNAL = {"do": "journal", "item": 1}
WATCH = {"do": "watch", "item": 1, "user": "ann"}
INBOX = {"do": "inbox", "user": "ann"}
LOAD = {"do": "load", "user": "ann"}
MINE = {"do": "search", "assignee": "ann"}
LIMIT = {"do": "set_limit", "user": "ann", "limit": 1}
OK = {"ok": True}
BAD = {"ok": False, "error": "bad_value"}
NO_USER = {"ok": False, "error": "unknown_user"}
FULL = {"ok": False, "error": "too_much_work"}
# Item 1 was ann's when it was archived; then ann was removed.
LEFT = [ANN, CREATE, ASSIGN, CLOSE, ARCHIVE, REMOVE]


remove_user = statement(
    "remove-user",
    "`remove_user` with `user`, the name of an existing user (see `unknown-user`; null and a missing `user` are "
    "`bad_value`), removes that user and answers with no further field. Every item of that user that is not "
    "archived, in every state, is then assigned to nobody (`assignee` null, journalled like any change); archived "
    "items stay as they are, their `assignee` too. What the user watched, the inbox, the role and the limit are "
    "gone. Afterwards the name is unknown, and `add_user` can use it again for a new user (a `member`, without "
    "limit, watching nothing, with an empty inbox and no items; see `removed-user-leaves-nothing`). What the journals "
    "and other users' inboxes say stays. Any user can be removed, also the one in `by` and the last `member`.")


@remove_user.case()
def items_of_every_state_go_to_nobody(run):
    items = [{**ASSIGN, "item": n} for n in (1, 2, 3)]
    shows = [{**SHOW, "item": n} for n in (1, 2, 3, 4)]
    answers = run([ANN, BOB, CREATE, CREATE, CREATE, CREATE, *items, {**ASSIGN, "item": 4, "user": "bob"},
                   {**START, "item": 2}, {**CLOSE, "item": 3}, REMOVE, *shows])
    assert [a["assignee"] for a in answers[-4:]] == [None, None, None, "bob"]
    assert [a["state"] for a in answers[-4:]] == ["open", "doing", "done", "open"]


@remove_user.case()
def an_archived_item_stays_as_it_is(run):
    setup = [ANN, CREATE, ASSIGN, CLOSE, ARCHIVE]
    answers = run([*setup, SHOW, JOURNAL, REMOVE, SHOW, JOURNAL, UNARCHIVE, SHOW])
    assert answers[5:7] == answers[8:10] and answers[-1]["assignee"] == "ann"


@remove_user.case()
def the_name_is_free_for_a_user_with_nothing(run):
    guest = {"do": "set_role", "user": "ann", "role": "guest"}
    again = [REMOVE, INBOX, REMOVE, ANN, INBOX, LOAD, {**LIMIT, "limit": None}, {**guest, "role": "member"}]
    answers = run([ANN, CREATE, ASSIGN, WATCH, guest, LIMIT, CLOSE, *again, REOPEN, INBOX])[7:]
    assert answers[:4] == [OK, NO_USER, NO_USER, OK]
    assert answers[4] == answers[-1] == {"ok": True, "notices": []}
    assert answers[5] == {"ok": True, "hours": 0, "count": 0, "share": 100}
    assert answers[6:8] == [{"ok": True, "before": None}, {"ok": True, "before": "member"}]


removed_leaves_nothing = standing(
    "removed-user-leaves-nothing",
    "A new user with the name of a removed one has nothing of the old one, for every command, also one added later. "
    "An archived item keeps the removed name as its `assignee`, but it is no user's item, also after `unarchive`: no "
    "`load`, `search` for an assignee (null finds only items whose `assignee` is null), count or limit takes it for "
    "anyone, and it has no limit of its own, so it can be reopened and started. `assign` with the name of the new "
    "user makes it theirs (without a journal entry, as `assignee` reads the same; `too-much-work` applies). Anything "
    "that a later command keeps for a user is removed with the user. In the program `remove_user` in items.py takes "
    "away what a user has, and a command asks `holder_of` there, never `assignee`, whose item it is, and sets an "
    "assignee only with `assign` there.")


@removed_leaves_nothing.case("load", "search", "remove_user", "add_user", "unarchive", "reopen")
def the_new_user_does_not_get_the_old_archived_item(run):
    answers = run([*LEFT, ANN, UNARCHIVE, REOPEN, LOAD, MINE, {**MINE, "assignee": None}, SHOW])
    assert answers[-4] == {"ok": True, "hours": 0, "count": 0, "share": 100}
    assert answers[-3] == answers[-2] == {"ok": True, "items": []}
    assert answers[-1]["assignee"] == "ann"


@removed_leaves_nothing.case("start", "set_limit", "remove_user")
def the_old_item_can_be_started_and_counts_for_nobody(run):
    assert run([*LEFT, UNARCHIVE, REOPEN, START])[-1] == OK
    two = [CREATE, {**ASSIGN, "item": 2}, {**START, "item": 2}]
    assert run([*LEFT, ANN, {**LIMIT, "limit": 1}, UNARCHIVE, REOPEN, START, *two])[-1] == OK


@removed_leaves_nothing.case("assign", "load", "remove_user")
def assigning_makes_it_the_new_users_item(run):
    setup = [*LEFT, ANN, UNARCHIVE, REOPEN]
    answers = run([*setup, JOURNAL, ASSIGN, JOURNAL, LOAD])
    assert answers[-3] == OK and answers[-4] == answers[-2] and answers[-1]["count"] == 1
    full = [CREATE, {**ASSIGN, "item": 2}, {**START, "item": 2}, LIMIT, START]
    assert run([*setup, *full, ASSIGN])[-1] == FULL
    assert run([*setup, ASSIGN, REMOVE, SHOW])[-1]["assignee"] is None


@removed_leaves_nothing.case("remove_user")
def removing_the_new_user_leaves_the_old_item_alone(run):
    answer = run([*LEFT, ANN, UNARCHIVE, REMOVE, SHOW])[-1]
    assert answer["assignee"] == "ann"


@removed_leaves_nothing.case("watch", "inbox", "remove_user")
def the_new_user_watches_nothing(run):
    answers = run([ANN, CREATE, WATCH, CLOSE, ARCHIVE, REMOVE, ANN, UNARCHIVE, INBOX])
    assert answers[-1] == {"ok": True, "notices": []}


for name in ("create", "show", "close", "set_priority", "set_parent", "edit", "add_label", "remove_label", "block",
             "unblock", "list", "journal", "archive", "set_estimate", "set_role", "protect", "merge", "bulk",
             "add_sprint", "plan", "sprint", "close_sprint", "unwatch"):
    removed_leaves_nothing.exempt_command(name, "it does nothing that depends on whose item or what a user has")


# The standing statements, for `remove_user`.
@STATEMENTS["answer-shape"].case("remove_user")
def removing_answers_ok_or_an_error(run):
    assert run([REMOVE, ANN, REMOVE, {**REMOVE, "user": " "}]) == [NO_USER, OK, OK, BAD]


@STATEMENTS["one-line-each"].case("remove_user")
def removing_gets_one_answer(run):
    assert [a["ok"] for a in run([REMOVE, ANN, REMOVE, CREATE])] == [False, True, True, True]


@STATEMENTS["in-memory"].case("remove_user")
def a_removal_is_forgotten(run):
    run([ANN, REMOVE])
    assert run([REMOVE, ANN, ANN])[:2] == [NO_USER, OK]


@STATEMENTS["refused-changes-nothing"].case("remove_user")
def refused_removal_changes_nothing(run):
    looks = [SHOW, JOURNAL, LOAD]
    refused = [{**REMOVE, "user": "Ann"}, {**REMOVE, "user": None}]
    answers = run([ANN, CREATE, ASSIGN, *looks, *refused, *looks])
    assert answers[-3:] == answers[3:6]


@STATEMENTS["error-order"].case("remove_user")
def removing_is_not_allowed_before_its_value_is_read(run):
    answers = run([{"do": "protect", "on": True}, {"do": "remove_user"}, {**REMOVE, "by": "eve"}])
    assert answers[1:] == [{"ok": False, "error": "not_allowed"}] * 2


@STATEMENTS["unknown-user"].case("remove_user")
def only_added_users_are_removed(run):
    values = ("bob", "Ann", "an", "a" * 13)
    answers = run([ANN, *({**REMOVE, "user": value} for value in values), {**REMOVE, "user": " ann\n"}])
    assert answers[1:] == [NO_USER] * len(values) + [OK]
    bad = [{**REMOVE, "user": value} for value in ("", " \t", None, 1, False, ["ann"])] + [{"do": "remove_user"}]
    assert run([ANN, *bad])[1:] == [BAD] * len(bad)


@STATEMENTS["protection"].case("remove_user")
def only_members_remove_users(run):
    setup = [ANN, BOB, {"do": "set_role", "user": "bob", "role": "guest"}, {"do": "protect", "on": True}]
    for giver in (None, "bob", "eve", 1):
        assert run([*setup, {**REMOVE, "by": giver}])[-1] == {"ok": False, "error": "not_allowed"}, giver
    assert run([*setup, {**REMOVE, "by": "ann"}, {**REMOVE, "by": "ann"}])[-2:] == [
        OK, {"ok": False, "error": "not_allowed"}]


@STATEMENTS["journalled"].case("remove_user")
def losing_the_assignee_is_an_entry(run):
    entries = run([ANN, CREATE, ASSIGN, REMOVE, JOURNAL])[-1]["entries"]
    assert entries[0] == {"field": "assignee", "from": "ann", "to": None, "by": None}


@STATEMENTS["show-every-field"].case("remove_user")
def show_follows_a_removal(run):
    assert run([ANN, CREATE, ASSIGN, REMOVE, SHOW])[-1]["assignee"] is None


@STATEMENTS["journal-by"].case("remove_user")
def a_removal_names_its_giver(run):
    entries = run([ANN, CREATE, ASSIGN, {**REMOVE, "by": " ann "}, JOURNAL])[-1]["entries"]
    assert entries[0]["by"] == "ann"


@STATEMENTS["notices"].case("remove_user")
def watchers_hear_of_a_removal(run):
    bob = {"user": "bob"}
    answers = run([ANN, BOB, CREATE, CREATE, {**ASSIGN, "item": 2}, ASSIGN, {**WATCH, **bob},
                   {**WATCH, **bob, "item": 2}, REMOVE, {**INBOX, **bob}])
    assert answers[-1]["notices"] == [{"item": n, "field": "assignee"} for n in (1, 2)]


@STATEMENTS["bulk-takes-item-commands"].case("remove_user", "bulk")
def bulk_does_not_remove_users(run):
    assert run([ANN, CREATE, {"do": "bulk", "items": [1], "change": REMOVE}])[-1] == BAD


@STATEMENTS["too-much-work"].case("remove_user", "start")
def a_removal_leaves_doing_items_without_a_limit(run):
    answers = run([ANN, CREATE, ASSIGN, START, LIMIT, REMOVE, ANN, LIMIT, CREATE, {**ASSIGN, "item": 2},
                   {**START, "item": 2}])
    assert answers[-1] == OK


for statement_name, reason in {
        "names": "it adds nothing",
        "unknown-item": "it names no item",
        "first": "it changes something",
        "set-answers-before": "its name does not begin with set_",
        "percentages": "its answer has no percentage",
        "item-lists": "its answer has no list of items",
        "newest-first": "its answer has no list of things that happened",
        "label-form": "it carries no label",
        "blocked": "it changes no state",
        "no-cycles": "it makes no item wait",
        "done-takes-no-blocker": "it gives no item a blocker",
        "no-part-cycles": "it sets no parent",
        "open-parts": "it changes no state to done",
        "reopen-over-open-parts": "it cannot leave a done item with a part that is not done",
        "archived-is-hidden": "its answer has no list of items, count or sum",
        "archived-is-refused": "it names no item and leaves archived items as they are",
        "archived-counts-as-done": "it does not ask whether a blocker or part is done",
        "done-hours-count-nowhere": "its answer has no sum of hours and it has no limit on them",
        "unknown-sprint": "it names no sprint",
        "sprint-full": "it cannot raise the hours of a sprint",
}.items():
    STATEMENTS[statement_name].exempt_command("remove_user", reason)
