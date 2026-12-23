"""What the standing statements of the other files say about `add_sprint`, `plan`, `sprint` and `close_sprint`."""

from kit import STATEMENTS

ADD = {"do": "add_sprint", "sprint": "may", "capacity": 9}
CREATE = {"do": "create", "title": "a"}
PLAN = {"do": "plan", "item": 1, "sprint": "may"}
LOOK = {"do": "sprint", "sprint": "may"}
ANN = {"do": "add_user", "user": "ann"}
CLOSE = {"do": "close_sprint", "sprint": "may", "into": "june"}
JUNE = {**ADD, "sprint": "june"}


def case(name, *commands):
    return STATEMENTS[name].case(*commands)


def exempt(command, reason, *names):
    for name in names:
        STATEMENTS[name].exempt_command(command, reason)


def errors(answers):
    return [answer.get("error") for answer in answers]


@case("archived_hidden", "sprint")
def an_archived_item_is_in_no_sprint_report(run):
    answers = run([CREATE, CREATE, ADD, PLAN, {**PLAN, "item": 2}, {"do": "close", "item": 1},
                   {"do": "archive", "item": 1}, LOOK])
    assert [item["item"] for item in answers[-1]["items"]] == [2]
    assert answers[-1]["progress"] == 0


@case("archived_refused", "plan")
def an_archived_item_is_not_planned(run):
    answers = run([CREATE, ADD, {"do": "close", "item": 1}, {"do": "archive", "item": 1}, PLAN,
                   {**PLAN, "sprint": None}])
    assert errors(answers[-2:]) == ["archived"] * 2


@case("done_hours", "sprint", "plan")
def the_hours_of_a_done_item_count_in_no_sprint(run):
    answers = run([CREATE, ADD, {"do": "set_estimate", "item": 1, "hours": 6}, PLAN, {"do": "close", "item": 1}, LOOK,
                   {"do": "reopen", "item": 1}, LOOK])
    assert [answers[5]["hours"], answers[7]["hours"]] == [0, 6]


@case("bulkable", "plan")
def plan_can_be_given_in_bulk(run):
    answers = run([CREATE, CREATE, ADD, {"do": "bulk", "items": [1, 2], "change": {"do": "plan", "sprint": "may"}}])
    assert answers[-1] == {"ok": True}


@case("bulkable", "add_sprint", "sprint")
def sprint_commands_without_an_item_cannot(run):
    given = [{"do": "bulk", "items": [1], "change": change} for change in (ADD, LOOK)]
    assert errors(run([CREATE, *given])[1:]) == ["bad_value"] * 2


@case("first_entries", "sprint")
def a_sprint_report_holds_only_the_first_items(run):
    answers = run([CREATE, CREATE, ADD, PLAN, {**PLAN, "item": 2}, {**LOOK, "first": 1},
                   *[{**LOOK, "first": value} for value in (0, 1.0, "1", True, None)]])
    assert len(answers[5]["items"]) == 1
    assert errors(answers[6:]) == ["bad_value"] * 5


@case("item_lists", "sprint")
def the_items_of_a_sprint_are_listed_like_any_items(run):
    answers = run([CREATE, CREATE, ADD, PLAN, {**PLAN, "item": 2}, {"do": "set_priority", "item": 2, "priority": 5},
                   LOOK])
    assert answers[-1]["items"] == [{"item": 2, "title": "a", "state": "open", "priority": 5},
                                    {"item": 1, "title": "a", "state": "open", "priority": 3}]


@case("percentages", "sprint")
def progress_is_rounded_down_and_full_without_items(run):
    given = [CREATE, CREATE, CREATE, *[{**PLAN, "item": item} for item in (1, 2, 3)]]
    answers = run([ADD, LOOK, *given, {"do": "close", "item": 1}, {"do": "close", "item": 2}, LOOK])
    assert [answers[1]["progress"], answers[-1]["progress"]] == [100, 66]


@case("unknown_item", "plan")
def a_missing_item_is_not_planned(run):
    assert errors(run([ADD, PLAN])) == [None, "unknown_item"]


@case("show_every_field", "plan", "add_sprint")
def show_follows_the_sprint(run):
    answers = run([CREATE, ADD, {"do": "show", "item": 1}, PLAN, {"do": "show", "item": 1}])
    assert [answers[2]["sprint"], answers[4]["sprint"]] == [None, "may"]


@case("names", "add_sprint")
def a_sprint_name_is_trimmed_and_has_at_most_twelve_characters(run):
    answers = run([{**ADD, "sprint": " " + "a" * 12 + "\n"}, {**ADD, "sprint": "b" * 13}, {**ADD, "sprint": " "},
                   {**LOOK, "sprint": "a" * 12}])
    assert errors(answers) == [None, "bad_value", "bad_value", None]


@case("journaled", "plan")
def only_a_new_sprint_is_written(run):
    answers = run([CREATE, ADD, {**PLAN, "sprint": None}, PLAN, PLAN, {"do": "journal", "item": 1}])
    assert answers[-1]["entries"] == [{"field": "sprint", "from": None, "to": "may", "by": None}]


