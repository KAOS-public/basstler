from kit import STATEMENTS, standing, statement

ANN = {"do": "add_user", "user": "ann"}
BOB = {"do": "add_user", "user": "bob"}
CREATE = {"do": "create", "title": "a"}
INBOX = {"do": "inbox", "user": "ann"}


def do(name, item, **fields):
    return {"do": name, "item": item, **fields}


def watch(item, user="ann"):
    return do("watch", item, user=user)


def unwatch(item, user="ann"):
    return do("unwatch", item, user=user)


def bulk(items, name, **fields):
    return {"do": "bulk", "items": items, "change": {"do": name, **fields}}


def notice(item, field):
    return {"item": item, "field": field}


def errors(answers):
    return [answer.get("error") for answer in answers]


def case(name, *commands):
    return STATEMENTS[name].case(*commands)


def exempt(command, reason, *names):
    for name in names:
        STATEMENTS[name].exempt_command(command, reason)


watching = statement(
    "watching",
    "`watch` with `item` and `user` (see `unknown_user`; `null` is refused with `bad_value`) makes the user watch the "
    "item, `unwatch` with the same fields ends that. Both answer only `ok`, in every state of an item that is not "
    "archived. Watching what is already watched, or unwatching what is not, is accepted and changes nothing. Each user "
    "watches each item on their own (a part, a blocker and so on are not watched with it), also after a `merge`. "
    "`by` may name another user than `user`. Each start of the program has nobody watching.")


@watching.case()
def watching_twice_is_watching_once(run):
    answers = run([ANN, CREATE, unwatch(1), watch(1), watch(1), do("start", 1), INBOX, unwatch(1), unwatch(1),
                   do("close", 1), INBOX])
    assert all(a["ok"] for a in answers)
    assert answers[6]["notices"] == answers[-1]["notices"] == [notice(1, "state")]


@watching.case()
def each_item_is_watched_on_its_own(run):
    answers = run([ANN, CREATE, CREATE, do("set_parent", 2, parent=1), watch(1), do("start", 2), INBOX])
    assert answers[-1]["notices"] == []


inbox = statement(
    "inbox",
    "`inbox` with `user` (see `unknown_user`; `null` is refused with `bad_value`) answers with `notices`, the list of "
    "the notices of that user (see `notices`), each an object with exactly the fields `item` (the number) and `field` "
    "(the name of the field as in the journal entry). It only reads: the notices stay. A user without any has an "
    "empty list.")


@inbox.case()
def each_user_has_an_inbox_that_stays(run):
    answers = run([ANN, BOB, CREATE, watch(1), do("start", 1), INBOX, INBOX, {**INBOX, "user": " bob "}])
    assert answers[-3] == answers[-2] == {"ok": True, "notices": [notice(1, "state")]}
    assert answers[-1] == {"ok": True, "notices": []}


noticed = standing(
    "notices",
    "A user gets one notice for every entry written to the journal of an item while the user watches it, whatever "
    "command caused it, also commands added later and changes that follow indirectly (as by `done_parts`), except "
    "when the `by` of the command (trimmed) names that user. What was written before `watch` or after `unwatch` gives "
    "none; notices once got stay after `unwatch`. The notices of a later command stand before those of an earlier one "
    "(see `newest_first`). Those of one command (a `bulk` is one command) stand in the order of the item numbers, "
    "and those of one item in the alphabetical order of the field names, as in the journal.")


@noticed.case("watch", "unwatch", "inbox", "start", "close")
def only_what_is_written_while_watching_is_told(run):
    answers = run([ANN, CREATE, do("start", 1), watch(1), do("close", 1), unwatch(1), do("reopen", 1), INBOX])
    assert answers[-1]["notices"] == [notice(1, "state")]


@noticed.case("set_priority", "set_estimate", "edit", "add_label", "remove_label", "assign", "reopen")
def the_giver_gets_no_notice(run):
    changes = [do("set_priority", 1, priority=1), do("set_estimate", 1, hours=1), do("edit", 1, title="b"),
               do("add_label", 1, label="c"), do("remove_label", 1, label="c"), do("assign", 1, user="ann"),
               do("close", 1), do("reopen", 1)]
    fields = ["priority", "estimate", "title", "labels", "labels", "assignee", "state", "state"]
    own = [{**change, "by": " ann "} for change in changes]
    assert run([ANN, CREATE, watch(1), *own, INBOX])[-1]["notices"] == []
    others = [{**change, "by": "bob"} for change in changes]
    answers = run([ANN, BOB, CREATE, watch(1), watch(1, "bob"), *others, INBOX, {**INBOX, "user": "bob"}])
    assert answers[-2]["notices"] == [notice(1, field) for field in reversed(fields)]
    assert answers[-1]["notices"] == []


