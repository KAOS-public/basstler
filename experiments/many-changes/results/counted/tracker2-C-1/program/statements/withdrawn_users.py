"""The command `remove_user`, what is left of a removed user, and what the other standing statements say about it."""

from kit import STATEMENTS, standing, statement

ANN = {"do": "add_user", "user": "ann"}
BOB = {"do": "add_user", "user": "bob"}
CREATE = {"do": "create", "title": "a"}
REMOVE = {"do": "remove_user", "user": "ann"}
LOAD = {"do": "load", "user": "ann"}


def do(name, item, **fields):
    return {"do": name, "item": item, **fields}


def assign(item, user="ann"):
    return do("assign", item, user=user)


ASSIGNED = [ANN, CREATE, assign(1)]
# item 1 is archived and assigned to `ann`
ARCHIVED = [*ASSIGNED, do("close", 1), do("archive", 1)]


def errors(answers):
    return [answer.get("error") for answer in answers]


def case(name, *commands):
    return STATEMENTS[name].case(*commands)


def exempt(command, reason, *names):
    for name in names:
        STATEMENTS[name].exempt_command(command, reason)


removing_users = statement(
    "removing_users",
    "`remove_user` with `user` (see `unknown_user`; `null` is refused with `bad_value`) removes that user and answers "
    "only `ok`. Every item assigned to the user that is not archived, in any state, becomes assigned to nobody; this is "
    "a change like any other (see `journaled`, `notices`). Archived items stay as they are and still name the user (see "
    "`removed_users`). What the user watched, the user's notices, role and limit are gone. The name is then free: "
    "`add_user` can give it to a new user. A user may remove themself, also the last `member` while protection is on.")


@removing_users.case()
def items_in_every_state_are_assigned_to_nobody(run):
    given = [ANN, BOB, CREATE, CREATE, CREATE, CREATE, assign(1), assign(2), assign(3), assign(4, "bob"),
             do("start", 2), do("close", 3)]
    answers = run([*given, {**REMOVE, "user": " ann "}, *[do("show", item) for item in (1, 2, 3, 4)], LOAD])
    assert answers[len(given)] == {"ok": True}
    assert [a["assignee"] for a in answers[-5:-1]] == [None, None, None, "bob"]
    assert [a["state"] for a in answers[-5:-1]] == ["open", "doing", "done", "open"]
    assert answers[-1] == {"ok": False, "error": "unknown_user"}


@removing_users.case()
def a_user_may_remove_themself_as_the_last_member(run):
    answers = run([ANN, {"do": "protect", "on": True}, {**REMOVE, "by": "ann"}, {"do": "protect", "on": False, "by": "ann"}])
    assert errors(answers[-2:]) == [None, "not_allowed"]


removed_users = standing(
    "removed_users",
    "Nothing that the program keeps about a user, also what later commands add, outlives the removal of that user: a "
    "new user of the same name has nothing of the old one, and is like any new user. Only what tells of the past still "
    "has the name (journal entries, in `by`, `from` and `to`), and archived items, which stay as they are. When an "
    "archived item that was assigned to a removed user stops being archived, by whatever command, it becomes assigned "
    "to nobody, also when a new user has that name by then.")


@removed_users.case("remove_user", "add_user", "set_role", "set_limit", "assign", "load")
def a_new_user_of_the_name_is_like_any_new_user(run):
    given = [*ASSIGNED, {"do": "set_role", "user": "ann", "role": "guest"}, {"do": "set_limit", "user": "ann", "limit": 0},
             REMOVE, ANN]
    answers = run([*given, LOAD, {"do": "set_role", "user": "ann", "role": "member"},
                   {"do": "set_limit", "user": "ann", "limit": None}])
    assert answers[-3] == {"ok": True, "hours": 0, "count": 0, "share": 100}
    assert [a["before"] for a in answers[-2:]] == ["member", None]


@removed_users.case("watch", "unwatch", "inbox")
def a_new_user_of_the_name_watches_nothing_and_has_no_notices(run):
    watch = do("watch", 1, user="ann")
    answers = run([ANN, CREATE, watch, do("start", 1), REMOVE, ANN, {"do": "inbox", "user": "ann"}, do("close", 1), {"do": "inbox", "user": "ann"},
                   do("unwatch", 1, user="ann")])
    assert [a["notices"] for a in answers if "notices" in a] == [[], []]
    assert answers[-1] == {"ok": True}


@removed_users.case("unarchive", "bulk")
def an_unarchived_item_of_a_removed_user_is_assigned_to_nobody(run):
    for between in ([], [ANN]):
        for back in (do("unarchive", 1), {"do": "bulk", "items": [1], "change": {"do": "unarchive"}}):
            answers = run([*ARCHIVED, REMOVE, *between, do("show", 1), back, do("show", 1)])
            assert [answers[-3]["assignee"], answers[-1]["assignee"]] == ["ann", None]


@removed_users.case("unarchive", "assign")
def an_item_given_to_the_new_user_stays_with_them(run):
    answers = run([*ARCHIVED, REMOVE, ANN, do("unarchive", 1), assign(1), do("close", 1), do("archive", 1),
                   do("unarchive", 1), do("show", 1)])
    assert answers[-1]["assignee"] == "ann"


@case("journal_field_order", "unarchive")
def unarchiving_a_left_item_writes_in_field_order(run):
    answers = run([*ARCHIVED, REMOVE, do("unarchive", 1), {"do": "journal", "item": 1, "first": 2}])
    assert [entry["field"] for entry in answers[-1]["entries"]] == ["archived", "assignee"]