@case("journal_by", "plan")
def planning_names_who_did_it(run):
    answers = run([ANN, CREATE, ADD, {**PLAN, "by": " ann "}, {"do": "journal", "item": 1}])
    assert [entry["by"] for entry in answers[-1]["entries"]] == ["ann"]


@case("answer_shape", "add_sprint", "plan", "sprint")
def sprint_answers(run):
    assert run([CREATE, ADD, PLAN, LOOK])[1:] == [
        {"ok": True}, {"ok": True},
        {"ok": True, "items": [{"item": 1, "title": "a", "state": "open", "priority": 3}], "hours": 0, "progress": 0}]


@case("refused_changes_nothing", "add_sprint", "plan", "sprint")
def refused_sprint_commands_keep_everything(run):
    answers = run([CREATE, {**ADD, "capacity": -1}, LOOK, ADD, PLAN, {**ADD, "capacity": 0},
                   {**PLAN, "sprint": "june"}, {"do": "show", "item": 1}, {"do": "set_estimate", "item": 1, "hours": 9}])
    assert errors(answers[1:3]) == ["bad_value", "unknown_sprint"]
    assert answers[-2]["sprint"] == "may"
    assert answers[-1]["ok"] is True


@case("error_order", "add_sprint", "plan", "sprint")
def unknown_sprint_in_the_order(run):
    by = {"by": "bob"}
    answers = run([PLAN, {**PLAN, **by}, {**LOOK, **by}, CREATE, {**PLAN, **by}, PLAN, {"do": "close", "item": 1},
                   {"do": "archive", "item": 1}, PLAN, ADD, {**ADD, "capacity": None, **by}, {**ADD, **by}])
    assert errors(answers) == ["unknown_item", "unknown_item", "unknown_user", None, "unknown_user", "unknown_sprint",
                               None, None, "unknown_sprint", None, "bad_value", "unknown_user"]


@case("protected", "add_sprint", "plan", "sprint")
def only_members_change_sprints(run):
    setup = [ANN, {"do": "add_user", "user": "gus"}, {"do": "set_role", "user": "gus", "role": "guest"}, CREATE, ADD,
             {"do": "protect", "on": True}]
    changes = [{**ADD, "sprint": "june"}, PLAN]
    refused = [{**command, **by} for command in changes for by in ({}, {"by": "gus"}, {"by": "bob"})]
    answers = run([*setup, *refused, *[{**command, "by": "ann"} for command in changes], LOOK, {**LOOK, "by": "gus"}])
    assert errors(answers[len(setup):]) == ["not_allowed"] * len(refused) + [None] * 4


@case("by_field", "add_sprint", "plan", "sprint")
def sprint_commands_check_by(run):
    values = [(None, "bad_value"), (" ", "bad_value"), ("bob", "unknown_user")]
    for command in ({**ADD, "sprint": "june"}, PLAN, LOOK):
        answers = run([CREATE, ADD, *[{**command, "by": value} for value, _ in values]])
        assert errors(answers[2:]) == [error for _, error in values], command


# `too_much_work` and the statements below are not shown by any of the three.
for command in ("add_sprint", "plan", "sprint"):
    exempt(command, "it changes no state and no assignee", "too_much_work", "waiting", "open_parts", "done_parts")
    exempt(command, "it carries no label", "label_form")
    exempt(command, "it carries no `parent`", "parent_values", "no_part_of_itself")
    exempt(command, "it adds no blocker", "no_cycle")
    exempt(command, "its name does not begin with `set_`", "set_answers_before")
    exempt(command, "its answer has no list of things that happened", "newest_first")
    exempt(command, "it refers to no user but the one in `by` (see `by_field`)", "unknown_user")
for command in ("add_sprint", "plan"):
    exempt(command, "it does not only read", "first_entries")
    exempt(command, "its answer has no percentage", "percentages")
    exempt(command, "its answer has no list of items", "item_lists")
    exempt(command, "answers no list, count or sum", "archived_hidden")
exempt("add_sprint", "it names no item", "archived_refused", "unknown_item")
exempt("sprint", "it names no item and leaves archived ones out", "archived_refused")
exempt("sprint", "it names no item", "unknown_item")
exempt("add_sprint", "it answers no sum of hours, and a new sprint holds none", "done_hours")
exempt("add_sprint", "it changes no item", "journaled", "journal_by", "journal_field_order")
exempt("sprint", "it only reads", "journaled", "journal_by", "journal_field_order", "show_every_field")
exempt("add_sprint", "it adds no field to an item", "show_every_field")
exempt("plan", "it changes only one field", "journal_field_order")
exempt("plan", "it adds nothing under a name, it only refers to a sprint", "names")
exempt("sprint", "it adds nothing", "names")


@case("answer_shape", "close_sprint")
def closing_a_sprint_answers_only_ok(run):
    assert run([ADD, JUNE, CLOSE])[-1] == {"ok": True}


