"""Renaming labels."""

from kit import STATEMENTS, statement

CREATE = {"do": "create", "title": "a"}
SHOW = {"do": "show", "item": 1}
JOURNAL = {"do": "journal", "item": 1}
CLOSE = {"do": "close", "item": 1}
ARCHIVE = {"do": "archive", "item": 1}
UNARCHIVE = {"do": "unarchive", "item": 1}
RENAME = {"do": "rename_label", "label": "outside", "name": "garden"}
ANN = {"do": "add_user", "user": "ann"}
OK = {"ok": True}


def rejected(code):
    return {"ok": False, "error": code}


BAD = rejected("bad_value")


def add(label, item=1):
    return {"do": "add_label", "item": item, "label": label}


def labels(run, commands, count=1):
    """The labels of the items 1 to `count` after the commands."""
    shows = [{**SHOW, "item": number} for number in range(1, count + 1)]
    return [answer["labels"] for answer in run([*commands, *shows])[-count:]]


rename_label = statement(
    "rename-label",
    "`rename_label` with `label` and `name`, two labels (see `label-form`; `name` is one too, so it is trimmed and "
    "lowered like `label`), replaces the label `label` by the label `name` on every item that has it and is not "
    "archived, in every state, and answers with no further field. It names no item. An item that already has `name` "
    "then has it once, and its labels stay in order (see `labels`). Archived items stay as they are, without refusing "
    "the command. `name` follows `names` (at most 12 characters); `label` has no length limit, as for "
    "`remove_label`. Both are checked before anything changes. A label that no item has, and `name` equal to `label` "
    "(after trimming and lowering), are accepted and change nothing. The match is of the whole label.")


@rename_label.case()
def every_item_with_the_label_gets_the_new_one(run):
    setup = [CREATE, CREATE, CREATE, CREATE, add("outside"), add("wood"), add("attic"), add("outside", 2),
             add("out", 3), {**CLOSE, "item": 2}, {"do": "start", "item": 4}, add("outside", 4)]
    assert run([*setup, RENAME])[-1] == OK
    assert labels(run, [*setup, RENAME], 4) == [["attic", "garden", "wood"], ["garden"], ["out"], ["garden"]]


@rename_label.case()
def an_item_with_both_has_the_new_one_once(run):
    assert labels(run, [CREATE, add("outside"), add("garden"), RENAME]) == [["garden"]]


@rename_label.case()
def archived_items_stay_as_they_are(run):
    setup = [CREATE, CREATE, add("outside"), add("outside", 2), CLOSE, ARCHIVE]
    assert run([*setup, RENAME])[-1] == OK
    assert labels(run, [*setup, RENAME], 2) == [["outside"], ["garden"]]
    assert labels(run, [*setup, RENAME, UNARCHIVE]) == [["outside"]]


@rename_label.case()
def a_missing_or_equal_label_changes_nothing(run):
    setup = [CREATE, add("outside"), JOURNAL]
    same = {**RENAME, "name": " OUTSIDE "}
    absent = {**RENAME, "label": "a" * 13}
    answers = run([*setup, same, absent, {**RENAME, "label": "out"}, JOURNAL, SHOW])
    assert answers[3:6] == [OK] * 3
    assert answers[-2] == answers[2] and answers[-1]["labels"] == ["outside"]
    assert run([RENAME]) == [OK]


@STATEMENTS["label-form"].case("rename_label")
def both_labels_of_a_renaming_are_trimmed_and_lowered(run):
    command = {**RENAME, "label": " \t OutSide\n", "name": "  GARDEN "}
    assert labels(run, [CREATE, add("outside"), command]) == [["garden"]]
    values = ("", " \t\n", None, 1, True, ["a"])
    commands = [{**RENAME, key: value} for key in ("label", "name") for value in values]
    commands += [{"do": "rename_label", "label": "outside"}, {"do": "rename_label", "name": "garden"}]
    assert run(commands) == [BAD] * len(commands)


@STATEMENTS["names"].case("rename_label")
def the_new_label_is_at_most_12_long(run):
    longest = {**RENAME, "name": "  abcdefghijkl \t"}
    assert run([{**RENAME, "name": "a" * 13}, longest]) == [BAD, OK]
    assert labels(run, [CREATE, add("outside"), longest]) == [["abcdefghijkl"]]


@STATEMENTS["answer-shape"].case("rename_label")
def renaming_answers_only_ok_or_an_error(run):
    assert run([RENAME, {**RENAME, "name": ""}]) == [OK, BAD]


@STATEMENTS["one-line-each"].case("rename_label")
def renaming_gets_one_answer(run):
    assert [a["ok"] for a in run([{"do": "rename_label"}, RENAME, CREATE])] == [False, True, True]


