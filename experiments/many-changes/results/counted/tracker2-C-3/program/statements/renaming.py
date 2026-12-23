"""Renaming labels."""

from kit import STATEMENTS, statement
from world import (ANN, BOB, CLOSE, CREATE, JOURNAL, OK, SHOW, START, add, archive, bulk, by, entry, error, inbox,
                   protect, search, set_role, shown, unarchive, watch)


def rename(label="outside", name="garden"):
    return {"do": "rename_label", "label": label, "name": name}


renaming = statement(
    "rename_label",
    "`rename_label` with `label` and `name` answers only `ok` and replaces the label `label` by the label `name` on "
    "every item that has `label` and is not archived, in any state; it names no item. Such an item loses `label` and "
    "has `name` once, also when it had `name` before, and its `labels` stay in order (see `labels`). Both fields "
    "are labels (see `label_form`); `name` is the one added, so it is also bound by `own_names`, while a `label` too "
    "long to be added is simply on no item. Items without `label` do not change. Archived items stay as they are, "
    "keeping `label` also when later unarchived. It is accepted when no item has `label`, and when `label` and "
    "`name` are the same label, which changes nothing.",
)


@renaming.case()
def every_item_with_the_label_gets_the_new_one_in_any_state(run):
    build = [CREATE, CREATE, CREATE, CREATE, add("outside"), add("door"), add("outside", 2), add("paint", 2),
             add("outside", 3), add("door", 4), {**START, "item": 2}, {"do": "close", "item": 3}]
    answers = run([*build, rename(), *[shown(number) for number in (1, 2, 3, 4)]])[len(build):]
    assert answers[0] == OK
    assert [answer["labels"] for answer in answers[1:]] == [["door", "garden"], ["garden", "paint"], ["garden"], ["door"]]
    assert [answer["state"] for answer in answers[1:]] == ["open", "doing", "done", "open"]


@renaming.case()
def an_item_with_the_new_label_has_it_once(run):
    assert run([CREATE, add("outside"), add("garden"), rename(), SHOW])[-1]["labels"] == ["garden"]


@renaming.case()
def a_label_renamed_to_itself_or_on_no_item_changes_nothing(run):
    asks = [rename("outside", " OUTSIDE "), rename("door"), rename("abcdefghijklm")]
    answers = run([CREATE, add("outside"), *asks, SHOW, JOURNAL])[2:]
    assert answers[:3] == [OK] * 3
    assert answers[3]["labels"] == ["outside"]
    assert len(answers[4]["entries"]) == 1


def rule(name):
    """A statement of another file, which the checker has loaded before this one."""
    return STATEMENTS[name]


@rule("answer_form").case("rename_label")
def renaming_answers_only_ok(run):
    assert run([rename()]) == [OK]


@rule("label_form").case("rename_label")
def both_labels_are_trimmed_lowered_and_not_empty(run):
    asks = [rename(" OutSide\t", "\n GARDEN "), rename(label=" "), rename(name=""), rename(name=" \t")]
    answers = run([CREATE, add("outside"), *asks, SHOW])[2:]
    assert answers[:4] == [OK, *[error("bad_value")] * 3]
    assert answers[4]["labels"] == ["garden"]


@rule("own_names").case("rename_label")
def the_new_label_is_at_most_twelve_long(run):
    asks = [rename(name="abcdefghijklm"), rename(name=" abcdefghijkl ")]
    answers = run([CREATE, add("outside"), *asks, SHOW])[2:]
    assert answers[:2] == [error("bad_value"), OK]
    assert answers[2]["labels"] == ["abcdefghijkl"]


@rule("refused_changes_nothing").case("rename_label")
def a_refused_renaming_keeps_the_labels(run):
    asks = [rename(name=" "), by("eve", rename())]
    answers = run([CREATE, add("outside"), *asks, SHOW, JOURNAL])[2:]
    assert answers[:2] == [error("bad_value"), error("unknown_user")]
    assert answers[2]["labels"] == ["outside"]
    assert len(answers[3]["entries"]) == 1