@case("refused_changes_nothing", "close_sprint")
def a_refused_closing_leaves_the_sprint_open(run):
    answers = run([CREATE, ADD, {**JUNE, "capacity": 0}, {"do": "set_estimate", "item": 1, "hours": 2}, PLAN, CLOSE,
                   {"do": "show", "item": 1}, PLAN])
    assert errors(answers[-3:]) == ["sprint_full", None, None]
    assert answers[-2]["sprint"] == "may"


@case("error_order", "close_sprint")
def the_errors_of_closing_in_order(run):
    by = {"by": "bob"}
    answers = run([{**CLOSE, "into": "may", **by}, {**CLOSE, **by}, CLOSE])
    assert errors(answers) == ["bad_value", "unknown_user", "unknown_sprint"]


@case("protected", "close_sprint")
def only_members_close_sprints(run):
    setup = [ANN, {"do": "add_user", "user": "gus"}, {"do": "set_role", "user": "gus", "role": "guest"}, ADD, JUNE,
             {"do": "protect", "on": True}]
    refused = [{**CLOSE, **by} for by in ({}, {"by": "gus"}, {"by": "bob"})]
    answers = run([*setup, *refused, {**CLOSE, "by": "ann"}])
    assert errors(answers[len(setup):]) == ["not_allowed"] * 3 + [None]


@case("by_field", "close_sprint")
def closing_checks_by(run):
    values = [(None, "bad_value"), (" ", "bad_value"), ("bob", "unknown_user")]
    answers = run([ADD, JUNE, *[{**CLOSE, "by": value} for value, _ in values]])
    assert errors(answers[2:]) == [error for _, error in values]


@case("journaled", "close_sprint")
def closing_writes_only_the_moved_items(run):
    answers = run([CREATE, CREATE, ADD, JUNE, PLAN, {**PLAN, "item": 2}, {"do": "close", "item": 2}, CLOSE,
                   {"do": "journal", "item": 1, "first": 1}, {"do": "journal", "item": 2, "first": 1}])
    assert answers[-2]["entries"] == [{"field": "sprint", "from": "may", "to": "june", "by": None}]
    assert answers[-1]["entries"][0]["field"] == "state"


@case("journal_by", "close_sprint")
def closing_names_who_did_it(run):
    answers = run([ANN, CREATE, ADD, PLAN, {**CLOSE, "into": None, "by": " ann "}, {"do": "journal", "item": 1}])
    assert answers[-1]["entries"][0] == {"field": "sprint", "from": "may", "to": None, "by": "ann"}


@case("show_every_field", "close_sprint")
def show_follows_a_closing(run):
    answers = run([CREATE, ADD, JUNE, PLAN, CLOSE, {"do": "show", "item": 1}])
    assert answers[-1]["sprint"] == "june"


@case("done_hours", "close_sprint")
def done_hours_take_no_room_when_a_sprint_closes(run):
    answers = run([CREATE, ADD, {**JUNE, "capacity": 0}, {"do": "set_estimate", "item": 1, "hours": 6}, PLAN,
                   {"do": "close", "item": 1}, CLOSE])
    assert answers[-1] == {"ok": True}


@case("archived_refused", "close_sprint")
def closing_leaves_an_archived_item_as_it_is(run):
    answers = run([CREATE, ADD, JUNE, PLAN, {"do": "close", "item": 1}, {"do": "archive", "item": 1}, CLOSE,
                   {"do": "show", "item": 1}])
    assert errors(answers[-2:]) == [None, None]
    assert answers[-1]["sprint"] == "may"


@case("bulkable", "close_sprint")
def closing_cannot_be_given_in_bulk(run):
    answers = run([CREATE, ADD, JUNE, {"do": "bulk", "items": [1], "change": CLOSE}])
    assert answers[-1] == {"ok": False, "error": "bad_value"}


exempt("close_sprint", "it changes no state and no assignee", "too_much_work", "waiting", "open_parts", "done_parts")
exempt("close_sprint", "it carries no label", "label_form")
exempt("close_sprint", "it carries no `parent`", "parent_values", "no_part_of_itself")
exempt("close_sprint", "it adds no blocker", "no_cycle")
exempt("close_sprint", "its name does not begin with `set_`", "set_answers_before")
exempt("close_sprint", "its answer has no list of things that happened", "newest_first")
exempt("close_sprint", "it refers to no user but the one in `by` (see `by_field`)", "unknown_user")
exempt("close_sprint", "it does not only read", "first_entries")
exempt("close_sprint", "its answer has no percentage", "percentages")
exempt("close_sprint", "its answer has no list of items", "item_lists")
exempt("close_sprint", "answers no list, count or sum", "archived_hidden")
exempt("close_sprint", "it names no item", "unknown_item")
exempt("close_sprint", "it changes only one field", "journal_field_order")
exempt("close_sprint", "it adds nothing under a name, it only refers to sprints", "names")