@case("answer_shape", "remove_user")
def removing_answers_only_ok(run):
    assert run([ANN, REMOVE])[-1] == {"ok": True}


@case("refused_changes_nothing", "remove_user")
def a_refused_removal_keeps_the_user(run):
    answers = run([*ASSIGNED, {**REMOVE, "by": "bob"}, {**REMOVE, "first": 1, "user": "bob"}, do("show", 1), LOAD])
    assert errors(answers[3:5]) == ["unknown_user"] * 2
    assert answers[-2]["assignee"] == "ann"
    assert answers[-1]["ok"] is True


@case("error_order", "remove_user")
def the_errors_of_removing_in_order(run):
    answers = run([{**REMOVE, "user": None, "by": "bob"}, REMOVE, {"do": "protect", "on": True},
                   {**REMOVE, "user": None}])
    assert errors(answers) == ["bad_value", "unknown_user", None, "not_allowed"]


@case("unknown_user", "remove_user")
def only_an_existing_user_is_removed(run):
    values = ["", " \t ", None, 1, False, ["ann"], {}]
    given = [{**REMOVE, "user": value} for value in values] + [{"do": "remove_user"}]
    unknown = [{**REMOVE, "user": value} for value in ("Ann", "bob", "a" * 13)]
    answers = run([ANN, *given, *unknown, REMOVE, REMOVE])
    assert errors(answers[1:]) == ["bad_value"] * len(given) + ["unknown_user"] * 3 + [None, "unknown_user"]


@case("protected", "remove_user")
def only_members_remove_users(run):
    setup = [ANN, BOB, {"do": "add_user", "user": "gus"}, {"do": "set_role", "user": "gus", "role": "guest"},
             {"do": "protect", "on": True}]
    remove = {"do": "remove_user", "user": "bob"}
    refused = [{**remove, **by} for by in ({}, {"by": "gus"}, {"by": "cy"}, {"by": None})]
    answers = run([*setup, *refused, {**remove, "by": "ann"}])
    assert errors(answers[len(setup):]) == ["not_allowed"] * len(refused) + [None]


@case("by_field", "remove_user")
def removing_checks_by(run):
    values = [(None, "bad_value"), (" ", "bad_value"), ("bob", "unknown_user")]
    answers = run([ANN, *[{**REMOVE, "by": value} for value, _ in values], {**REMOVE, "by": "ann"},
                   {**CREATE, "by": "ann"}])
    assert errors(answers[1:]) == [error for _, error in values] + [None, "unknown_user"]


@case("journaled", "remove_user")
def removing_writes_the_unassigned_items(run):
    answers = run([ANN, CREATE, CREATE, assign(1), REMOVE, {"do": "journal", "item": 1, "first": 1},
                   {"do": "journal", "item": 2}])
    assert answers[-2]["entries"] == [{"field": "assignee", "from": "ann", "to": None, "by": None}]
    assert answers[-1]["entries"] == []


@case("journal_by", "remove_user")
def removing_names_who_did_it(run):
    for giver in ("ann", "bob"):
        answers = run([*ASSIGNED, BOB, {**REMOVE, "by": giver}, {"do": "journal", "item": 1, "first": 1}])
        assert answers[-1]["entries"][0]["by"] == giver


@case("show_every_field", "remove_user")
def show_follows_a_removal(run):
    assert run([*ASSIGNED, REMOVE, do("show", 1)])[-1]["assignee"] is None


@case("archived_refused", "remove_user")
def removing_leaves_an_archived_item_as_it_is(run):
    answers = run([*ARCHIVED, {"do": "journal", "item": 1}, REMOVE, do("show", 1), {"do": "journal", "item": 1}])
    assert answers[-3] == {"ok": True}
    assert (answers[-2]["assignee"], answers[-2]["archived"]) == ("ann", True)
    assert answers[-1] == answers[-4]


@case("bulkable", "remove_user")
def removing_cannot_be_given_in_bulk(run):
    assert errors(run([ANN, CREATE, {"do": "bulk", "items": [1], "change": REMOVE}])[2:]) == ["bad_value"]


exempt("remove_user", "it changes no state", "waiting", "open_parts", "done_parts")
exempt("remove_user", "it only takes assignees away, which raises no number and no sum", "too_much_work", "sprint_full")
exempt("remove_user", "it answers no sum of hours and has no limit on them", "done_hours")
exempt("remove_user", "answers no list, count or sum", "archived_hidden")
exempt("remove_user", "it carries no label", "label_form")
exempt("remove_user", "it carries no `parent`", "parent_values", "no_part_of_itself")
exempt("remove_user", "it adds no blocker", "no_cycle")
exempt("remove_user", "its name does not begin with `set_`", "set_answers_before")
exempt("remove_user", "its answer has no list", "first_entries", "newest_first", "item_lists")
exempt("remove_user", "its answer has no percentage", "percentages")
exempt("remove_user", "it names no item", "unknown_item")
exempt("remove_user", "it refers to no sprint", "unknown_sprint")
exempt("remove_user", "it changes only one field", "journal_field_order")
exempt("remove_user", "it adds nothing under a name, it only refers to a user", "names")

for command in ("create", "show", "start", "close", "reopen", "set_priority", "set_estimate", "edit", "add_label",
                "remove_label", "protect", "add_sprint", "plan", "close_sprint", "sprint", "block", "unblock",
                "set_parent", "merge", "archive", "list", "search", "journal"):
    exempt(command, "it keeps nothing about a user and does not end the archiving of an item", "removed_users")