@rule("error_order").case("rename_label")
def not_allowed_then_bad_value_then_unknown_user(run):
    asks = [by("eve", rename(name=" ")), by("eve", rename()), by("ann", protect(True)), by("eve", rename(name=" "))]
    answers = run([ANN, *asks])[1:]
    assert [answers[0], answers[1], answers[3]] == [error("bad_value"), error("unknown_user"), error("not_allowed")]


@rule("unknown_user").case("rename_label")
def renaming_by_a_missing_user_is_refused(run):
    assert run([by("eve", rename())]) == [error("unknown_user")]


@rule("protected").case("rename_label")
def only_members_rename_while_protected(run):
    build = [ANN, BOB, set_role("bob", "guest"), by("ann", protect(True))]
    asks = [rename(), by("bob", rename()), by("ann", rename())]
    assert run([*build, *asks])[len(build):] == [error("not_allowed")] * 2 + [OK]


@rule("show_every_field").case("rename_label")
def the_new_label_is_shown(run):
    assert run([CREATE, add("outside"), rename(), SHOW])[-1]["labels"] == ["garden"]


@rule("journaled").case("rename_label")
def every_renamed_item_gets_one_entry(run):
    build = [CREATE, CREATE, add("outside"), add("outside", 2), rename()]
    answers = run([*build, JOURNAL, {**JOURNAL, "item": 2}])[-2:]
    assert [answer["entries"][0] for answer in answers] == [entry("labels", ["outside"], ["garden"])] * 2
    assert [len(answer["entries"]) for answer in answers] == [2, 2]


@rule("journal_by").case("rename_label")
def renaming_names_its_giver(run):
    answers = run([ANN, CREATE, add("outside"), by("ann", rename()), JOURNAL])
    assert answers[-1]["entries"][0] == entry("labels", ["outside"], ["garden"], "ann")


@rule("notified").case("rename_label")
def watchers_are_told_of_the_renamed_label(run):
    answers = run([ANN, CREATE, add("outside"), watch(), rename(), inbox()])
    assert answers[-1]["notices"] == [{"item": 1, "field": "labels"}]


@rule("archived_hidden").case("rename_label")
def a_renaming_brings_back_no_archived_item(run):
    build = [CREATE, add("outside"), CLOSE, archive(), rename()]
    assert run([*build, search(label="garden"), search(label="outside")])[-2:] == [{"ok": True, "items": []}] * 2


@rule("archived_frozen").case("rename_label")
def archived_items_keep_the_old_label(run):
    build = [CREATE, CREATE, add("outside"), add("outside", 2), CLOSE, archive()]
    answers = run([*build, JOURNAL, rename(), SHOW, JOURNAL, shown(2), unarchive(), SHOW])[len(build):]
    assert answers[1] == OK
    assert answers[3] == answers[0]
    assert [answers[i]["labels"] for i in (2, 4, 6)] == [["outside"], ["garden"], ["outside"]]


@rule("bulk_change").case("rename_label", "bulk")
def renaming_is_not_for_one_item(run):
    ask = bulk([1], "rename_label", label="outside", name="garden")
    assert run([CREATE, ask])[-1] == error("bad_value")


for name, reason in (
        ("first", "it does not only read"), ("unknown_item", "it names no item"),
        ("set_before", "its name does not begin with set_"), ("percentages", "its answer has no percentage"),
        ("item_lists", "its answer has no list of items"),
        ("newest_first", "its answer has no list of things that happened"),
        ("done_gets_no_blocker", "it gives no item a blocker"), ("blocked", "it changes no state"),
        ("no_cycles", "it makes no item wait for another"), ("no_part_of_itself", "it makes no item a part of another"),
        ("open_parts", "it changes no state"), ("done_has_done_parts", "it changes no state or parent"),
        ("done_hours_count_nowhere", "it sums no hours and has no limit on them"),
        ("work_limit", "it changes no state or assignee"),
        ("unknown_sprint", "it names no sprint"), ("sprint_full", "it changes no hours, state or sprint")):
    rule(name).exempt_command("rename_label", reason)
