"""The journal of the changes of each item."""

from kit import standing, statement

CREATE = {"do": "create", "title": "Paint the door"}
SHOW = {"do": "show", "item": 1}
START = {"do": "start", "item": 1}
CLOSE = {"do": "close", "item": 1}
REOPEN = {"do": "reopen", "item": 1}
JOURNAL = {"do": "journal", "item": 1}


def prioritize(priority):
    return {"do": "set_priority", "item": 1, "priority": priority}


def entry(field, old, new, by=None):
    return {"field": field, "from": old, "to": new, "by": by}


reading = statement(
    "journal_of_an_item",
    "`journal` with `item` answers `entries`, the list of the journal entries of that item only, oldest first. Each "
    "entry is an object with exactly `field`, the name of a field as `show` gives it, `from` and `to`, its values "
    "before and after, as `show` gives them, and `by` (see `journal_names_the_giver`). A number without an item is refused with `unknown_item`.",
)


@reading.case()
def entries_are_oldest_first(run):
    answers = run([CREATE, START, prioritize(1), CLOSE, REOPEN, JOURNAL])
    assert answers[-1] == {"ok": True, "entries": [
        entry("state", "open", "doing"),
        entry("priority", 3, 1),
        entry("state", "doing", "done"),
        entry("state", "done", "open"),
    ]}


@reading.case()
def each_item_has_its_own_journal(run):
    answers = run([CREATE, CREATE, {"do": "start", "item": 2}, JOURNAL, {"do": "journal", "item": 2}])
    assert [a["entries"] for a in answers[-2:]] == [[], [entry("state", "open", "doing")]]


@reading.case()
def numbers_without_an_item_are_unknown(run):
    commands = [{"do": "journal", "item": n} for n in (0, -1, 2)]
    assert run([CREATE, *commands])[1:] == [{"ok": False, "error": "unknown_item"}] * len(commands)


recorded = standing(
    "every_change_is_journaled",
    "Every change of any field that `show` gives, by whatever command, also by commands and in fields added later, is "
    "one entry in the journal of that item. What counts is the value before and after the whole command: a field that "
    "has the same value again gets no entry. When one command changes several fields of an item, the entries come in "
    "the alphabetical order of the field names. Creating an item writes nothing into its own journal; what it changes "
    "in other items is written into theirs. Design: `execute` in `commands.py` "
    "compares all items before and after each command, so no command writes entries itself.",
)


@recorded.case("create")
def creating_writes_nothing(run):
    answers = run([CREATE, JOURNAL, START, CREATE, JOURNAL])
    assert answers[1]["entries"] == []
    assert answers[4]["entries"] == [entry("state", "open", "doing")]


@recorded.case("start", "close", "reopen")
def state_changes_are_entries(run):
    answers = run([CREATE, START, CLOSE, REOPEN, JOURNAL])
    assert answers[-1]["entries"] == [
        entry("state", "open", "doing"), entry("state", "doing", "done"), entry("state", "done", "open")
    ]


@recorded.case("set_priority")
def only_another_priority_is_an_entry(run):
    answers = run([CREATE, prioritize(3), JOURNAL, prioritize(5), prioritize(5), JOURNAL])
    assert answers[2]["entries"] == []
    assert answers[-1]["entries"] == [entry("priority", 3, 5)]


@recorded.case("search")
def searching_writes_nothing(run):
    answers = run([CREATE, START, JOURNAL, {"do": "search", "text": "door"}, JOURNAL])
    assert answers[2]["entries"] == answers[-1]["entries"] == [entry("state", "open", "doing")]


@recorded.case("show", "list", "journal")
def reading_writes_nothing(run):
    answers = run([CREATE, START, JOURNAL, SHOW, {"do": "list"}, JOURNAL, JOURNAL])
    assert answers[2]["entries"] == answers[-1]["entries"] == [entry("state", "open", "doing")]


