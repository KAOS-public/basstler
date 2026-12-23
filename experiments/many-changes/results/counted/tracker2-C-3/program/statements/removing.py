"""Removing users."""


from kit import STATEMENTS, statement
from world import (ANN, ASSIGN, BOB, CLOSE, CREATE, JOURNAL, LOAD, OK, SHOW, START, archive, bulk, by, error, inbox,
                   protect, search, set_limit, set_role, shown, unarchive, watch, entry)

REMOVE = {"do": "remove_user", "user": "ann"}

removing = statement(
    "remove_user",
    "`remove_user` with `user` removes that user and answers only `ok`; a name of no user (exact, as `unknown_user` "
    "says, also `null`) is refused with `unknown_user`. Every item assigned to the user that is not archived, in any "
    "state, is then assigned to nobody. Archived items stay as they are, still showing the name; when such an item is "
    "later unarchived, its `assignee` becomes `null`, also when a new user has that name by then. All that the user "
    "watched, the inbox, the role and the limit are gone. The name can be used again with `add_user`, for a new user "
    "who has nothing of the old one. Any user can be removed, also the one named by `by`, and the last member, also "
    "while protection is on (which then stays on). Journal entries and their `by` keep the name.",
)


def assignees(answers):
    return [answer["assignee"] for answer in answers]


@removing.case()
def items_in_every_state_are_left_to_nobody_and_others_stay(run):
    build = [ANN, BOB, CREATE, CREATE, CREATE, CREATE, ASSIGN, {**ASSIGN, "item": 2}, {**ASSIGN, "item": 3},
             {**ASSIGN, "item": 4, "user": "bob"}, START, {"do": "close", "item": 2}]
    answers = run([*build, REMOVE, *[shown(number) for number in (1, 2, 3, 4)]])[len(build):]
    assert answers[0] == OK
    assert assignees(answers[1:]) == [None, None, None, "bob"]
    assert [answer["state"] for answer in answers[1:]] == ["doing", "done", "open", "open"]


@removing.case()
def an_archived_item_keeps_the_name_until_it_is_unarchived(run):
    build = [ANN, CREATE, ASSIGN, CLOSE, archive(), REMOVE]
    answers = run([*build, SHOW, ANN, LOAD, unarchive(), SHOW, search(assignee="ann"), JOURNAL])[len(build):]
    assert [answers[0]["assignee"], answers[4]["assignee"], answers[5]["items"]] == ["ann", None, []]
    assert answers[2] == {"ok": True, "hours": 0, "count": 0, "share": 100}
    assert answers[6]["entries"][:2] == [entry("archived", True, False), entry("assignee", "ann", None)]
    assert run([*build, unarchive(), SHOW])[-1]["assignee"] is None


@removing.case()
def a_new_user_of_the_name_has_nothing_of_the_old_one(run):
    build = [ANN, BOB, CREATE, set_role("ann", "guest"), set_limit("ann", 0), watch(), {**START, "by": "bob"}]
    answers = run([*build, inbox(), REMOVE, ANN, inbox(), CLOSE, inbox(), set_role("ann", "member"),
                   set_limit("ann", None)])[len(build):]
    assert answers[0]["notices"] == [{"item": 1, "field": "state"}]
    assert [answers[3]["notices"], answers[5]["notices"]] == [[], []]
    assert [answers[6]["before"], answers[7]["before"]] == ["member", None]


@removing.case()
def the_giver_and_the_last_member_can_be_removed(run):
    answers = run([ANN, by("ann", protect(True)), by("ann", REMOVE), by("ann", ANN), ANN])
    assert answers[2:] == [OK, error("not_allowed"), error("not_allowed")]


def rule(name):
    """A statement of another file, which the checker has loaded before this one."""
    return STATEMENTS[name]


@rule("answer_form").case("remove_user")
def removing_answers_only_ok(run):
    assert run([ANN, REMOVE])[-1] == OK


