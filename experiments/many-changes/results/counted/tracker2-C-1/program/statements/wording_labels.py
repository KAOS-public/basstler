"""The command `rename_label`, and what the standing statements of the other files say about it.

The file is named to be loaded after the files whose standing statements it looks up.
"""

from kit import STATEMENTS, statement

ANN = {"do": "add_user", "user": "ann"}
CREATE = {"do": "create", "title": "a"}
RENAME = {"do": "rename_label", "label": "outside", "name": "garden"}


def do(name, item, **fields):
    return {"do": name, "item": item, **fields}


def label(item, text="outside"):
    return do("add_label", item, label=text)


LABELLED = [CREATE, label(1)]


def errors(answers):
    return [answer.get("error") for answer in answers]


def case(name, *commands):
    return STATEMENTS[name].case(*commands)


def exempt(reason, *names):
    for name in names:
        STATEMENTS[name].exempt_command("rename_label", reason)


renaming_labels = statement(
    "renaming_labels",
    "`rename_label` with `label` and `name`, both labels (see `label_form`), answers only `ok`. `name` is the new label "
    "and is held to `names`; `label` is the one it replaces and has no length limit. On every item that has `label` "
    "and is not archived, whatever its state, `label` is taken out of `labels` and `name` is put in; an item that "
    "already has `name` has it once. Archived items stay as they are, also after they are unarchived later. Items "
    "without `label` are not changed. It is accepted and changes nothing when no item that is not archived has `label`, "
    "and when `label` and `name` are the same label.")


@renaming_labels.case()
def the_label_is_replaced_on_all_items_that_have_it(run):
    given = [CREATE, CREATE, CREATE, label(1), label(1, "door"), label(2), label(2, "garden"), label(3, "out"),
             do("start", 1), do("close", 2)]
    answers = run([*given, RENAME, *[do("show", item) for item in (1, 2, 3)]])
    assert answers[-4] == {"ok": True}
    assert [a["labels"] for a in answers[-3:]] == [["door", "garden"], ["garden"], ["out"]]


@renaming_labels.case()
def an_archived_item_keeps_the_label(run):
    answers = run([*LABELLED, CREATE, label(2), do("close", 1), do("archive", 1), RENAME, do("show", 1),
                   do("show", 2), do("unarchive", 1), do("show", 1)])
    assert answers[-5] == {"ok": True}
    assert [answers[i]["labels"] for i in (-4, -3, -1)] == [["outside"], ["garden"], ["outside"]]


@renaming_labels.case()
def a_missing_or_equal_label_changes_nothing(run):
    given = [*LABELLED, {**RENAME, "label": "door"}, {**RENAME, "label": "x" * 20}, {**RENAME, "name": " OUTSIDE "}]
    answers = run([*given, do("show", 1), do("journal", 1)])
    assert answers[2:-2] == [{"ok": True}] * 3
    assert answers[-2]["labels"] == ["outside"]
    assert len(answers[-1]["entries"]) == 1


@case("label_form", "rename_label")
def both_labels_of_a_renaming_have_the_form(run):
    answers = run([*LABELLED, {**RENAME, "label": " OutSide\t", "name": " Garden\n"}, do("show", 1)])
    assert answers[-1]["labels"] == ["garden"]
    given = [{**RENAME, field: value} for field in ("label", "name") for value in ("", " \t ", None, 1, ["a"])]
    given += [{"do": "rename_label", "label": "a"}, {"do": "rename_label", "name": "a"}]
    assert errors(run(given)) == ["bad_value"] * len(given)


@case("names", "rename_label")
def the_new_label_has_at_most_twelve_characters(run):
    answers = run([*LABELLED, {**RENAME, "name": "b" * 13}, {**RENAME, "name": " " + "A" * 12 + " "}, do("show", 1)])
    assert errors(answers[2:4]) == ["bad_value", None]
    assert answers[-1]["labels"] == ["a" * 12]


@case("answer_shape", "rename_label")
def renaming_answers_only_ok(run):
    assert run([RENAME]) == [{"ok": True}]


@case("refused_changes_nothing", "rename_label")
def a_refused_renaming_keeps_the_labels(run):
    answers = run([*LABELLED, {**RENAME, "name": "b" * 13}, {**RENAME, "by": "bob"}, do("show", 1)])
    assert errors(answers[2:4]) == ["bad_value", "unknown_user"]
    assert answers[-1]["labels"] == ["outside"]