@STATEMENTS["in-memory"].case("rename_label")
def a_renaming_is_forgotten(run):
    run([CREATE, add("outside"), RENAME])
    assert labels(run, [CREATE, add("outside")]) == [["outside"]]


@STATEMENTS["refused-changes-nothing"].case("rename_label")
def a_refused_renaming_changes_nothing(run):
    looks = [SHOW, JOURNAL]
    refused = [{**RENAME, "name": "a" * 13}, {**RENAME, "name": " "}, {**RENAME, "label": None}]
    answers = run([CREATE, add("outside"), *looks, *refused, *looks])
    assert answers[-2:] == answers[2:4]


@STATEMENTS["error-order"].case("rename_label")
def renaming_is_not_allowed_before_its_values_are_read(run):
    answers = run([{"do": "protect", "on": True}, {"do": "rename_label"}])
    assert answers[-1] == rejected("not_allowed")


@STATEMENTS["protection"].case("rename_label")
def only_members_rename_labels(run):
    setup = [ANN, {"do": "add_user", "user": "gus"}, {"do": "set_role", "user": "gus", "role": "guest"}, CREATE,
             add("outside"), {"do": "protect", "on": True}]
    for giver in (None, "gus", "bob", 1):
        assert run([*setup, {**RENAME, "by": giver}])[-1] == rejected("not_allowed"), giver
    assert run([*setup, {**RENAME, "by": " ann "}])[-1] == OK


@STATEMENTS["journalled"].case("rename_label")
def every_renamed_item_gets_an_entry(run):
    setup = [CREATE, CREATE, add("outside"), add("outside", 2), add("garden", 2)]
    answers = run([*setup, RENAME, JOURNAL, {**JOURNAL, "item": 2}])
    assert answers[-2]["entries"][0] == {"field": "labels", "from": ["outside"], "to": ["garden"], "by": None}
    assert answers[-1]["entries"][0] == {"field": "labels", "from": ["garden", "outside"], "to": ["garden"],
                                         "by": None}


@STATEMENTS["journal-by"].case("rename_label")
def a_renaming_names_its_giver(run):
    answers = run([CREATE, add("outside"), {**RENAME, "by": " ann "}, JOURNAL])
    assert answers[-1]["entries"][0]["by"] == "ann"


@STATEMENTS["notices"].case("rename_label")
def watchers_hear_of_a_renaming(run):
    setup = [ANN, CREATE, add("outside"), {"do": "watch", "item": 1, "user": "ann"}]
    answer = run([*setup, RENAME, {"do": "inbox", "user": "ann"}])[-1]
    assert answer["notices"] == [{"item": 1, "field": "labels"}]


@STATEMENTS["show-every-field"].case("rename_label")
def show_follows_a_renaming(run):
    assert labels(run, [CREATE, add("outside"), RENAME]) == [["garden"]]


@STATEMENTS["archived-is-refused"].case("rename_label")
def a_renaming_does_not_change_an_archived_item(run):
    setup = [CREATE, add("outside"), CLOSE, ARCHIVE]
    answers = run([*setup, SHOW, JOURNAL, RENAME, SHOW, JOURNAL])
    assert answers[-3] == OK and answers[-2:] == answers[4:6]


@STATEMENTS["bulk-takes-item-commands"].case("rename_label", "bulk")
def bulk_does_not_rename_labels(run):
    assert run([CREATE, {"do": "bulk", "items": [1], "change": RENAME}])[-1] == BAD


for name, reason in {
        "unknown-item": "it names no item",
        "first": "it changes something",
        "set-answers-before": "its name does not begin with set_",
        "percentages": "its answer has no percentage",
        "item-lists": "its answer has no list of items",
        "newest-first": "its answer has no list of things that happened",
        "unknown-user": "it names no user",
        "blocked": "it changes no state",
        "no-cycles": "it makes no item wait",
        "done-takes-no-blocker": "it gives no item a blocker",
        "no-part-cycles": "it sets no parent",
        "open-parts": "it changes no state to done",
        "reopen-over-open-parts": "it cannot leave a done item with a part that is not done",
        "archived-is-hidden": "its answer has no list of items, count or sum",
        "archived-counts-as-done": "it does not ask whether a blocker or part is done",
        "done-hours-count-nowhere": "its answer has no sum of hours and it has no limit on them",
        "too-much-work": "it makes no item doing and gives no user a doing item",
        "unknown-sprint": "it names no sprint",
        "sprint-full": "it cannot raise the hours of a sprint",
        "removed-user-leaves-nothing": "it does nothing that depends on whose item or what a user has",
}.items():
    STATEMENTS[name].exempt_command("rename_label", reason)