@rule("refused_changes_nothing").case("remove_user")
def a_refused_removal_leaves_the_user(run):
    build = [ANN, CREATE, ASSIGN, set_limit("ann", 3), watch(), START, inbox()]
    asks = [by("eve", REMOVE), {**REMOVE, "user": "Ann"}]
    answers = run([*build, *asks, inbox(), SHOW, CLOSE, inbox(), set_limit("ann", 3)])[len(build):]
    assert answers[:2] == [error("unknown_user")] * 2
    assert answers[2] == run(build)[-1]
    assert [answers[3]["assignee"], len(answers[5]["notices"]), answers[6]["before"]] == ["ann", 2, 3]


@rule("error_order").case("remove_user")
def not_allowed_then_unknown_user(run):
    asks = [{**REMOVE, "user": "eve"}, by("ann", protect(True)), {**REMOVE, "user": "eve"},
            by("ann", {**REMOVE, "user": "eve"})]
    answers = run([ANN, *asks])[1:]
    assert [answers[0], answers[2], answers[3]] == [error("unknown_user"), error("not_allowed"), error("unknown_user")]


@rule("unknown_user").case("remove_user")
def only_a_kept_name_is_removed(run):
    asks = [{**REMOVE, "user": name} for name in ("bob", "Ann", " ann", "", None)]
    assert run([ANN, *asks, REMOVE, REMOVE])[1:] == [*[error("unknown_user")] * 5, OK, error("unknown_user")]


@rule("show_every_field").case("remove_user")
def the_lost_assignee_is_shown(run):
    assert run([ANN, CREATE, ASSIGN, REMOVE, SHOW])[-1]["assignee"] is None


@rule("journaled").case("remove_user")
def every_unassigned_item_gets_an_entry(run):
    build = [ANN, CREATE, CREATE, ASSIGN, {**ASSIGN, "item": 2}, REMOVE]
    answers = run([*build, JOURNAL, {**JOURNAL, "item": 2}])[-2:]
    assert [answer["entries"][0] for answer in answers] == [entry("assignee", "ann", None)] * 2


@rule("journal_by").case("remove_user")
def removing_names_its_giver(run):
    answers = run([ANN, BOB, CREATE, ASSIGN, by("bob", REMOVE), JOURNAL])
    assert answers[-1]["entries"][0] == entry("assignee", "ann", None, "bob")


@rule("notified").case("remove_user")
def other_watchers_are_told_of_the_lost_assignee(run):
    answers = run([ANN, BOB, CREATE, ASSIGN, watch(1, "bob"), watch(), REMOVE, ANN, inbox("bob"), inbox()])
    assert [answer["notices"] for answer in answers[-2:]] == [[{"item": 1, "field": "assignee"}], []]


@rule("archived_frozen").case("remove_user")
def removing_changes_no_archived_item(run):
    build = [ANN, CREATE, ASSIGN, CLOSE, archive(), SHOW, JOURNAL]
    answers = run([*build, REMOVE, SHOW, JOURNAL])
    assert answers[-3] == OK
    assert answers[-2:] == answers[5:7]


@rule("bulk_change").case("remove_user", "bulk")
def removing_is_not_for_one_item(run):
    assert run([ANN, CREATE, bulk([1], "remove_user", user="ann")])[-1] == error("bad_value")


for name, reason in (
        ("own_names", "it adds nothing under a name"), ("label_form", "it carries no label"),
        ("first", "it does not only read"), ("unknown_item", "it names no item"),
        ("set_before", "its name does not begin with set_"), ("percentages", "its answer has no percentage"),
        ("item_lists", "its answer has no list of items"),
        ("newest_first", "its answer has no list of things that happened"),
        ("done_gets_no_blocker", "it gives no item a blocker"), ("blocked", "it changes no state"),
        ("no_cycles", "it makes no item wait for another"), ("no_part_of_itself", "it makes no item a part of another"),
        ("open_parts", "it changes no state"), ("done_has_done_parts", "it changes no state or parent"),
        ("archived_hidden", "its answer has no list, count or sum of items"),
        ("done_hours_count_nowhere", "it sums no hours and has no limit on them"),
        ("work_limit", "it only takes items away from a user, and removes that user's limit"),
        ("unknown_sprint", "it names no sprint"), ("sprint_full", "it changes no hours, state or sprint")):
    rule(name).exempt_command("remove_user", reason)

# `protected` is shown for it by the cases over all commands in `world.CHANGES`.