@case("error_order", "rename_label")
def the_errors_of_renaming_in_order(run):
    answers = run([{**RENAME, "name": "", "by": "bob"}, {**RENAME, "by": "bob"}, {"do": "protect", "on": True},
                   {**RENAME, "name": ""}])
    assert errors(answers) == ["bad_value", "unknown_user", None, "not_allowed"]


@case("protected", "rename_label")
def only_members_rename_labels(run):
    setup = [ANN, {"do": "add_user", "user": "gus"}, {"do": "set_role", "user": "gus", "role": "guest"},
             {"do": "protect", "on": True}]
    refused = [{**RENAME, **by} for by in ({}, {"by": "gus"}, {"by": "bob"}, {"by": None})]
    answers = run([*setup, *refused, {**RENAME, "by": "ann"}])
    assert errors(answers[len(setup):]) == ["not_allowed"] * len(refused) + [None]


@case("by_field", "rename_label")
def renaming_checks_by(run):
    values = [(None, "bad_value"), (" ", "bad_value"), ("bob", "unknown_user")]
    answers = run([ANN, *[{**RENAME, "by": value} for value, _ in values]])
    assert errors(answers[1:]) == [error for _, error in values]


@case("journaled", "rename_label")
def renaming_is_written_in_each_changed_item(run):
    answers = run([*LABELLED, CREATE, RENAME, {"do": "journal", "item": 1, "first": 1}, {"do": "journal", "item": 2}])
    assert answers[-2]["entries"] == [{"field": "labels", "from": ["outside"], "to": ["garden"], "by": None}]
    assert answers[-1]["entries"] == []


@case("journal_by", "rename_label")
def renaming_names_who_did_it(run):
    answers = run([ANN, *LABELLED, {**RENAME, "by": " ann "}, {"do": "journal", "item": 1, "first": 1}])
    assert answers[-1]["entries"][0]["by"] == "ann"


@case("notices", "rename_label")
def the_watchers_are_told_of_a_renaming(run):
    answers = run([ANN, *LABELLED, CREATE, label(2), do("watch", 2, user="ann"), do("watch", 1, user="ann"), RENAME,
                   {"do": "inbox", "user": "ann"}])
    assert answers[-1]["notices"] == [{"item": 1, "field": "labels"}, {"item": 2, "field": "labels"}]


@case("show_every_field", "rename_label")
def show_follows_a_renaming(run):
    assert run([*LABELLED, RENAME, do("show", 1)])[-1]["labels"] == ["garden"]


@case("archived_refused", "rename_label")
def renaming_passes_over_an_archived_item(run):
    given = [*LABELLED, do("close", 1), do("archive", 1), do("journal", 1), do("show", 1)]
    answers = run([*given, RENAME, do("journal", 1), do("show", 1)])
    assert answers[-3] == {"ok": True}
    assert answers[-2:] == answers[-5:-3]


@case("bulkable", "rename_label")
def renaming_cannot_be_given_in_bulk(run):
    answers = run([*LABELLED, {"do": "bulk", "items": [1], "change": RENAME}])
    assert answers[-1] == {"ok": False, "error": "bad_value"}


exempt("it changes no state and no assignee", "too_much_work", "waiting", "open_parts", "done_parts")
exempt("it changes no estimate, sprint or done state", "sprint_full")
exempt("it carries no `parent`", "parent_values", "no_part_of_itself")
exempt("it adds no blocker", "no_cycle")
exempt("its name does not begin with `set_`", "set_answers_before")
exempt("its answer has no list", "item_lists", "newest_first")
exempt("it does not only read", "first_entries")
exempt("its answer has no percentage", "percentages")
exempt("its answer has no list, count or sum", "archived_hidden")
exempt("it answers no sum of hours and has no limit on them", "done_hours")
exempt("it names no item", "unknown_item")
exempt("it refers to no sprint", "unknown_sprint")
exempt("it refers to no user but the one in `by` (see `by_field`)", "unknown_user")
exempt("it changes only one field", "journal_field_order")
exempt("it keeps nothing about a user and does not end the archiving of an item", "removed_users")