@recorded.case("edit")
def only_another_title_is_an_entry(run):
    edit = {"do": "edit", "item": 1, "title": " Paint the door "}
    answers = run([CREATE, edit, JOURNAL, {**edit, "title": "Sweep"}, JOURNAL])
    assert answers[2]["entries"] == []
    assert answers[-1]["entries"] == [entry("title", "Paint the door", "Sweep")]


@recorded.case("add_label", "remove_label")
def only_other_labels_are_an_entry(run):
    add = {"do": "add_label", "item": 1, "label": "b"}
    remove = {**add, "do": "remove_label"}
    answers = run([CREATE, remove, add, add, {**add, "label": "a"}, remove, remove, JOURNAL])
    assert answers[-1]["entries"] == [
        entry("labels", [], ["b"]), entry("labels", ["b"], ["a", "b"]), entry("labels", ["a", "b"], ["a"])
    ]


@recorded.case("assign")
def only_another_assignee_is_an_entry(run):
    assign = {"do": "assign", "item": 1, "user": "ann"}
    nobody = {**assign, "user": None}
    answers = run([CREATE, {"do": "add_user", "user": "ann"}, nobody, assign, assign, nobody, JOURNAL])
    assert answers[-1]["entries"] == [entry("assignee", None, "ann"), entry("assignee", "ann", None)]


@recorded.case("add_user")
def adding_a_user_writes_nothing(run):
    answers = run([CREATE, {"do": "add_user", "user": "ann"}, JOURNAL])
    assert answers[-1]["entries"] == []


@recorded.case("block", "unblock")
def only_other_blockers_are_an_entry(run):
    block = {"do": "block", "item": 1, "blocker": 2}
    unblock = {**block, "do": "unblock"}
    answers = run([CREATE, CREATE, unblock, block, block, unblock, unblock, JOURNAL, {"do": "journal", "item": 2}])
    assert answers[-2]["entries"] == [entry("blocked_by", [], [2]), entry("blocked_by", [2], [])]
    assert answers[-1]["entries"] == []


@recorded.case("set_parent", "create")
def parents_and_automatic_reopening_are_entries(run):
    part = {"do": "set_parent", "item": 2, "parent": 1}
    journals = [JOURNAL, {"do": "journal", "item": 2}]
    answers = run([CREATE, CREATE, part, part, *journals, CLOSE, {**CREATE, "parent": 2}, *journals])
    assert [a["entries"] for a in answers[4:6]] == [[], [entry("parent", None, 1)]]
    assert answers[6] == {"ok": False, "error": "open_parts"}
    done = run([CREATE, {**CREATE, "parent": 1}, {"do": "close", "item": 2}, CLOSE, {**CREATE, "parent": 2},
                *journals, {"do": "journal", "item": 3}])[-3:]
    reopened = [entry("state", "open", "done"), entry("state", "done", "open")]
    assert [a["entries"] for a in done] == [reopened, reopened, []]


@recorded.case("archive", "unarchive")
def archiving_and_bringing_back_are_entries(run):
    commands = [{"do": "archive", "item": 1}, {"do": "unarchive", "item": 1}]
    answers = run([CREATE, CLOSE, *commands, JOURNAL])
    assert answers[-1]["entries"][1:] == [entry("archived", False, True), entry("archived", True, False)]


@recorded.case("set_estimate")
def only_another_estimate_is_an_entry(run):
    estimate = {"do": "set_estimate", "item": 1, "hours": 0}
    answers = run([CREATE, estimate, JOURNAL, {**estimate, "hours": 3}, {**estimate, "hours": 3}, JOURNAL])
    assert answers[2]["entries"] == []
    assert answers[-1]["entries"] == [entry("estimate", 0, 3)]


@recorded.case("load")
def asking_for_the_load_writes_nothing(run):
    answers = run([CREATE, {"do": "add_user", "user": "ann"}, {"do": "load", "user": "ann"}, JOURNAL])
    assert answers[-1]["entries"] == []

for command in ("set_role", "protect"):
    recorded.exempt_command(command, "it changes no item")