@noticed.case("block", "unblock", "set_parent", "create", "archive", "unarchive")
def indirect_changes_and_archiving_are_told(run):
    answers = run([ANN, CREATE, CREATE, do("close", 1), watch(1), {**CREATE, "parent": 1}, do("close", 3),
                   do("close", 1), do("set_parent", 2, parent=1), do("block", 1, blocker=2),
                   do("unblock", 1, blocker=2), do("close", 2), do("close", 1), do("archive", 1), INBOX,
                   do("unarchive", 1), INBOX])
    before = [notice(1, field) for field in ("archived", "state", "blocked_by", "blocked_by", "state", "state",
                                             "state")]
    assert answers[-3]["notices"] == before
    assert answers[-1]["notices"] == [notice(1, "archived"), *before]


@noticed.case("merge")
def a_merge_is_told_by_item_number_and_field(run):
    answers = run([ANN, CREATE, CREATE, CREATE, CREATE, do("add_label", 3, label="c"), do("block", 4, blocker=3),
                   do("block", 3, blocker=2), watch(4), watch(3), watch(1), do("merge", 3, into=1), INBOX])
    assert answers[-1]["notices"] == [notice(1, "labels"), notice(3, "blocked_by"), notice(3, "state"),
                                      notice(4, "blocked_by")]


@noticed.case("remove_user")
def the_watchers_are_told_of_a_removal(run):
    answers = run([ANN, BOB, CREATE, do("assign", 1, user="ann"), watch(1, "bob"), {"do": "remove_user", "user": "ann"},
                   {**INBOX, "user": "bob"}])
    assert answers[-1]["notices"] == [notice(1, "assignee")]


@noticed.case("bulk", "inbox")
def a_bulk_is_told_as_one_command(run):
    answers = run([ANN, CREATE, CREATE, bulk([2, 1], "watch", user="ann"), do("start", 1),
                   bulk([2, 1], "set_priority", priority=1), INBOX])
    assert answers[-1]["notices"] == [notice(1, "priority"), notice(2, "priority"), notice(1, "state")]


@noticed.case("plan", "close_sprint")
def planning_and_closing_a_sprint_are_told(run):
    may = {"do": "add_sprint", "sprint": "may", "capacity": 9}
    answers = run([ANN, CREATE, may, watch(1), do("plan", 1, sprint="may"),
                   {"do": "close_sprint", "sprint": "may", "into": None}, INBOX])
    assert answers[-1]["notices"] == [notice(1, "sprint")] * 2


for name in ("show", "load", "list", "search", "journal", "sprint"):
    exempt(name, "it only reads", "notices")
for name in ("add_user", "set_role", "set_limit", "protect", "add_sprint"):
    exempt(name, "it writes no journal entry", "notices")


@case("answer_shape", "watch", "unwatch", "inbox")
def watching_answers(run):
    assert run([ANN, CREATE, watch(1), unwatch(1), INBOX])[2:] == [{"ok": True}, {"ok": True},
                                                                   {"ok": True, "notices": []}]


@case("refused_changes_nothing", "watch", "unwatch", "inbox")
def refused_watching_keeps_who_watches(run):
    refused = [watch(2), watch(1, "bob"), unwatch(1, None), {**unwatch(1), "by": "bob"}, {**INBOX, "first": 0}]
    answers = run([ANN, CREATE, CREATE, watch(1), *refused, do("start", 1), do("start", 2), INBOX])
    assert [a["ok"] for a in answers[4:9]] == [True, False, False, False, False]
    assert answers[-1]["notices"] == [notice(2, "state"), notice(1, "state")]


@case("refused_changes_nothing", "bulk")
def a_refused_bulk_watches_nothing(run):
    answers = run([ANN, CREATE, bulk([1, 9], "watch", user="ann"), do("start", 1), INBOX])
    assert answers[-1]["notices"] == []


@case("error_order", "watch", "unwatch", "inbox")
def the_errors_of_watching_in_order(run):
    archived = [ANN, CREATE, do("close", 1), do("archive", 1)]
    for command in (watch, unwatch):
        answers = run([*archived, command(9, 1), command(9, "bob"), command(1, "bob"), command(1)])
        assert errors(answers[4:]) == ["bad_value", "unknown_item", "unknown_user", "archived"]
    assert errors(run([{**INBOX, "first": 0}])) == ["bad_value"]


@case("unknown_item", "watch", "unwatch")
def a_missing_item_is_not_watched(run):
    assert errors(run([ANN, watch(1), unwatch(1)])[1:]) == ["unknown_item"] * 2


@case("unknown_user", "watch", "unwatch", "inbox")
def only_an_existing_user_watches(run):
    for command in (watch(1), unwatch(1), INBOX):
        values = [None, "", 1, ["ann"]]
        given = [{**command, "user": value} for value in values]
        given += [{key: value for key, value in command.items() if key != "user"}]
        unknown = [{**command, "user": value} for value in ("Ann", "bob", "a" * 13)]
        answers = run([ANN, CREATE, *given, *unknown, {**command, "user": " ann\t"}])
        assert errors(answers[2:]) == ["bad_value"] * len(given) + ["unknown_user"] * 3 + [None], command


@case("archived_refused", "watch", "unwatch")
def an_archived_item_is_not_watched_or_unwatched(run):
    answers = run([ANN, CREATE, do("close", 1), do("archive", 1), watch(1), unwatch(1)])
    assert errors(answers[-2:]) == ["archived"] * 2


@case("archived_hidden", "inbox")
def the_inbox_keeps_the_notices_of_an_archived_item(run):
    answers = run([ANN, CREATE, watch(1), do("close", 1), do("archive", 1), INBOX])
    assert answers[-1]["notices"] == [notice(1, "archived"), notice(1, "state")]


@case("protected", "watch", "unwatch", "inbox")
def guests_watch_too(run):
    setup = [ANN, {"do": "add_user", "user": "gus"}, {"do": "set_role", "user": "gus", "role": "guest"}, CREATE,
             {"do": "protect", "on": True}]
    changes = [watch(1), unwatch(1)]
    refused = [{**command, **by} for command in changes for by in ({}, {"by": "bob"}, {"by": None})]
    allowed = [{**command, "by": by} for command in changes for by in ("gus", "ann")]
    answers = run([*setup, *refused, *allowed, INBOX])
    assert errors(answers[len(setup):]) == ["not_allowed"] * len(refused) + [None] * 5


@case("by_field", "watch", "unwatch", "inbox")
def watching_commands_check_by(run):
    values = [(None, "bad_value"), (" ", "bad_value"), ("bob", "unknown_user")]
    for command in (watch(1), unwatch(1), INBOX):
        answers = run([ANN, CREATE, *[{**command, "by": value} for value, _ in values]])
        assert errors(answers[2:]) == [error for _, error in values], command


@case("first_entries", "inbox")
def inbox_holds_only_the_first_notices(run):
    answers = run([ANN, CREATE, watch(1), do("start", 1), do("set_priority", 1, priority=1), {**INBOX, "first": 1},
                   {**INBOX, "first": 9}, {**INBOX, "first": True}])
    assert answers[-3]["notices"] == [notice(1, "priority")]
    assert len(answers[-2]["notices"]) == 2
    assert answers[-1] == {"ok": False, "error": "bad_value"}


@case("newest_first", "inbox")
def the_inbox_begins_with_the_last_command(run):
    answers = run([ANN, CREATE, CREATE, watch(1), watch(2), do("start", 2), do("start", 1), INBOX])
    assert answers[-1]["notices"] == [notice(1, "state"), notice(2, "state")]
    answers = run([ANN, CREATE, CREATE, watch(1), watch(2), do("start", 1), do("start", 2), INBOX])
    assert answers[-1]["notices"] == [notice(2, "state"), notice(1, "state")]


@case("bulkable", "watch", "unwatch")
def watching_can_be_given_in_bulk(run):
    given = [bulk([1, 2], name, user="ann") for name in ("watch", "unwatch")]
    assert run([ANN, CREATE, CREATE, *given])[3:] == [{"ok": True}] * 2


@case("bulkable", "inbox")
def the_inbox_cannot_be_given_in_bulk(run):
    assert errors(run([ANN, CREATE, bulk([1], "inbox", user="ann")])[2:]) == ["bad_value"]


# What the other standing statements say about the three commands.
for command in ("watch", "unwatch", "inbox"):
    exempt(command, "it changes no field of an item", "journaled", "journal_by", "journal_field_order")
    exempt(command, "it changes no state and no assignee", "too_much_work", "waiting", "open_parts", "done_parts")
    exempt(command, "it carries no label", "label_form")
    exempt(command, "it carries no `parent`", "parent_values", "no_part_of_itself")
    exempt(command, "it adds no blocker", "no_cycle")
    exempt(command, "its name does not begin with `set_`", "set_answers_before")
    exempt(command, "its answer has no percentage", "percentages")
    exempt(command, "its answer has no list of items", "item_lists")
    exempt(command, "it refers to no sprint", "unknown_sprint")
    exempt(command, "it changes no estimate and no sprint", "sprint_full")
    exempt(command, "it adds no field to an item", "show_every_field")
    exempt(command, "it adds nothing under a name, it only refers to a user", "names")
    exempt(command, "it answers no sum of hours and has no limit on them", "done_hours")
for command in ("watch", "unwatch"):
    exempt(command, "it does not only read", "first_entries")
    exempt(command, "its answer has no list of things that happened", "newest_first")
    exempt(command, "answers no list, count or sum", "archived_hidden")
exempt("inbox", "it names no item", "unknown_item", "archived_refused")
