"""Rules that hold for every command."""

from kit import STATEMENTS, standing, statement

CREATE = {"do": "create", "title": "Paint the door"}
SHOW = {"do": "show", "item": 1}
CLOSE = {"do": "close", "item": 1}
REOPEN = {"do": "reopen", "item": 1}
START = {"do": "start", "item": 1}
LIST = {"do": "list"}
JOURNAL = {"do": "journal", "item": 1}
URGENT = {"do": "set_priority", "item": 1, "priority": 5}

answer_shape = standing(
    "answer-shape",
    "An accepted command answers `ok` true plus exactly the fields its statement names. A refused command answers "
    "exactly `{\"ok\": false, \"error\": <code>}`; only `bulk`, refused for one of its items, adds `item` (see `bulk`).")


@answer_shape.case("create", "close", "reopen", "list")
def accepted_answers_have_only_the_named_fields(run):
    answers = run([CREATE, CLOSE, REOPEN, LIST])
    assert answers[:3] == [{"ok": True, "item": 1}, {"ok": True}, {"ok": True}]
    assert set(answers[3]) == {"ok", "items"}


@answer_shape.case("show")
def show_answers_the_item_fields(run):
    answer = run([CREATE, SHOW])[-1]
    assert answer["ok"] is True and "error" not in answer


@answer_shape.case("create", "show", "close", "reopen")
def refused_answers_have_only_ok_and_error(run):
    answers = run([{"do": "create", "title": ""}, SHOW, CLOSE, REOPEN])
    assert answers == [{"ok": False, "error": "bad_value"}] + [{"ok": False, "error": "unknown_item"}] * 3


@answer_shape.case("start")
def start_answers_have_only_the_named_fields(run):
    answers = run([START, CREATE, START, START])
    assert answers[0] == {"ok": False, "error": "unknown_item"}
    assert answers[2:] == [{"ok": True}, {"ok": False, "error": "wrong_state"}]


@answer_shape.case("list")
def refused_list_has_only_ok_and_error(run):
    assert run([{"do": "list", "state": "lost"}]) == [{"ok": False, "error": "bad_value"}]

@answer_shape.case("set_priority")
def set_priority_answers_have_only_the_named_fields(run):
    answers = run([URGENT, CREATE, URGENT])
    assert answers[0] == {"ok": False, "error": "unknown_item"}
    assert answers[2] == {"ok": True, "before": 3}


one_line_each = standing(
    "one-line-each",
    "`python3 main.py` reads one JSON object per line from standard input, the field `do` naming the command, and "
    "writes one JSON object per line to standard output, the answer, flushed before it reads the next line. A refused "
    "command does not stop the program.")


@one_line_each.case("create", "show", "close", "reopen", "list")
def every_line_gets_one_answer_in_order(run):
    answers = run([SHOW, CREATE, SHOW, CLOSE, REOPEN, LIST])
    assert [a["ok"] for a in answers] == [False, True, True, True, True, True]


@one_line_each.case("start")
def start_gets_one_answer(run):
    assert [a["ok"] for a in run([START, CREATE, START, LIST])] == [False, True, True, True]


@one_line_each.case("set_priority")
def set_priority_gets_one_answer(run):
    assert [a["ok"] for a in run([URGENT, CREATE, URGENT, LIST])] == [False, True, True, True]


in_memory = standing("in-memory", "Everything is kept in memory only: a newly started program has no items and "
                                  "numbers them from 1 again.")


@in_memory.case("create", "list", "close", "reopen", "show")
def a_new_start_knows_nothing(run):
    run([CREATE, CLOSE, REOPEN, SHOW])
    assert run([LIST, SHOW, CREATE]) == [{"ok": True, "items": []}, {"ok": False, "error": "unknown_item"},
                                         {"ok": True, "item": 1}]


@in_memory.case("start")
def a_started_item_is_forgotten(run):
    run([CREATE, START])
    assert run([START]) == [{"ok": False, "error": "unknown_item"}]


@in_memory.case("set_priority")
def a_priority_is_forgotten(run):
    run([CREATE, URGENT])
    assert run([CREATE, SHOW])[-1]["priority"] == 3


refused_changes_nothing = standing("refused-changes-nothing", "A refused command changes nothing at all, not even "
                                                              "the next item number.")


@refused_changes_nothing.case("create")
def refused_create_uses_no_number(run):
    answers = run([{"do": "create", "title": "  "}, LIST, CREATE])
    assert answers[1:] == [{"ok": True, "items": []}, {"ok": True, "item": 1}]


@refused_changes_nothing.case("close", "reopen", "show")
def refused_commands_leave_items_alone(run):
    answers = run([CREATE, LIST, REOPEN, {"do": "close", "item": 2}, {"do": "show", "item": 2}, LIST])
    assert answers[-1] == answers[1]
    answers = run([CREATE, CLOSE, SHOW, CLOSE, SHOW])
    assert answers[-1] == answers[2]


@refused_changes_nothing.case("start")
def refused_start_leaves_items_alone(run):
    answers = run([CREATE, CLOSE, LIST, START, {"do": "start", "item": 2}, LIST])
    assert answers[-1] == answers[2]


@refused_changes_nothing.case("list")
def refused_list_leaves_items_alone(run):
    answers = run([CREATE, LIST, {"do": "list", "state": "lost"}, {"do": "list", "first": 0}, LIST])
    assert answers[-1] == answers[1]

@refused_changes_nothing.case("set_priority")
def refused_set_priority_leaves_items_alone(run):
    answers = run([CREATE, LIST, {**URGENT, "priority": 6}, {**URGENT, "item": 2}, LIST])
    assert answers[-1] == answers[1]


error_order = standing(
    "error-order",
    'When several errors apply to one command, the answer is the first of: `unknown_command`, `not_allowed`, '
    '`bad_value`, `unknown_item`, `unknown_user`, `unknown_sprint`, `exists`, `archived`, `wrong_state`, `cycle`, '
    '`blocked`, `open_parts`, `too_much_work`, `sprint_full`. A later requirement that adds an error says where it '
    'stands in this order.')


@error_order.case()
def unknown_command_comes_first(run):
    assert run([{"do": "fly", "title": "", "item": 9}]) == [{"ok": False, "error": "unknown_command"}]


@error_order.case("set_priority")
def a_bad_priority_comes_before_a_missing_item(run):
    assert run([{**URGENT, "priority": 0}]) == [{"ok": False, "error": "bad_value"}]


error_order.exempt_command("create", "it can only be refused with bad_value")
error_order.exempt_command("show", "it can only be refused with unknown_item")
error_order.exempt_command("reopen", "an item that does not exist has no state, so only one error can apply")
error_order.exempt_command("list", "it can only be refused with bad_value")

unknown_item = standing("unknown-item", "A command naming an item that does not exist is refused with `unknown_item`.")


@unknown_item.case("show", "close", "reopen")
def missing_numbers_are_unknown(run):
    commands = [{"do": do, "item": number} for do in ("show", "close", "reopen") for number in (0, -1, 2)]
    assert run([CREATE, *commands])[1:] == [{"ok": False, "error": "unknown_item"}] * 9


@unknown_item.case("start")
def start_of_a_missing_number_is_unknown(run):
    commands = [{"do": "start", "item": number} for number in (0, -1, 2)]
    assert run([CREATE, *commands])[1:] == [{"ok": False, "error": "unknown_item"}] * 3


@unknown_item.case("set_priority")
def priority_of_a_missing_number_is_unknown(run):
    commands = [{**URGENT, "item": number} for number in (0, -1, 2)]
    assert run([CREATE, *commands])[1:] == [{"ok": False, "error": "unknown_item"}] * 3


unknown_item.exempt_command("create", "it names no item")
unknown_item.exempt_command("list", "it names no item")

names = standing(
    "names",
    "Whenever a command adds something under a name of its own (a title is not such a name), blanks around the name "
    "are dropped, and a name that is then empty or longer than 12 characters is refused with `bad_value` (12 is "
    "allowed). `bad_value` keeps its place in the error order.")

names.exempt_command("create", "it takes a title, which is not a name")
names.exempt_command("show", "it adds nothing")
names.exempt_command("start", "it adds nothing")
names.exempt_command("close", "it adds nothing")
names.exempt_command("reopen", "it adds nothing")
names.exempt_command("list", "it adds nothing")

names.exempt_command("set_priority", "it adds nothing")
names.exempt_command("journal", "it adds nothing")

show_every_field = standing(
    "show-every-field",
    '`show` answers with every field an item has, under the name given by the requirement that added it; a command '
    'that adds a field makes `show` answer with it. Now: `item`, `title`, `state`, `priority`, `labels`, '
    '`assignee`, `blocked_by`, `parent`, `archived`, `estimate`, `sprint`. In the program `show` answers with '
    '`shown(item)` from items.py, which gives all fields of the `Item` dataclass; a field that is computed instead '
    'of stored is added there too, so that the journal sees it.')


@show_every_field.case("create", "show", "close", "reopen")
def show_follows_the_item(run):
    answers = run([CREATE, SHOW, CLOSE, SHOW, REOPEN, SHOW])
    for answer, state in zip(answers[1::2], ("open", "done", "open")):
        assert {"ok": True, "item": 1, "title": "Paint the door", "state": state}.items() <= answer.items()


show_every_field.exempt_command("list", "it changes no field")
show_every_field.exempt_command("journal", "it changes no field")


@show_every_field.case("start")
def show_follows_a_started_item(run):
    assert run([CREATE, START, SHOW])[-1]["state"] == "doing"


@show_every_field.case("set_priority")
def show_follows_the_priority(run):
    answers = run([CREATE, SHOW, URGENT, SHOW])
    assert [answers[1]["priority"], answers[3]["priority"]] == [3, 5]


first_entries = standing(
    "first",
    "Every command that only reads and whose answer has a list can carry `first`, a whole number of at least 1: a "
    "JSON integer (2, not 2.0, \"2\", true or null). Anything else is refused with `bad_value`, which keeps its "
    "place in the error order. The list in the answer then holds only its first so many entries (all of them when it "
    "has no more), cut after any filtering and ordering; everything else in the answer stays the same, also what is "
    "computed from the whole list. In the program such a command is entered in `COMMANDS` as "
    "`with_first(<name of the list field>, handler)`.")


@first_entries.case("list")
def list_is_cut_to_the_first_entries(run):
    commands = [CREATE, CREATE, CREATE, LIST] + [{"do": "list", "first": n} for n in (1, 2, 3, 10 ** 30)]
    full, one, two, three, many = run(commands)[3:]
    assert one == {"ok": True, "items": full["items"][:1]}
    assert two == {"ok": True, "items": full["items"][:2]}
    assert three == many == full


@first_entries.case("list")
def list_is_cut_after_filtering(run):
    answer = run([CREATE, CREATE, CREATE, CLOSE, {"do": "list", "state": "open", "first": 1}])[-1]
    assert [i["item"] for i in answer["items"]] == [2]


@first_entries.case("list")
def other_values_of_first_are_refused(run):
    values = (0, -1, 1.5, 2.0, "1", True, False, None, [1])
    answers = run([{"do": "list", "first": value} for value in values])
    assert answers == [{"ok": False, "error": "bad_value"}] * len(values)


first_entries.exempt_command("create", "it changes something")
first_entries.exempt_command("show", "its answer has no list")
first_entries.exempt_command("start", "it changes something")
first_entries.exempt_command("close", "it changes something")
first_entries.exempt_command("reopen", "it changes something")
first_entries.exempt_command("set_priority", "it changes something")

set_answers_before = standing(
    "set-answers-before",
    "Every command whose name begins with `set_` answers, when accepted, with `before`: the value that it sets, as it "
    "was valid until this command (also when the new value equals it). In the program such a command sets its value "
    "with `set_value`.")


@set_answers_before.case("set_priority")
def set_priority_answers_the_old_priority(run):
    commands = [{**URGENT, "priority": value} for value in (5, 2, 2, 4)]
    assert [a["before"] for a in run([CREATE, *commands])[1:]] == [3, 5, 2, 2]


for name in ("create", "show", "start", "close", "reopen", "list", "journal"):
    set_answers_before.exempt_command(name, "its name does not begin with set_")

percentages = standing(
    "percentages",
    "A percentage in any answer is a whole number (a JSON integer from 0 to 100), rounded down: 2 of 3 is 66. When "
    "there is nothing of which it could be a part (the whole is 0), it is 100.")

for name in ("create", "show", "start", "close", "reopen", "list", "set_priority", "journal"):
    percentages.exempt_command(name, "its answer has no percentage")

item_lists = standing(
    "item-lists",
    "Every list of items in any answer shows `item`, `title`, `state` and `priority` for each item and is sorted by "
    "`priority`, 5 (the most urgent) first down to 1, and within the same priority by `item`, the number. In the program such a list is built "
    "with `item_list`.")


@item_lists.case("list", "set_priority")
def list_is_sorted_by_priority_then_number(run):
    def priority(item, value):
        return {"do": "set_priority", "item": item, "priority": value}

    commands = [CREATE, CREATE, CREATE, CREATE, priority(1, 5), priority(4, 1), priority(3, 1), LIST]
    items = run(commands)[-1]["items"]
    assert [(i["item"], i["priority"]) for i in items] == [(1, 5), (2, 3), (3, 1), (4, 1)]
    assert all(set(i) == {"item", "title", "state", "priority"} for i in items)


for name in ("create", "show", "start", "close", "reopen", "journal"):
    item_lists.exempt_command(name, "its answer has no list of items")


@answer_shape.case("journal")
def journal_answers_have_only_the_named_fields(run):
    answers = run([JOURNAL, CREATE, JOURNAL, {**JOURNAL, "first": 0}])
    assert answers[0] == {"ok": False, "error": "unknown_item"}
    assert answers[2:] == [{"ok": True, "entries": []}, {"ok": False, "error": "bad_value"}]


@one_line_each.case("journal")
def journal_gets_one_answer(run):
    assert [a["ok"] for a in run([JOURNAL, CREATE, JOURNAL, LIST])] == [False, True, True, True]


@in_memory.case("journal")
def a_journal_is_forgotten(run):
    run([CREATE, START])
    assert run([CREATE, JOURNAL])[-1] == {"ok": True, "entries": []}


@refused_changes_nothing.case("journal", "start", "reopen", "set_priority")
def refused_commands_write_no_journal(run):
    refused = [REOPEN, {**URGENT, "priority": 0}, {**JOURNAL, "first": 0}, {**JOURNAL, "item": 2}]
    answers = run([CREATE, START, JOURNAL, START, *refused, JOURNAL])
    assert answers[-1] == answers[2]


@error_order.case("journal")
def a_bad_first_comes_before_a_missing_item(run):
    assert run([{**JOURNAL, "first": 0}]) == [{"ok": False, "error": "bad_value"}]


@unknown_item.case("journal")
def journal_of_a_missing_number_is_unknown(run):
    commands = [{**JOURNAL, "item": number} for number in (0, -1, 2)]
    assert run([CREATE, *commands])[1:] == [{"ok": False, "error": "unknown_item"}] * 3


@first_entries.case("journal")
def journal_is_cut_to_the_first_entries(run):
    commands = [CREATE, START, CLOSE, JOURNAL, {**JOURNAL, "first": 1}, {**JOURNAL, "first": 5}]
    full, one, many = run(commands)[3:]
    assert one == {"ok": True, "entries": full["entries"][:1]}
    assert many == full


journalled = standing(
    "journalled",
    "Every change of any field that `show` gives, by whatever command, also by commands and in fields added later, "
    "is one entry `{\"field\": <name>, \"from\": <value before>, \"to\": <value after>, \"by\": <giver>}` in the journal of the "
    "changed item (for `by` see `journal-by`). What counts is the value before and after the whole command: a field that has the same value "
    "again gets no entry. Each command that `bulk` gives counts here as a command of its own. When one command changes several fields of an item, these entries stand in the "
    "alphabetical order of the field names. Creating an item writes nothing. Refused commands write nothing.")


def entry(field, before, after, by=None):
    return {"field": field, "from": before, "to": after, "by": by}


@journalled.case("start", "close", "reopen", "journal")
def state_changes_are_entries(run):
    answer = run([CREATE, START, CLOSE, REOPEN, JOURNAL])[-1]
    assert answer["entries"] == [entry("state", "done", "open"), entry("state", "doing", "done"),
                                 entry("state", "open", "doing")]


@journalled.case("set_priority")
def only_a_new_priority_is_an_entry(run):
    answers = run([CREATE, {**URGENT, "priority": 3}, JOURNAL, URGENT, URGENT, JOURNAL])
    assert answers[2]["entries"] == []
    assert answers[-1]["entries"] == [entry("priority", 3, 5)]


@journalled.case("create", "show", "list", "journal")
def creating_and_reading_write_nothing(run):
    answers = run([CREATE, SHOW, LIST, JOURNAL, CREATE, JOURNAL])
    assert answers[3] == answers[5] == {"ok": True, "entries": []}


@journalled.case("start", "journal")
def every_item_has_its_own_journal(run):
    answers = run([CREATE, CREATE, {**START, "item": 2}, JOURNAL, {**JOURNAL, "item": 2}])
    assert [a["entries"] for a in answers[3:]] == [[], [entry("state", "open", "doing")]]


newest_first = standing(
    "newest-first",
    "Every list of things that happened, in any answer, begins with what the last command did: the entries of a "
    "later command stand before those of an earlier one. (Entries of one command keep their own order, in the "
    "journal the alphabetical order of the field names.) `journal` with `item` answers with `entries`, such a list: "
    "what happened to that item.")


@newest_first.case("journal")
def the_last_change_comes_first(run):
    answer = run([CREATE, URGENT, START, JOURNAL])[-1]
    assert [e["field"] for e in answer["entries"]] == ["state", "priority"]


for name in ("create", "show", "start", "close", "reopen", "list", "set_priority"):
    newest_first.exempt_command(name, "its answer has no list of things that happened")


EDIT = {"do": "edit", "item": 1, "title": "Paint both doors"}
ADD = {"do": "add_label", "item": 1, "label": "outside"}
REMOVE = {"do": "remove_label", "item": 1, "label": "outside"}
CHANGES = (EDIT, ADD, REMOVE)
OK = {"ok": True}
BAD = {"ok": False, "error": "bad_value"}
UNKNOWN = {"ok": False, "error": "unknown_item"}


@answer_shape.case("edit", "add_label", "remove_label")
def changes_of_title_and_labels_answer_only_ok(run):
    answers = run([*CHANGES, CREATE, *CHANGES])
    assert answers[:3] == [UNKNOWN] * 3
    assert answers[4:] == [OK] * 3


@one_line_each.case("edit", "add_label", "remove_label")
def changes_of_title_and_labels_get_one_answer(run):
    assert [a["ok"] for a in run([EDIT, CREATE, EDIT, ADD, REMOVE, LIST])] == [False, True, True, True, True, True]


@in_memory.case("edit", "add_label", "remove_label")
def titles_and_labels_are_forgotten(run):
    run([CREATE, EDIT, ADD])
    assert run([*CHANGES]) == [UNKNOWN] * 3
    answer = run([CREATE, SHOW])[-1]
    assert (answer["title"], answer["labels"]) == ("Paint the door", [])


@refused_changes_nothing.case("edit", "add_label", "remove_label")
def refused_changes_of_title_and_labels_change_nothing(run):
    refused = [{**EDIT, "title": " "}, {**ADD, "label": " "}, {**ADD, "label": "a" * 13}, {**REMOVE, "label": ""},
               *({**command, "item": 2} for command in CHANGES)]
    answers = run([CREATE, ADD, SHOW, JOURNAL, *refused, SHOW, JOURNAL])
    assert answers[-2:] == answers[2:4]


@error_order.case("edit", "add_label", "remove_label")
def bad_titles_and_labels_come_before_a_missing_item(run):
    commands = [{**EDIT, "title": ""}, {**ADD, "label": ""}, {**ADD, "label": "a" * 13}, {**REMOVE, "label": " "}]
    assert run(commands) == [BAD] * 4


@unknown_item.case("edit", "add_label", "remove_label")
def changes_of_missing_numbers_are_unknown(run):
    commands = [{**command, "item": number} for command in CHANGES for number in (0, -1, 2)]
    assert run([CREATE, *commands])[1:] == [UNKNOWN] * 9


@names.case("add_label")
def added_labels_are_trimmed_and_at_most_12_long(run):
    longest = {**ADD, "label": "  abcdefghijkl \t"}
    answers = run([CREATE, longest, {**ADD, "label": "abcdefghijklm"}, {**ADD, "label": " \n "}, SHOW])
    assert answers[1:4] == [OK, BAD, BAD]
    assert answers[-1]["labels"] == ["abcdefghijkl"]


names.exempt_command("edit", "it takes a title, which is not a name")
names.exempt_command("remove_label", "it adds nothing")


@show_every_field.case("edit", "add_label", "remove_label")
def show_follows_title_and_labels(run):
    answers = run([CREATE, SHOW, EDIT, ADD, SHOW, REMOVE, SHOW])
    assert [answers[1]["labels"], answers[4]["labels"], answers[6]["labels"]] == [[], ["outside"], []]
    assert answers[4]["title"] == "Paint both doors"


@journalled.case("edit", "add_label", "remove_label", "journal")
def only_new_titles_and_labels_are_entries(run):
    other = {**ADD, "label": "inside"}
    absent = {**REMOVE, "label": "attic"}
    answers = run([CREATE, EDIT, EDIT, ADD, ADD, absent, other, REMOVE, JOURNAL])
    assert answers[-1]["entries"] == [
        entry("labels", ["inside", "outside"], ["inside"]),
        entry("labels", ["outside"], ["inside", "outside"]),
        entry("labels", [], ["outside"]),
        entry("title", "Paint the door", "Paint both doors")]


for name in ("edit", "add_label", "remove_label"):
    first_entries.exempt_command(name, "it changes something")
    set_answers_before.exempt_command(name, "its name does not begin with set_")
    percentages.exempt_command(name, "its answer has no percentage")
    item_lists.exempt_command(name, "its answer has no list of items")
    newest_first.exempt_command(name, "its answer has no list of things that happened")


label_form = standing(
    "label-form",
    "Wherever a command carries a label, also in commands added later, the label is a string; white space around it "
    "is dropped and it is changed to lower case before it is used (stored, compared, searched for). A label that is "
    "then empty, is not a string, or is missing where the command needs one, is refused with `bad_value`, which keeps "
    "its place in the error order. In the program a command reads its label with `label_of`. (The length limit of "
    "`names` applies besides to a label that a command adds.)")


@label_form.case("add_label", "remove_label")
def labels_are_trimmed_and_lowered(run):
    answers = run([CREATE, {**ADD, "label": " \t OutSide\n"}, SHOW, {**REMOVE, "label": "  OUTSIDE "}, SHOW])
    assert [answers[2]["labels"], answers[4]["labels"]] == [["outside"], []]


@label_form.case("add_label", "remove_label")
def empty_and_other_values_are_refused(run):
    values = ("", " \t\n", None, 1, True, ["a"])
    commands = [{**command, "label": value} for command in (ADD, REMOVE) for value in values]
    commands += [{"do": "add_label", "item": 1}, {"do": "remove_label", "item": 1}]
    assert run([CREATE, *commands])[1:] == [BAD] * len(commands)


for name in ("create", "show", "start", "close", "reopen", "list", "journal", "set_priority", "edit"):
    label_form.exempt_command(name, "it carries no label")


ANN = {"do": "add_user", "user": "ann"}
ASSIGN = {"do": "assign", "item": 1, "user": "ann"}
NOBODY = {**ASSIGN, "user": None}
NO_USER = {"ok": False, "error": "unknown_user"}
EXISTS = {"ok": False, "error": "exists"}


@answer_shape.case("add_user", "assign")
def users_and_assignments_answer_only_ok_or_an_error(run):
    answers = run([ASSIGN, CREATE, ASSIGN, ANN, ANN, ASSIGN, NOBODY])
    assert answers == [UNKNOWN, {"ok": True, "item": 1}, NO_USER, OK, EXISTS, OK, OK]


@one_line_each.case("add_user", "assign")
def users_and_assignments_get_one_answer(run):
    assert [a["ok"] for a in run([ASSIGN, ANN, CREATE, ASSIGN, LIST])] == [False, True, True, True, True]


@in_memory.case("add_user", "assign")
def users_are_forgotten(run):
    run([CREATE, ANN, ASSIGN])
    answers = run([CREATE, ASSIGN, SHOW, ANN])
    assert answers[1] == NO_USER and answers[2]["assignee"] is None and answers[3] == OK


@refused_changes_nothing.case("add_user", "assign")
def refused_users_and_assignments_change_nothing(run):
    refused = [{**ANN, "user": " "}, ANN, {**ASSIGN, "user": "bob"}, {**ASSIGN, "user": 1}, {**ASSIGN, "item": 2}]
    answers = run([CREATE, ANN, ASSIGN, SHOW, JOURNAL, *refused, SHOW, JOURNAL])
    assert answers[-2:] == answers[3:5]
    answers = run([{**ANN, "user": "a" * 13}, CREATE, {**ASSIGN, "user": "a" * 13}])
    assert answers[-1] == NO_USER


@error_order.case("assign")
def bad_value_then_item_then_user(run):
    bad = {**ASSIGN, "user": ""}
    assert run([bad, ASSIGN]) == [BAD, UNKNOWN]


error_order.exempt_command("add_user", "a name that is a bad value cannot be in use, so only one error can apply")


@unknown_item.case("assign")
def assignments_to_missing_numbers_are_unknown(run):
    commands = [{**command, "item": number} for command in (ASSIGN, NOBODY) for number in (0, -1, 2)]
    assert run([ANN, CREATE, *commands])[2:] == [UNKNOWN] * 6


unknown_item.exempt_command("add_user", "it names no item")


@names.case("add_user")
def user_names_are_trimmed_and_at_most_12_long(run):
    longest = {**ANN, "user": "  abcdefghijkl \t"}
    answers = run([longest, {**ANN, "user": "abcdefghijklm"}, {**ANN, "user": " \n "}, CREATE,
                   {**ASSIGN, "user": "abcdefghijkl"}])
    assert answers == [OK, BAD, BAD, {"ok": True, "item": 1}, OK]


names.exempt_command("assign", "it adds nothing under a new name")


@show_every_field.case("assign", "add_user")
def show_follows_the_assignee(run):
    answers = run([CREATE, SHOW, ANN, ASSIGN, SHOW, NOBODY, SHOW])
    assert [answers[i]["assignee"] for i in (1, 4, 6)] == [None, "ann", None]


@journalled.case("assign", "add_user", "journal")
def only_a_new_assignee_is_an_entry(run):
    bob = {**ANN, "user": "bob"}
    to_bob = {**ASSIGN, "user": "bob"}
    answers = run([CREATE, ANN, bob, NOBODY, ASSIGN, ASSIGN, to_bob, NOBODY, JOURNAL])
    assert answers[-1]["entries"] == [entry("assignee", "bob", None), entry("assignee", "ann", "bob"),
                                      entry("assignee", None, "ann")]


for name in ("add_user", "assign"):
    first_entries.exempt_command(name, "it changes something")
    set_answers_before.exempt_command(name, "its name does not begin with set_")
    percentages.exempt_command(name, "its answer has no percentage")
    item_lists.exempt_command(name, "its answer has no list of items")
    newest_first.exempt_command(name, "its answer has no list of things that happened")
    label_form.exempt_command(name, "it carries no label")


unknown_user = standing(
    "unknown-user",
    "Wherever a command names a user who must exist, also in commands added later, the value is a string; white space "
    "around it is dropped, and it is compared exactly with the users' names (upper and lower case differ). A value "
    "that is then empty, is not a string, or is missing where the command needs one, is refused with `bad_value`; "
    "null is accepted only where the command's statement says so. A name that no user has is refused with "
    "`unknown_user`. The field `by`, which says who gives a command, is not meant here: see `protection`. In the program a command reads its user with `user_of` (`assignee_of` where null means nobody) "
    "and checks it with `check_user`.")


@unknown_user.case("assign", "add_user")
def only_added_users_can_be_named(run):
    values = ("bob", "Ann", "an", "a" * 13)
    answers = run([ANN, CREATE, *({**ASSIGN, "user": value} for value in values), {**ASSIGN, "user": " ann\n"}, SHOW])
    assert answers[2:-2] == [NO_USER] * len(values)
    assert answers[-2] == OK and answers[-1]["assignee"] == "ann"


@unknown_user.case("assign")
def empty_and_other_users_are_refused(run):
    commands = [{**ASSIGN, "user": value} for value in ("", " \t", 1, False, ["ann"])]
    commands.append({"do": "assign", "item": 1})
    assert run([ANN, CREATE, *commands])[2:] == [BAD] * len(commands)


for name in ("create", "show", "start", "close", "reopen", "list", "journal", "set_priority", "edit", "add_label",
             "remove_label"):
    unknown_user.exempt_command(name, "it names no user")


def block_of(item, blocker):
    return {"do": "block", "item": item, "blocker": blocker}


BLOCK = block_of(1, 2)
UNBLOCK = {**BLOCK, "do": "unblock"}
DONE_2 = {**CLOSE, "item": 2}
REOPEN_2 = {**REOPEN, "item": 2}
TWO = (CREATE, CREATE)
WRONG = {"ok": False, "error": "wrong_state"}
CYCLE = {"ok": False, "error": "cycle"}
BLOCKED = {"ok": False, "error": "blocked"}


@answer_shape.case("block", "unblock", "start", "close")
def blocking_answers_only_ok_or_an_error(run):
    answers = run([BLOCK, UNBLOCK, *TWO, BLOCK, START, CLOSE, block_of(2, 1), UNBLOCK])
    assert answers[:2] == [UNKNOWN] * 2
    assert answers[4:] == [OK, OK, BLOCKED, CYCLE, OK]


@one_line_each.case("block", "unblock")
def blocking_gets_one_answer(run):
    assert [a["ok"] for a in run([BLOCK, *TWO, BLOCK, START, UNBLOCK, LIST])] == [False, True, True, True, True, True, True]


@in_memory.case("block", "unblock")
def blockers_are_forgotten(run):
    run([*TWO, BLOCK])
    assert run([BLOCK, UNBLOCK]) == [UNKNOWN] * 2
    assert run([*TWO, SHOW])[-1]["blocked_by"] == []


@refused_changes_nothing.case("block", "unblock", "start", "close")
def refused_blocking_changes_nothing(run):
    looks = [SHOW, {**SHOW, "item": 2}, JOURNAL, {**JOURNAL, "item": 2}]
    refused = [block_of(2, 1), block_of(1, 1), block_of(1, 9), block_of(9, 1), block_of(1, None), START, CLOSE,
               {**UNBLOCK, "blocker": 9}, {**UNBLOCK, "blocker": "2"}]
    answers = run([*TWO, BLOCK, START, *looks, *refused, *looks])
    assert not any(a["ok"] for a in answers[8:-4])
    assert answers[-4:] == answers[4:8]


@error_order.case("block", "unblock")
def bad_value_then_item_then_state_then_cycle(run):
    bad = [block_of(9, "2"), {**UNBLOCK, "item": 9, "blocker": None}]
    assert run(bad) == [BAD] * 2
    answers = run([CREATE, CLOSE, block_of(1, 9), {**UNBLOCK, "blocker": 9}, block_of(1, 1)])
    assert answers[2:] == [UNKNOWN, UNKNOWN, WRONG]


@error_order.case("start", "close")
def wrong_state_comes_before_blocked(run):
    answers = run([*TWO, BLOCK, DONE_2, CLOSE, REOPEN_2, START, CLOSE])
    assert answers[-2:] == [WRONG] * 2


@unknown_item.case("block", "unblock")
def blocking_missing_numbers_is_unknown(run):
    commands = [command for number in (0, -1, 3) for do in ("block", "unblock")
                for command in ({"do": do, "item": number, "blocker": 1}, {"do": do, "item": 1, "blocker": number})]
    assert run([*TWO, *commands])[2:] == [UNKNOWN] * len(commands)


@show_every_field.case("block", "unblock")
def show_follows_the_blockers(run):
    answers = run([*TWO, SHOW, BLOCK, SHOW, UNBLOCK, SHOW])
    assert [answers[i]["blocked_by"] for i in (2, 4, 6)] == [[], [2], []]


@journalled.case("block", "unblock", "journal")
def only_new_blockers_are_entries(run):
    answers = run([*TWO, UNBLOCK, BLOCK, BLOCK, UNBLOCK, JOURNAL, {**JOURNAL, "item": 2}])
    assert answers[-2]["entries"] == [entry("blocked_by", [2], []), entry("blocked_by", [], [2])]
    assert answers[-1]["entries"] == []


for name in ("block", "unblock"):
    first_entries.exempt_command(name, "it changes something")
    set_answers_before.exempt_command(name, "its name does not begin with set_")
    percentages.exempt_command(name, "its answer has no percentage")
    item_lists.exempt_command(name, "its answer has no list of items")
    newest_first.exempt_command(name, "its answer has no list of things that happened")
    label_form.exempt_command(name, "it carries no label")
    unknown_user.exempt_command(name, "it names no user")
    names.exempt_command(name, "it adds nothing under a name")


blocked = standing(
    "blocked",
    "As long as an item waits for an item that is not `done` (one of the numbers in its own `blocked_by`; what those "
    "items wait for does not count), no command, also none added later, may change its state to `done`: "
    "it is refused with `blocked`, which stands in the error order directly before `open_parts`. Other changes, also to `doing` or `open`, stay allowed: a waiting item can be started, and a `doing` item can be given a blocker. Getting a "
    "blocker or having a blocker reopened does not by itself change the state of an item (but see `reopen-over-open-parts`).")


@blocked.case("start", "close", "block", "unblock")
def every_blocker_must_be_done_or_taken_back(run):
    commands = [CREATE, CREATE, CREATE, BLOCK, block_of(1, 3), START, CLOSE, DONE_2, CLOSE,
                {**UNBLOCK, "blocker": 3}, CLOSE]
    answers = run(commands)
    assert answers[5:] == [OK, BLOCKED, OK, BLOCKED, OK, OK]


@blocked.case("start", "block")
def a_waiting_item_can_be_doing(run):
    answers = run([*TWO, BLOCK, START, SHOW])
    assert answers[3] == OK and (answers[4]["state"], answers[4]["blocked_by"]) == ("doing", [2])


@blocked.case("close", "reopen", "block")
def states_stay_and_reopening_is_allowed(run):
    answers = run([*TWO, START, BLOCK, SHOW, CLOSE, DONE_2, CLOSE, REOPEN_2, SHOW, REOPEN, SHOW])
    assert answers[4]["state"] == "doing" and answers[5] == BLOCKED
    assert answers[9]["state"] == "done" and answers[10] == OK and answers[11]["state"] == "open"


@blocked.case("block", "close")
def only_the_items_own_blockers_count(run):
    three = {**CLOSE, "item": 3}
    answers = run([CREATE, CREATE, CREATE, block_of(2, 3), BLOCK, three, DONE_2, {**REOPEN, "item": 3}, CLOSE])
    assert answers[-1] == OK


for name in ("create", "show", "set_priority", "edit", "add_label", "remove_label", "add_user", "assign", "list",
             "journal"):
    blocked.exempt_command(name, "it changes no state")


no_cycles = standing(
    "no-cycles",
    "No item may wait for itself, directly or over other items (following `blocked_by`, whatever the states of the "
    "items). A command, also one added later, that would bring this about is refused with `cycle`, which stands in "
    "the error order after `wrong_state` and directly before `blocked`.")


@no_cycles.case("block")
def direct_and_indirect_cycles_are_refused(run):
    commands = [CREATE, CREATE, CREATE, block_of(1, 1), BLOCK, block_of(2, 1), block_of(2, 3), block_of(3, 1),
                block_of(1, 3)]
    assert run(commands)[3:] == [CYCLE, OK, CYCLE, OK, CYCLE, OK]


@no_cycles.case("block", "close", "unblock")
def done_items_count_and_taken_back_blockers_do_not(run):
    answers = run([*TWO, BLOCK, DONE_2, block_of(2, 1), REOPEN_2, block_of(2, 1), UNBLOCK, block_of(2, 1)])
    assert answers[4] == WRONG and answers[6:] == [CYCLE, OK, OK]
    answers = run([CREATE, CREATE, CREATE, block_of(2, 3), BLOCK, {**CLOSE, "item": 3}, DONE_2, block_of(3, 1)])
    assert answers[-1] == WRONG


for name in ("create", "show", "start", "reopen", "set_priority", "edit", "add_label", "remove_label", "add_user",
             "assign", "list", "journal"):
    no_cycles.exempt_command(name, "it makes no item wait")


done_takes_no_blocker = standing(
    "done-takes-no-blocker",
    "An item that is `done` cannot be given a new blocker, by any command, also one added later: `wrong_state`, also "
    "when the new blocker would make a cycle. A blocker it already has can be named again or taken back.")


@done_takes_no_blocker.case("block", "unblock", "close")
def a_done_item_keeps_or_loses_blockers_only(run):
    answers = run([CREATE, CREATE, CREATE, BLOCK, DONE_2, CLOSE, block_of(1, 3), BLOCK, UNBLOCK, BLOCK])
    assert answers[6:] == [WRONG, OK, OK, WRONG]


for name in ("create", "show", "start", "reopen", "set_priority", "edit", "add_label", "remove_label", "add_user",
             "assign", "list", "journal"):
    done_takes_no_blocker.exempt_command(name, "it gives no item a blocker")


def part_of(item, parent):
    return {"do": "set_parent", "item": item, "parent": parent}


PART = part_of(2, 1)
OPEN_PARTS = {"ok": False, "error": "open_parts"}
SHOW_2 = {**SHOW, "item": 2}
JOURNAL_2 = {**JOURNAL, "item": 2}


def states(run, commands, count):
    """The states of the items 1 to `count` after the commands."""
    shows = [{**SHOW, "item": number} for number in range(1, count + 1)]
    return [answer["state"] for answer in run([*commands, *shows])[-count:]]


@answer_shape.case("set_parent", "create", "close")
def parts_answer_with_before_or_an_error(run):
    answers = run([PART, *TWO, PART, part_of(1, 2), CLOSE, part_of(2, None), {**CREATE, "parent": 1}])
    assert answers[0] == UNKNOWN
    assert answers[3:] == [{"ok": True, "before": None}, CYCLE, OPEN_PARTS, {"ok": True, "before": 1},
                           {"ok": True, "item": 3}]


@one_line_each.case("set_parent")
def set_parent_gets_one_answer(run):
    assert [a["ok"] for a in run([PART, *TWO, PART, LIST])] == [False, True, True, True, True]


@in_memory.case("set_parent")
def parents_are_forgotten(run):
    run([*TWO, PART])
    assert run([PART]) == [UNKNOWN]
    assert run([*TWO, SHOW_2])[-1]["parent"] is None


@refused_changes_nothing.case("set_parent", "create", "close")
def refused_parts_change_nothing(run):
    looks = [SHOW, SHOW_2, JOURNAL, JOURNAL_2, LIST]
    refused = [part_of(1, 2), part_of(1, 1), part_of(2, 9), part_of(9, 1), part_of(2, "1"), CLOSE,
               {**CREATE, "parent": 9}, {**CREATE, "parent": True}, {**CREATE, "title": "", "parent": 1}]
    answers = run([*TWO, PART, *looks, *refused, *looks, CREATE])
    assert not any(a["ok"] for a in answers[8:-6])
    assert answers[-6:-1] == answers[3:8]
    assert answers[-1] == {"ok": True, "item": 3}


@error_order.case("set_parent", "create")
def bad_value_then_item_then_cycle(run):
    assert run([part_of(9, "1"), {**CREATE, "title": "", "parent": 9}, {**CREATE, "parent": "9"}]) == [BAD] * 3
    answers = run([CREATE, part_of(1, 9), part_of(9, 1), part_of(1, 1)])
    assert answers[1:] == [UNKNOWN, UNKNOWN, CYCLE]


@error_order.case("close")
def blocked_comes_before_open_parts(run):
    three = {**CLOSE, "item": 3}
    answers = run([CREATE, CREATE, CREATE, PART, block_of(1, 3), CLOSE, three, CLOSE, DONE_2, CLOSE, CLOSE])
    assert [answers[i] for i in (5, 7, 9, 10)] == [BLOCKED, OPEN_PARTS, OK, WRONG]


@unknown_item.case("set_parent", "create")
def missing_parts_and_parents_are_unknown(run):
    commands = [command for number in (0, -1, 3)
                for command in (part_of(number, 1), part_of(number, None), part_of(1, number),
                                {**CREATE, "parent": number})]
    assert run([*TWO, *commands])[2:] == [UNKNOWN] * len(commands)


@show_every_field.case("set_parent", "create")
def show_follows_the_parent(run):
    answers = run([*TWO, SHOW_2, PART, SHOW_2, part_of(2, None), SHOW_2, {**CREATE, "parent": 2},
                   {**SHOW, "item": 3}])
    assert [answers[i]["parent"] for i in (2, 4, 6, 8)] == [None, 1, None, 2]


@set_answers_before.case("set_parent")
def set_parent_answers_the_old_parent(run):
    commands = [CREATE, CREATE, CREATE, part_of(3, 1), part_of(3, 1), part_of(3, 2), part_of(3, None),
                part_of(3, None)]
    assert [a["before"] for a in run(commands)[3:]] == [None, 1, 1, 2, None]


@journalled.case("set_parent", "create", "journal")
def only_a_new_parent_is_an_entry(run):
    answers = run([*TWO, PART, PART, part_of(2, None), {**CREATE, "parent": 1}, JOURNAL_2, JOURNAL,
                   {**JOURNAL, "item": 3}])
    assert answers[-3]["entries"] == [entry("parent", 1, None), entry("parent", None, 1)]
    assert answers[-2]["entries"] == answers[-1]["entries"] == []


first_entries.exempt_command("set_parent", "it changes something")
percentages.exempt_command("set_parent", "its answer has no percentage")
item_lists.exempt_command("set_parent", "its answer has no list of items")
newest_first.exempt_command("set_parent", "its answer has no list of things that happened")
label_form.exempt_command("set_parent", "it carries no label")
unknown_user.exempt_command("set_parent", "it names no user")
names.exempt_command("set_parent", "it adds nothing under a name")
blocked.exempt_command("set_parent", "it changes a state only to open")
no_cycles.exempt_command("set_parent", "it makes no item wait")
done_takes_no_blocker.exempt_command("set_parent", "it gives no item a blocker")


no_part_cycles = standing(
    "no-part-cycles",
    "No item may be a part of itself, directly or over other items (following `parent`, whatever the states of the "
    "items). A command, also one added later, that would bring this about is refused with `cycle`, in the same place "
    "in the error order as for `no-cycles`. Parts and blockers are separate: a cycle that needs both is no `cycle`.")


@no_part_cycles.case("set_parent")
def an_item_is_never_a_part_of_itself(run):
    commands = [CREATE, CREATE, CREATE, part_of(1, 1), PART, part_of(1, 2), part_of(3, 2), part_of(1, 3),
                {**CLOSE, "item": 3}, part_of(1, 3), part_of(2, None), part_of(1, 3)]
    answers = run(commands)[3:]
    assert [answers[i] for i in (0, 2, 4, 6)] == [CYCLE] * 4
    assert answers[-1] == {"ok": True, "before": None}


@no_part_cycles.case("set_parent", "block")
def blockers_do_not_count_as_parts(run):
    answers = run([*TWO, BLOCK, part_of(1, 2), PART])
    assert answers[3] == {"ok": True, "before": None} and answers[4] == CYCLE
    assert run([*TWO, BLOCK, PART])[-1] == {"ok": True, "before": None}


no_part_cycles.exempt_command("create", "nothing is a part of a new item, so it cannot close a cycle")
for name in ("show", "start", "close", "reopen", "set_priority", "edit", "add_label", "remove_label", "add_user",
             "assign", "unblock", "list", "journal"):
    no_part_cycles.exempt_command(name, "it sets no parent")


open_parts = standing(
    "open-parts",
    "An item is a part of the item whose number its `parent` is. As long as one of the parts of an item (the items "
    "that have it as `parent`; what is a part of those is covered by their own state) is not `done`, no command, also "
    "none added later, may change its state to `done`: it is refused with `open_parts`, which stands in the error order "
    "directly after `blocked` (and before `too_much_work`). Starting such an item is allowed.")


@open_parts.case("close", "set_parent", "start")
def every_part_must_be_done_or_taken_away(run):
    three = {**CLOSE, "item": 3}
    answers = run([CREATE, CREATE, CREATE, PART, part_of(3, 1), START, CLOSE, DONE_2, CLOSE, part_of(3, None),
                   CLOSE])
    assert answers[5] == OK and answers[6] == answers[8] == OPEN_PARTS and answers[-1] == OK
    answers = run([CREATE, CREATE, CREATE, PART, part_of(3, 1), DONE_2, three, CLOSE])
    assert answers[-1] == OK


@open_parts.case("close", "create")
def a_started_part_is_not_done(run):
    answers = run([CREATE, {**CREATE, "parent": 1}, {**START, "item": 2}, CLOSE])
    assert answers[-1] == OPEN_PARTS


for name in ("show", "reopen", "set_priority", "edit", "add_label", "remove_label", "add_user", "assign", "block",
             "unblock", "list", "journal"):
    open_parts.exempt_command(name, "it changes no state to done")


reopen_over_open_parts = standing(
    "reopen-over-open-parts",
    'Whenever a command, also one added later, leads to a `done` item having a part that is not `done`, that item '
    'becomes `open` as part of the same command, and so does every item it is a part of, directly or over other '
    'items, all the way up, whether it was `done` or `doing`. Parts below and blocked items are left as they are. '
    'Without such a done item nothing changes: a `doing` item that gets an open part stays `doing`. The command is '
    'accepted and answers as usual, and the changes of state are journalled. But a command that would so reopen an '
    'archived item is refused (see `archived-is-refused`), as is one that would thereby overfill a sprint (see '
    '`sprint-full`). In the program `recorded` does this after every command with `reopen_over_open_parts`, so no '
    'command does it itself.')


def done_chain():
    """Items 1, 2, 3, each a part of the one before, all done."""
    closes = [{**CLOSE, "item": number} for number in (3, 2, 1)]
    return [CREATE, CREATE, CREATE, PART, part_of(3, 2), *closes]


@reopen_over_open_parts.case("reopen", "journal")
def reopening_a_part_reopens_all_the_way_up(run):
    reopen = {**REOPEN, "item": 3}
    assert states(run, [*done_chain(), reopen], 3) == ["open"] * 3
    assert run([*done_chain(), reopen, JOURNAL])[-1]["entries"][0] == entry("state", "done", "open")
    assert states(run, [*done_chain(), REOPEN], 3) == ["open", "done", "done"]


@reopen_over_open_parts.case("set_parent")
def a_done_item_that_gets_an_open_part_reopens(run):
    assert states(run, [*done_chain(), CREATE, part_of(4, 2)], 4) == ["open", "open", "done", "open"]
    assert states(run, [*done_chain(), CREATE, {**CLOSE, "item": 4}, part_of(4, 2)], 4) == ["done"] * 4


@reopen_over_open_parts.case("create")
def a_new_part_reopens_a_done_item(run):
    assert states(run, [*done_chain(), {**CREATE, "parent": 3}], 4) == ["open"] * 4


@reopen_over_open_parts.case("reopen", "start", "set_parent")
def a_doing_item_above_a_reopened_one_opens_too(run):
    commands = [CREATE, CREATE, CREATE, PART, part_of(3, 2), {**CLOSE, "item": 3}, DONE_2, START]
    assert states(run, [*commands, {**REOPEN, "item": 3}], 3) == ["open"] * 3


@reopen_over_open_parts.case("start", "set_parent", "reopen")
def without_a_done_item_above_the_states_stay(run):
    assert states(run, [*TWO, START, PART], 2) == ["doing", "open"]
    assert states(run, [*TWO, PART, DONE_2, START, REOPEN_2], 2) == ["doing", "open"]


@reopen_over_open_parts.case("reopen", "block")
def a_part_that_blocks_its_whole_reopens_it(run):
    assert states(run, [*TWO, PART, BLOCK, DONE_2, CLOSE, REOPEN_2], 2) == ["open", "open"]


for name in ("show", "close", "set_priority", "edit", "add_label", "remove_label", "add_user", "assign", "unblock",
             "list"):
    reopen_over_open_parts.exempt_command(name, "it cannot leave a done item with a part that is not done")


SEARCH = {"do": "search"}
MINE = {**SEARCH, "assignee": "ann"}


@answer_shape.case("search")
def search_answers_items_or_an_error(run):
    answers = run([SEARCH, MINE, {**SEARCH, "text": ""}])
    assert answers == [{"ok": True, "items": []}, NO_USER, BAD]


@one_line_each.case("search")
def search_gets_one_answer(run):
    assert [a["ok"] for a in run([MINE, ANN, MINE, LIST])] == [False, True, True, True]


@in_memory.case("search")
def nothing_is_found_after_a_new_start(run):
    run([ANN, CREATE])
    assert run([SEARCH, MINE]) == [{"ok": True, "items": []}, NO_USER]


@refused_changes_nothing.case("search")
def refused_search_changes_nothing(run):
    refused = [MINE, {**SEARCH, "label": ""}, {**SEARCH, "first": 0}]
    answers = run([CREATE, SHOW, JOURNAL, *refused, SHOW, JOURNAL, {**CREATE}])
    assert answers[-3:-1] == answers[1:3]
    assert answers[-1] == {"ok": True, "item": 2}


@error_order.case("search")
def every_bad_value_comes_before_an_unknown_user(run):
    bad = [{**MINE, **wrong} for wrong in ({"text": ""}, {"label": ""}, {"state": "lost"}, {"first": 0})]
    assert run([*bad, MINE]) == [BAD] * 4 + [NO_USER]


@first_entries.case("search")
def search_is_cut_after_filtering_and_ordering(run):
    commands = [CREATE, CREATE, CREATE, CLOSE, {**URGENT, "item": 3}, {**SEARCH, "state": "open", "first": 1},
                {**SEARCH, "first": 9}, SEARCH]
    one, many, full = run(commands)[-3:]
    assert [i["item"] for i in one["items"]] == [3]
    assert many == full


@item_lists.case("search")
def search_is_sorted_by_priority_then_number(run):
    items = run([CREATE, CREATE, CREATE, {**URGENT, "item": 3}, SEARCH])[-1]["items"]
    assert [(i["item"], i["priority"]) for i in items] == [(3, 5), (1, 3), (2, 3)]
    assert all(set(i) == {"item", "title", "state", "priority"} for i in items)


@journalled.case("search", "journal")
def searching_writes_nothing(run):
    assert run([CREATE, SEARCH, JOURNAL])[-1] == {"ok": True, "entries": []}


@label_form.case("search")
def searched_labels_are_trimmed_and_lowered(run):
    answers = run([CREATE, ADD, {**SEARCH, "label": " \t OUTside\n"}])
    assert [i["item"] for i in answers[-1]["items"]] == [1]
    values = ("", " \t\n", None, 1, True, ["a"])
    assert run([{**SEARCH, "label": value} for value in values]) == [BAD] * len(values)


@unknown_user.case("search")
def only_added_users_can_be_searched_for(run):
    values = ("bob", "Ann", "an", "a" * 13)
    answers = run([ANN, *({**MINE, "assignee": value} for value in values), {**MINE, "assignee": " ann\n"}])
    assert answers[1:] == [NO_USER] * len(values) + [{"ok": True, "items": []}]


unknown_item.exempt_command("search", "it names no item")
names.exempt_command("search", "it adds nothing")
show_every_field.exempt_command("search", "it changes no field")
set_answers_before.exempt_command("search", "its name does not begin with set_")
percentages.exempt_command("search", "its answer has no percentage")
newest_first.exempt_command("search", "its answer has no list of things that happened")
blocked.exempt_command("search", "it changes no state")
no_cycles.exempt_command("search", "it makes no item wait")
done_takes_no_blocker.exempt_command("search", "it gives no item a blocker")
no_part_cycles.exempt_command("search", "it sets no parent")
open_parts.exempt_command("search", "it changes no state to done")
reopen_over_open_parts.exempt_command("search", "it cannot leave a done item with a part that is not done")


def put(do, item=1):
    return {"do": do, "item": item}


ARCHIVE = put("archive")
UNARCHIVE = put("unarchive")
AWAY = (CREATE, CLOSE, ARCHIVE)
ARCHIVED = {"ok": False, "error": "archived"}


@answer_shape.case("archive", "unarchive")
def archiving_answers_only_ok_or_an_error(run):
    answers = run([ARCHIVE, UNARCHIVE, CREATE, ARCHIVE, UNARCHIVE, CLOSE, ARCHIVE, ARCHIVE, UNARCHIVE])
    assert answers[:2] == [UNKNOWN] * 2
    assert answers[3:] == [WRONG, WRONG, OK, OK, ARCHIVED, OK]


@one_line_each.case("archive", "unarchive")
def archiving_gets_one_answer(run):
    assert [a["ok"] for a in run([ARCHIVE, *AWAY, UNARCHIVE, LIST])] == [False, True, True, True, True, True]


@in_memory.case("archive", "unarchive")
def archived_items_are_forgotten(run):
    run([*AWAY])
    assert run([ARCHIVE, UNARCHIVE]) == [UNKNOWN] * 2
    assert run([CREATE, SHOW])[-1]["archived"] is False


@refused_changes_nothing.case("archive", "unarchive")
def refused_archiving_changes_nothing(run):
    looks = [SHOW, JOURNAL]
    answers = run([CREATE, *looks, ARCHIVE, UNARCHIVE, put("archive", 2), *looks, CLOSE, ARCHIVE, *looks, ARCHIVE,
                   *looks])
    assert answers[6:8] == answers[1:3]
    assert answers[-2:] == answers[10:12]


@error_order.case("archive", "unarchive")
def an_archived_item_comes_before_its_state(run):
    assert run([ARCHIVE, UNARCHIVE]) == [UNKNOWN] * 2
    assert run([*AWAY, ARCHIVE])[-1] == ARCHIVED


@error_order.case("start", "close", "assign", "block", "set_parent")
def archived_comes_after_unknown_and_before_the_state_and_cycle(run):
    answers = run([*AWAY, START, CLOSE, {**ASSIGN, "user": "bob"}, block_of(1, 9), part_of(1, 9), block_of(1, 1),
                   part_of(1, 1)])
    assert answers[3:] == [ARCHIVED, ARCHIVED, NO_USER, UNKNOWN, UNKNOWN, ARCHIVED, ARCHIVED]


@unknown_item.case("archive", "unarchive")
def archiving_missing_numbers_is_unknown(run):
    commands = [put(do, number) for do in ("archive", "unarchive") for number in (0, -1, 2)]
    assert run([CREATE, *commands])[1:] == [UNKNOWN] * 6


@show_every_field.case("archive", "unarchive")
def show_follows_archived(run):
    answers = run([CREATE, SHOW, CLOSE, ARCHIVE, SHOW, UNARCHIVE, SHOW])
    assert [answers[i]["archived"] for i in (1, 4, 6)] == [False, True, False]
    assert answers[4]["state"] == answers[6]["state"] == "done"


@journalled.case("archive", "unarchive", "journal")
def archiving_is_an_entry(run):
    answer = run([CREATE, CLOSE, ARCHIVE, UNARCHIVE, JOURNAL])[-1]
    assert answer["entries"][:2] == [entry("archived", True, False), entry("archived", False, True)]


for name in ("archive", "unarchive"):
    first_entries.exempt_command(name, "it changes something")
    set_answers_before.exempt_command(name, "its name does not begin with set_")
    percentages.exempt_command(name, "its answer has no percentage")
    item_lists.exempt_command(name, "its answer has no list of items")
    newest_first.exempt_command(name, "its answer has no list of things that happened")
    label_form.exempt_command(name, "it carries no label")
    unknown_user.exempt_command(name, "it names no user")
    names.exempt_command(name, "it adds nothing under a name")
    blocked.exempt_command(name, "it changes no state")
    no_cycles.exempt_command(name, "it makes no item wait")
    done_takes_no_blocker.exempt_command(name, "it gives no item a blocker")
    no_part_cycles.exempt_command(name, "it sets no parent")
    open_parts.exempt_command(name, "it changes no state to done")
    reopen_over_open_parts.exempt_command(name, "it cannot leave a done item with a part that is not done")


archived_is_hidden = standing(
    "archived-is-hidden",
    "An archived item (see `archive`) appears in no list of items, no search, no count and no sum of any answer, also "
    "not in those of commands added later: whatever is listed, counted or added up is as if the item were not there. "
    "Only `show` and `journal` still give it (and the numbers in `blocked_by` and `parent` of other items stay). The "
    "notices of `inbox` tell what happened and are no list of items: those of an archived item stay. In the "
    "program such a command takes its items from `in_use` in items.py.")


@archived_is_hidden.case("list", "search", "archive", "unarchive")
def lists_and_searches_leave_it_out(run):
    looks = [LIST, {**LIST, "state": "done"}, SEARCH, {**SEARCH, "text": "paint", "state": "done"},
             {**LIST, "first": 1}]
    answers = run([CREATE, CREATE, CLOSE, ARCHIVE, *looks, UNARCHIVE, LIST])
    assert [[i["item"] for i in a["items"]] for a in answers[4:9]] == [[2], [], [2], [], [2]]
    assert [i["item"] for i in answers[-1]["items"]] == [1, 2]


archived_is_hidden.exempt_command("show", "it still gives the archived item")
archived_is_hidden.exempt_command("journal", "it still gives the archived item")
for name in ("create", "start", "close", "reopen", "set_priority", "set_parent", "edit", "add_label", "remove_label",
             "add_user", "assign", "block", "unblock"):
    archived_is_hidden.exempt_command(name, "its answer has no list of items, count or sum")


archived_is_refused = standing(
    "archived-is-refused",
    "Every command except `show`, `journal` and `unarchive`, also one added later, that names an archived item (under "
    "`item`, `blocker`, `parent` or any other field) or would change it in any way is refused with `archived`, even when it "
    "would otherwise change nothing. `archived` stands in the error order directly before `wrong_state` (after "
    "`exists`). A command also would change an archived item when it would make `reopen-over-open-parts` reopen it: "
    "`reopen`, `create` with `parent` or `set_parent` of an item that is not done, where the item above, or any item "
    "that one is a part of, is archived. This too comes before `cycle`. In the program a command gets an item that it "
    "names or changes with `get_in_use` (or `check_in_use` after checking a user), and before it puts an item that is "
    "not done under another, or reopens one, calls `check_new_open_part`.")


@archived_is_refused.case("start", "close", "reopen", "set_priority", "set_parent", "edit", "add_label",
                          "remove_label", "assign", "block", "unblock", "create", "archive")
def every_command_that_names_it_is_refused(run):
    commands = [START, CLOSE, REOPEN, URGENT, part_of(1, None), part_of(1, 2), part_of(2, 1), EDIT, ADD, REMOVE,
                ASSIGN, NOBODY, BLOCK, block_of(2, 1), UNBLOCK, {**UNBLOCK, "item": 2, "blocker": 1},
                {**CREATE, "parent": 1}, ARCHIVE]
    setup = [ANN, CREATE, CREATE, CLOSE, ARCHIVE]
    looks = [SHOW, SHOW_2, JOURNAL, JOURNAL_2]
    answers = run([*setup, *looks, *commands, *looks, CREATE])
    assert answers[9:-5] == [ARCHIVED] * len(commands)
    assert answers[-5:-1] == answers[5:9]
    assert answers[-1] == {"ok": True, "item": 3}


@archived_is_refused.case("reopen", "create", "set_parent", "archive")
def nothing_below_may_reopen_it(run):
    setup = [CREATE, CREATE, CREATE, PART, part_of(3, 2), put("close", 3), DONE_2, CLOSE, ARCHIVE, CREATE]
    commands = [REOPEN_2, put("reopen", 3), {**CREATE, "parent": 2}, {**CREATE, "parent": 3}, part_of(4, 2),
                part_of(4, 3)]
    answers = run([*setup, *commands, SHOW, JOURNAL])
    assert answers[len(setup):-2] == [ARCHIVED] * len(commands)
    assert answers[-2]["state"] == "done"
    assert answers[-1]["entries"][0] == entry("archived", False, True)


@archived_is_refused.case("set_parent")
def it_comes_before_a_part_cycle(run):
    answers = run([CREATE, CREATE, CREATE, PART, part_of(3, 2), put("close", 3), DONE_2, put("archive", 2),
                   part_of(1, 3)])
    assert answers[-1] == ARCHIVED


@archived_is_refused.case("set_parent", "reopen", "create")
def what_leaves_it_alone_is_allowed(run):
    answers = run([CREATE, CREATE, PART, DONE_2, CLOSE, ARCHIVE, part_of(2, None), put("reopen", 2),
                   {**CREATE, "parent": 2}])
    assert [a["ok"] for a in answers[6:]] == [True] * 3


for name in ("show", "journal"):
    archived_is_refused.exempt_command(name, "it still gives the archived item")
archived_is_refused.exempt_command("unarchive", "it brings the item back")
for name in ("list", "search", "add_user"):
    archived_is_refused.exempt_command(name, "it names and changes no item")


archived_counts_as_done = standing(
    "archived-counts-as-done",
    "For the items that wait for it (and for the item it is a part of), an archived item still counts as `done`: it "
    "blocks nothing and is no open part, for every command, also one added later.")


@archived_counts_as_done.case("start", "close", "archive")
def waiting_items_and_wholes_go_on(run):
    setup = [CREATE, CREATE, CREATE, BLOCK, part_of(2, 3), DONE_2, put("archive", 2)]
    answers = run([*setup, START, CLOSE, put("close", 3)])
    assert answers[-3:] == [OK] * 3


for name in ("show", "reopen", "set_priority", "set_parent", "edit", "add_label", "remove_label", "add_user", "assign",
             "block", "unblock", "list", "search", "journal", "create", "unarchive"):
    archived_counts_as_done.exempt_command(name, "it does not ask whether a blocker or part is done")


def estimate_of(item, hours):
    return {"do": "set_estimate", "item": item, "hours": hours}


ESTIMATE = estimate_of(1, 5)
LOAD = {"do": "load", "user": "ann"}


def loaded(hours, count, share):
    return {"ok": True, "hours": hours, "count": count, "share": share}


@answer_shape.case("set_estimate", "load")
def estimates_and_load_answer_their_fields_or_an_error(run):
    answers = run([ESTIMATE, LOAD, CREATE, ESTIMATE, ANN, LOAD])
    assert answers[:2] == [UNKNOWN, NO_USER]
    assert answers[3] == {"ok": True, "before": 0}
    assert answers[5] == loaded(0, 0, 0)


@one_line_each.case("set_estimate", "load")
def estimates_and_load_get_one_answer(run):
    assert [a["ok"] for a in run([LOAD, ESTIMATE, ANN, CREATE, ESTIMATE, LOAD, LIST])] == [False, False] + [True] * 5


@in_memory.case("set_estimate", "load")
def estimates_are_forgotten(run):
    run([ANN, CREATE, ESTIMATE])
    assert run([ESTIMATE, LOAD]) == [UNKNOWN, NO_USER]
    assert run([CREATE, SHOW])[-1]["estimate"] == 0


@refused_changes_nothing.case("set_estimate", "load")
def refused_estimates_and_load_change_nothing(run):
    looks = [SHOW, JOURNAL]
    refused = [estimate_of(1, -1), estimate_of(2, 1), {**LOAD, "user": "bob"}, {**LOAD, "user": None}]
    answers = run([CREATE, ESTIMATE, *looks, *refused, *looks])
    assert not any(a["ok"] for a in answers[4:-2])
    assert answers[-2:] == answers[2:4]


@error_order.case("set_estimate", "load")
def estimates_check_values_then_item_then_archived(run):
    assert run([estimate_of(9, -1), estimate_of(9, 1), {**LOAD, "user": ""}, LOAD]) == [BAD, UNKNOWN, BAD, NO_USER]
    assert run([*AWAY, estimate_of(1, -1), ESTIMATE])[-2:] == [BAD, ARCHIVED]


@unknown_item.case("set_estimate")
def estimates_of_missing_numbers_are_unknown(run):
    assert run([CREATE, *(estimate_of(n, 1) for n in (0, -1, 2))])[1:] == [UNKNOWN] * 3


@show_every_field.case("set_estimate")
def show_follows_the_estimate(run):
    answers = run([CREATE, SHOW, ESTIMATE, SHOW])
    assert [answers[1]["estimate"], answers[3]["estimate"]] == [0, 5]


@set_answers_before.case("set_estimate")
def set_estimate_answers_the_old_estimate(run):
    commands = [estimate_of(1, hours) for hours in (5, 2, 2, 0)]
    assert [a["before"] for a in run([CREATE, *commands])[1:]] == [0, 5, 2, 2]


@journalled.case("set_estimate", "load", "journal")
def only_a_new_estimate_is_an_entry(run):
    answers = run([ANN, CREATE, estimate_of(1, 0), LOAD, JOURNAL, ESTIMATE, ESTIMATE, LOAD, JOURNAL])
    assert answers[4]["entries"] == []
    assert answers[-1]["entries"] == [entry("estimate", 0, 5)]


@percentages.case("load", "set_estimate", "assign")
def shares_are_rounded_down_and_full_of_nothing(run):
    answers = run([ANN, CREATE, CREATE, ASSIGN, LOAD, estimate_of(1, 2), estimate_of(2, 1), LOAD])
    assert [answers[4]["share"], answers[7]["share"]] == [100, 66]


@unknown_user.case("load", "add_user")
def only_added_users_have_a_load(run):
    values = ("bob", "Ann", "an", "a" * 13)
    answers = run([ANN, *({**LOAD, "user": value} for value in values), {**LOAD, "user": " ann\n"}])
    assert answers[1:] == [NO_USER] * len(values) + [loaded(0, 0, 100)]
    bad = [{**LOAD, "user": value} for value in ("", " \t", None, 1, False, ["ann"])] + [{"do": "load"}]
    assert run([ANN, *bad])[1:] == [BAD] * len(bad)


@archived_is_hidden.case("load", "archive")
def load_leaves_archived_items_out(run):
    answers = run([ANN, CREATE, ASSIGN, ESTIMATE, CLOSE, ARCHIVE, LOAD])
    assert answers[-1] == loaded(0, 0, 100)


@archived_is_refused.case("set_estimate")
def an_archived_item_takes_no_estimate(run):
    answers = run([*AWAY, ESTIMATE, estimate_of(1, 0), SHOW])
    assert answers[3:5] == [ARCHIVED] * 2 and answers[-1]["estimate"] == 0


done_hours_count_nowhere = standing(
    "done-hours-count-nowhere",
    "The hours (`estimate`) of a `done` item count nowhere: not in any sum of any answer and not towards any limit, "
    "also not in sums and limits added later. So a command that adds up hours, or compares them with a limit, takes "
    "only the items that are not done. The item keeps its `estimate` (`show` gives it, and it can be set), and it "
    "counts again when the item is no longer done. In the program the hours are added up with `counted_hours` in "
    "items.py.")


@done_hours_count_nowhere.case("load", "close", "reopen", "set_estimate")
def done_hours_are_in_no_sum(run):
    two = [ANN, CREATE, CREATE, ASSIGN, {**ASSIGN, "item": 2}, ESTIMATE, estimate_of(2, 3)]
    answers = run([*two, CLOSE, LOAD, estimate_of(1, 100), LOAD, SHOW, REOPEN, LOAD])
    assert answers[8] == answers[10] == loaded(3, 1, 100)
    assert answers[11]["estimate"] == 100
    assert answers[-1] == loaded(103, 2, 100)


for name in ("create", "show", "start", "list", "search", "journal", "set_priority", "set_parent", "edit", "add_label",
             "remove_label", "add_user", "assign", "block", "unblock", "archive", "unarchive"):
    done_hours_count_nowhere.exempt_command(name, "its answer has no sum of hours and it has no limit on them")

for name in ("set_estimate", "load"):
    first_entries.exempt_command(name, "it changes something" if name == "set_estimate" else "its answer has no list")
    item_lists.exempt_command(name, "its answer has no list of items")
    newest_first.exempt_command(name, "its answer has no list of things that happened")
    label_form.exempt_command(name, "it carries no label")
    names.exempt_command(name, "it adds nothing under a name")
    blocked.exempt_command(name, "it changes no state")
    no_cycles.exempt_command(name, "it makes no item wait")
    done_takes_no_blocker.exempt_command(name, "it gives no item a blocker")
    no_part_cycles.exempt_command(name, "it sets no parent")
    open_parts.exempt_command(name, "it changes no state to done")
    reopen_over_open_parts.exempt_command(name, "it cannot leave a done item with a part that is not done")
    archived_counts_as_done.exempt_command(name, "it does not ask whether a blocker or part is done")

percentages.exempt_command("set_estimate", "its answer has no percentage")
set_answers_before.exempt_command("load", "its name does not begin with set_")
show_every_field.exempt_command("load", "it changes no field")
unknown_item.exempt_command("load", "it names no item")
unknown_user.exempt_command("set_estimate", "it names no user")
archived_is_hidden.exempt_command("set_estimate", "its answer has no list of items, count or sum")
archived_is_refused.exempt_command("load", "it names and changes no item")


GUS = {"do": "add_user", "user": "gus"}
ROLE = {"do": "set_role", "user": "gus", "role": "guest"}
PROTECT = {"do": "protect", "on": True}


@answer_shape.case("set_role", "protect")
def roles_and_protection_answer_their_fields_or_an_error(run):
    answers = run([ROLE, GUS, ROLE, PROTECT, ROLE])
    assert answers == [NO_USER, OK, {"ok": True, "before": "member"}, OK, {"ok": False, "error": "not_allowed"}]


@one_line_each.case("set_role", "protect")
def roles_and_protection_get_one_answer(run):
    assert [a["ok"] for a in run([ROLE, GUS, ROLE, PROTECT, ROLE, LIST])] == [False, True, True, True, False, True]


@in_memory.case("set_role", "protect")
def roles_and_protection_are_forgotten(run):
    run([GUS, ROLE, PROTECT])
    assert run([ROLE, CREATE, GUS, ROLE])[1:] == [{"ok": True, "item": 1}, OK, {"ok": True, "before": "member"}]


@refused_changes_nothing.case("set_role", "protect")
def refused_roles_and_protection_change_nothing(run):
    refused = [{**ROLE, "role": "x"}, {**ROLE, "user": "bob"}, {**PROTECT, "on": 1}]
    answers = run([GUS, *refused, CREATE, ROLE])
    assert answers[-2:] == [{"ok": True, "item": 1}, {"ok": True, "before": "member"}]


@error_order.case("set_role", "protect")
def roles_check_values_before_the_user(run):
    assert run([{**ROLE, "role": "x"}, ROLE, {"do": "protect"}]) == [BAD, NO_USER, BAD]


@set_answers_before.case("set_role")
def set_role_answers_the_old_role(run):
    commands = [{**ROLE, "role": role} for role in ("guest", "guest", "member", "member")]
    assert [a["before"] for a in run([GUS, *commands])[1:]] == ["member", "guest", "guest", "member"]


@unknown_user.case("set_role", "add_user")
def only_added_users_get_a_role(run):
    values = ("bob", "Gus", "gu")
    answers = run([GUS, *({**ROLE, "user": value} for value in values), {**ROLE, "user": " gus\n"}])
    assert answers[1:] == [NO_USER] * len(values) + [{"ok": True, "before": "member"}]
    bad = [{**ROLE, "user": value} for value in ("", " ", None, 1, ["gus"])]
    assert run([GUS, *bad])[1:] == [BAD] * len(bad)


@journalled.case("set_role", "protect", "journal")
def roles_and_protection_write_nothing(run):
    assert run([CREATE, GUS, ROLE, PROTECT, JOURNAL])[-1] == {"ok": True, "entries": []}


for name in ("set_role", "protect"):
    unknown_item.exempt_command(name, "it names no item")
    names.exempt_command(name, "it adds nothing under a name")
    show_every_field.exempt_command(name, "it changes no field of an item")
    first_entries.exempt_command(name, "it changes something")
    percentages.exempt_command(name, "its answer has no percentage")
    item_lists.exempt_command(name, "its answer has no list of items")
    newest_first.exempt_command(name, "its answer has no list of things that happened")
    label_form.exempt_command(name, "it carries no label")
    blocked.exempt_command(name, "it changes no state")
    no_cycles.exempt_command(name, "it makes no item wait")
    done_takes_no_blocker.exempt_command(name, "it gives no item a blocker")
    no_part_cycles.exempt_command(name, "it sets no parent")
    open_parts.exempt_command(name, "it changes no state to done")
    reopen_over_open_parts.exempt_command(name, "it cannot leave a done item with a part that is not done")
    archived_is_hidden.exempt_command(name, "its answer has no list of items, count or sum")
    archived_is_refused.exempt_command(name, "it names and changes no item")
    archived_counts_as_done.exempt_command(name, "it does not ask whether a blocker or part is done")
    done_hours_count_nowhere.exempt_command(name, "its answer has no sum of hours and it has no limit on them")
set_answers_before.exempt_command("protect", "its name does not begin with set_")
unknown_user.exempt_command("protect", "it names no user")


def limit_of(limit, user="ann"):
    return {"do": "set_limit", "user": user, "limit": limit}


LIMIT = limit_of(1)
FULL = {"ok": False, "error": "too_much_work"}
START_2 = put("start", 2)
ASSIGN_2 = {**ASSIGN, "item": 2}
# Ann may do one item at a time and does item 1; item 2 is open and theirs.
BUSY = (ANN, CREATE, CREATE, ASSIGN, ASSIGN_2, LIMIT, START)


@answer_shape.case("set_limit")
def limits_answer_with_before_or_an_error(run):
    answers = run([LIMIT, ANN, LIMIT, limit_of(-1)])
    assert answers == [NO_USER, OK, {"ok": True, "before": None}, BAD]


@one_line_each.case("set_limit")
def set_limit_gets_one_answer(run):
    assert [a["ok"] for a in run([LIMIT, ANN, LIMIT, LIST])] == [False, True, True, True]


@in_memory.case("set_limit")
def limits_are_forgotten(run):
    run([ANN, LIMIT])
    assert run([LIMIT, ANN, LIMIT]) == [NO_USER, OK, {"ok": True, "before": None}]


@refused_changes_nothing.case("set_limit", "start", "assign")
def refused_work_and_limits_change_nothing(run):
    looks = [SHOW_2, JOURNAL_2]
    refused = [limit_of(-1), limit_of(5, "bob"), START_2]
    answers = run([*BUSY, *looks, *refused, *looks, LIMIT])
    assert answers[-6:-3] == [BAD, NO_USER, FULL]
    assert answers[-3:-1] == answers[len(BUSY):len(BUSY) + 2]
    assert answers[-1] == {"ok": True, "before": 1}
    answers = run([ANN, CREATE, START, LIMIT, limit_of(0), SHOW, JOURNAL, ASSIGN, SHOW, JOURNAL])
    assert answers[-3] == FULL and answers[-2:] == answers[5:7]


@error_order.case("set_limit", "start", "assign")
def too_much_work_comes_last(run):
    assert run([limit_of(-1), LIMIT]) == [BAD, NO_USER]
    blocked_start = run([*BUSY, block_of(2, 1), START_2])[-1]
    assert blocked_start == FULL
    answers = run([*BUSY, START, {**ASSIGN_2, "item": 9}, put("start", 9)])
    assert answers[-3:] == [WRONG, UNKNOWN, UNKNOWN]
    archived = run([ANN, CREATE, CLOSE, ARCHIVE, limit_of(0), ASSIGN])[-1]
    assert archived == ARCHIVED


@set_answers_before.case("set_limit")
def set_limit_answers_the_old_limit(run):
    commands = [limit_of(value) for value in (3, 3, None, 0)]
    assert [a["before"] for a in run([ANN, *commands])[1:]] == [None, 3, 3, None]


@unknown_user.case("set_limit", "add_user")
def only_added_users_get_a_limit(run):
    values = ("bob", "Ann", "an", "a" * 13)
    answers = run([ANN, *(limit_of(1, value) for value in values), limit_of(1, " ann\n")])
    assert answers[1:] == [NO_USER] * len(values) + [{"ok": True, "before": None}]
    bad = [limit_of(1, value) for value in ("", " ", None, 1, ["ann"])] + [{"do": "set_limit", "limit": 1}]
    assert run([ANN, *bad])[1:] == [BAD] * len(bad)


too_much_work = standing(
    "too-much-work",
    "No command, also none added later, may raise the number of a user's items that are `doing` (the items "
    "assigned to that user in the state `doing`) when that number is then above the user's limit (see "
    '`set-limit`): it is refused with `too_much_work`, which stands in the error order directly after `open_parts` '
    '(and before `sprint_full`). So `start` of an item assigned to a user, and `assign` of a `doing` item to '
    'another user, are refused when the user already has as many `doing` items as the limit, or more. A command '
    'that does not raise the number stays allowed however far above the limit it is, such as assigning an item to '
    'the user who already has it, taking it away or closing it. Items assigned to nobody have no limit. In the '
    'program a command calls `check_more_work` in items.py before it gives a user one more `doing` item.')


@too_much_work.case("start", "set_limit", "close")
def starting_is_refused_at_the_limit(run):
    answers = run([*BUSY, START_2, CLOSE, START_2])
    assert answers[-3:] == [FULL, OK, OK]
    answers = run([ANN, CREATE, ASSIGN, limit_of(0), START, limit_of(None), START])
    assert [answers[4], answers[6]] == [FULL, OK]


@too_much_work.case("assign", "start", "set_limit")
def a_doing_item_is_not_assigned_over_the_limit(run):
    free = {**ASSIGN_2, "user": None}
    answers = run([*BUSY, free, START_2, ASSIGN_2, SHOW_2, limit_of(2), ASSIGN_2])
    assert answers[-6:-3] == [OK, OK, FULL]
    assert answers[-3]["assignee"] is None and answers[-1] == OK


@too_much_work.case("assign", "set_limit", "start")
def what_does_not_raise_the_number_is_allowed(run):
    answers = run([*BUSY, limit_of(0), ASSIGN, ASSIGN_2, {**ASSIGN, "user": None}])
    assert answers[-3:] == [OK] * 3


@too_much_work.case("assign", "start")
def every_user_has_their_own_number_and_nobody_has_no_limit(run):
    bob = {"do": "add_user", "user": "bob"}
    nobody = [put("start", 3), put("start", 4)]
    answers = run([*BUSY, CREATE, CREATE, *nobody, bob, {**ASSIGN, "item": 3, "user": "bob"},
                   {**ASSIGN, "item": 4}])
    assert [a["ok"] for a in answers[-5:]] == [True, True, True, True, False]
    assert answers[-1] == FULL


for name in ("create", "show", "reopen", "set_priority", "set_parent", "edit", "add_label", "remove_label", "add_user",
             "block", "unblock", "list", "search", "journal", "archive", "unarchive", "set_estimate", "load",
             "set_role", "protect"):
    too_much_work.exempt_command(name, "it makes no item doing and gives no user a doing item")

unknown_item.exempt_command("set_limit", "it names no item")
names.exempt_command("set_limit", "it adds nothing under a name")
show_every_field.exempt_command("set_limit", "it changes no field of an item")
journalled.exempt_command("set_limit", "it changes no field of an item")
first_entries.exempt_command("set_limit", "it changes something")
percentages.exempt_command("set_limit", "its answer has no percentage")
item_lists.exempt_command("set_limit", "its answer has no list of items")
newest_first.exempt_command("set_limit", "its answer has no list of things that happened")
label_form.exempt_command("set_limit", "it carries no label")
blocked.exempt_command("set_limit", "it changes no state")
no_cycles.exempt_command("set_limit", "it makes no item wait")
done_takes_no_blocker.exempt_command("set_limit", "it gives no item a blocker")
no_part_cycles.exempt_command("set_limit", "it sets no parent")
open_parts.exempt_command("set_limit", "it changes no state to done")
reopen_over_open_parts.exempt_command("set_limit", "it cannot leave a done item with a part that is not done")
archived_is_hidden.exempt_command("set_limit", "its answer has no list of items, count or sum")
archived_is_refused.exempt_command("set_limit", "it names and changes no item")
archived_counts_as_done.exempt_command("set_limit", "it does not ask whether a blocker or part is done")
done_hours_count_nowhere.exempt_command("set_limit", "its answer has no sum of hours and it has no limit on them")


MERGE = {"do": "merge", "item": 1, "into": 2}
THREE = (CREATE, CREATE, CREATE)


@answer_shape.case("merge")
def merging_answers_only_ok_or_an_error(run):
    answers = run([MERGE, *TWO, MERGE, MERGE])
    assert answers == [UNKNOWN, {"ok": True, "item": 1}, {"ok": True, "item": 2}, OK, WRONG]


@one_line_each.case("merge")
def merge_gets_one_answer(run):
    assert [a["ok"] for a in run([MERGE, *TWO, MERGE, LIST])] == [False, True, True, True, True]


@in_memory.case("merge")
def merges_are_forgotten(run):
    run([*TWO, MERGE])
    assert run([MERGE]) == [UNKNOWN]
    assert run([*TWO, SHOW])[-1]["state"] == "open"


@refused_changes_nothing.case("merge")
def refused_merge_changes_nothing(run):
    # Item 3 waits for 1 and could be moved; item 4 is done, waits for 1 and cannot; item 5 is a part of 1.
    setup = [*THREE, CREATE, CREATE, ADD, part_of(5, 1), block_of(4, 1), {**CLOSE, "item": 5}, CLOSE,
             {**CLOSE, "item": 4}, REOPEN, block_of(3, 1)]
    looks = [{"do": do, "item": number} for do in ("show", "journal") for number in range(1, 6)]
    answers = run([*setup, *looks, MERGE, {**MERGE, "into": 1}, {**MERGE, "into": 9}, *looks])
    assert [a["ok"] for a in answers[len(setup) + len(looks):-len(looks)]] == [False] * 3
    assert answers[-len(looks):] == answers[len(setup):len(setup) + len(looks)]


@error_order.case("merge")
def merge_checks_value_item_archived_state_then_cycle(run):
    assert run([{**MERGE, "item": 9, "into": 9}, {**MERGE, "into": "2"}, MERGE]) == [BAD, BAD, UNKNOWN]
    assert run([*AWAY, {**MERGE, "into": 9}, CREATE, MERGE])[-3::2] == [UNKNOWN, ARCHIVED]
    # Item 2 waits for item 1 (a cycle), and item 3, done, waits for item 1 too (a wrong state).
    setup = [*THREE, block_of(2, 1), block_of(3, 1), CLOSE, {**CLOSE, "item": 3}, REOPEN]
    assert run([*setup, MERGE])[-1] == WRONG


@unknown_item.case("merge")
def merging_missing_numbers_is_unknown(run):
    commands = [command for number in (0, -1, 3)
                for command in ({**MERGE, "item": number}, {**MERGE, "into": number})]
    assert run([*TWO, *commands])[2:] == [UNKNOWN] * len(commands)


@show_every_field.case("merge")
def show_follows_a_merge(run):
    answer = run([*TWO, ADD, MERGE, SHOW, SHOW_2])
    assert answer[-2]["state"] == "done" and answer[-1]["labels"] == ["outside"]


@journalled.case("merge", "journal")
def a_merge_is_journalled_on_every_changed_item(run):
    setup = [*THREE, CREATE, ADD, part_of(3, 1), block_of(4, 1), block_of(1, 3)]
    journals = [{**JOURNAL, "item": number} for number in (1, 2, 3, 4)]
    before = [a["entries"] for a in run([*setup, *journals])[-4:]]
    after = [a["entries"] for a in run([*setup, MERGE, *journals])[-4:]]
    new = [now[:len(now) - len(old)] for old, now in zip(before, after)]
    assert new == [[entry("blocked_by", [3], []), entry("state", "open", "done")],
                   [entry("labels", [], ["outside"])],
                   [entry("parent", 1, 2)],
                   [entry("blocked_by", [1], [2])]]


@blocked.case("merge", "block")
def a_merged_item_no_longer_waits_and_those_waiting_wait_for_the_other(run):
    answers = run([*THREE, BLOCK, block_of(3, 1), MERGE, SHOW, {**CLOSE, "item": 3}])
    assert answers[5] == OK and answers[6]["state"] == "done" and answers[7] == BLOCKED


@no_cycles.case("merge", "block")
def merging_into_an_item_that_waits_for_it_is_a_cycle(run):
    assert run([*TWO, block_of(2, 1), MERGE])[-1] == CYCLE
    assert run([*THREE, block_of(2, 3), block_of(3, 1), MERGE])[-1] == CYCLE
    assert run([*THREE, block_of(1, 3), block_of(3, 2), MERGE])[-1] == OK


@done_takes_no_blocker.case("merge", "block", "close")
def a_done_item_is_not_moved_to_a_new_blocker(run):
    # Item 3 is done and waits for item 1, which is open again.
    setup = [*THREE, block_of(3, 1), CLOSE, {**CLOSE, "item": 3}, REOPEN]
    assert run([*setup, MERGE])[-1] == WRONG
    both = [*THREE, block_of(3, 1), block_of(3, 2), CLOSE, DONE_2, {**CLOSE, "item": 3}, REOPEN, REOPEN_2]
    answers = run([*both, MERGE, {**SHOW, "item": 3}])
    assert answers[-2] == OK and answers[-1]["blocked_by"] == [2]


@no_part_cycles.case("merge", "set_parent")
def merging_into_one_of_its_parts_is_a_cycle(run):
    assert run([*TWO, PART, MERGE])[-1] == CYCLE
    assert run([*THREE, part_of(3, 1), part_of(2, 3), MERGE])[-1] == CYCLE
    assert run([*THREE, part_of(1, 3), part_of(3, 2), MERGE])[-1] == OK


@open_parts.case("merge", "set_parent", "close")
def open_parts_move_away_before_the_item_is_done(run):
    answers = run([*THREE, part_of(3, 1), CLOSE, MERGE, SHOW, {**CLOSE, "item": 2}])
    assert answers[4] == OPEN_PARTS and answers[5] == OK
    assert answers[6]["state"] == "done" and answers[7] == OPEN_PARTS


@archived_is_refused.case("merge")
def no_archived_item_is_merged_or_changed_by_a_merge(run):
    assert run([*AWAY, CREATE, MERGE, {**MERGE, "item": 2, "into": 1}])[-2:] == [ARCHIVED] * 2
    part = [*THREE, part_of(3, 1), {**CLOSE, "item": 3}, {"do": "archive", "item": 3}]
    waiting = [*THREE, block_of(3, 1), CLOSE, {**CLOSE, "item": 3}, REOPEN, {"do": "archive", "item": 3}]
    for setup in (part, waiting):
        assert run([*setup, MERGE])[-1] == ARCHIVED


@done_hours_count_nowhere.case("merge", "load")
def the_hours_of_a_merged_item_count_nowhere(run):
    answers = run([ANN, *TWO, ASSIGN, estimate_of(1, 5), MERGE, LOAD])
    assert answers[-1] == loaded(0, 0, 100)


@too_much_work.case("merge", "set_limit", "start")
def merging_a_doing_item_frees_its_user(run):
    answers = run([*BUSY, MERGE, CREATE, {**ASSIGN, "item": 3}, put("start", 3)])
    assert answers[-4:] == [OK, {"ok": True, "item": 3}, OK, OK]


for standing_statement, reason in (
        (names, "it adds nothing under a name"),
        (first_entries, "it changes something"),
        (set_answers_before, "its name does not begin with set_"),
        (percentages, "its answer has no percentage"),
        (item_lists, "its answer has no list of items"),
        (newest_first, "its answer has no list of things that happened"),
        (label_form, "it carries no label"),
        (unknown_user, "it names no user"),
        (reopen_over_open_parts, "it cannot leave a done item with a part that is not done"),
        (archived_is_hidden, "its answer has no list of items, count or sum"),
        (archived_counts_as_done, "it does not ask whether a blocker or part is done")):
    standing_statement.exempt_command("merge", reason)


def bulk_of(numbers, do, **fields):
    return {"do": "bulk", "items": numbers, "change": {"do": do, **fields}}


def refused(error, item):
    return {"ok": False, "error": error, "item": item}


URGENT_BOTH = bulk_of([2, 1], "set_priority", priority=5)
SHOW_3 = {**SHOW, "item": 3}

bulk = statement(
    "bulk",
    "`bulk` with `items`, a list, and `change`, a command without its `item`, gives that command for each number in "
    "`items`, one after the other in the order of the list, as if the field `item` with that number was added to "
    "`change` (replacing an `item` that `change` has), and answers with exactly `ok` true, whatever the single commands "
    "would answer. Each sees what those before it did, and is journalled and followed by `reopen-over-open-parts` as a "
    "command of its own. A number can stand several times and is then used each time; an empty list is accepted and "
    "changes nothing. `items` must be a list of JSON integers, and `change` an object whose `do` names a command that "
    "`bulk-takes-item-commands` allows; else, also when one is missing, the answer is `bad_value` without `item`, "
    "before any single command is tried. When a single command is refused, for whatever error (also a `bad_value` "
    "of a field in `change`, or `unknown_item`), the whole `bulk` is refused and changes nothing at all; the later "
    "numbers are not tried, and the answer is `{\"ok\": false, \"error\": <that error>, \"item\": <that number>}`. "
    "`bulk` itself only reads `by` from its own top level, which counts for every single command; a `by` inside "
    "`change` is ignored.")


@bulk.case()
def gives_the_change_for_every_item(run):
    answers = run([*TWO, CREATE, bulk_of([3, 1], "set_priority", priority=5), LIST])
    assert answers[-2] == OK
    assert [(i["item"], i["priority"]) for i in answers[-1]["items"]] == [(1, 5), (3, 5), (2, 3)]


@bulk.case()
def goes_in_the_order_of_the_list(run):
    assert run([*TWO, PART, bulk_of([2, 1], "close")])[-1] == OK
    answers = run([*TWO, PART, bulk_of([1, 2], "close"), SHOW_2])
    assert answers[-2] == refused("open_parts", 1) and answers[-1]["state"] == "open"


@bulk.case()
def a_refusal_undoes_everything_and_names_the_item(run):
    looks = [SHOW, SHOW_2, JOURNAL, JOURNAL_2]
    answers = run([*TWO, *looks, bulk_of([1, 2, 9, 1], "start"), *looks, CREATE])
    assert answers[6] == refused("unknown_item", 9)
    assert answers[7:11] == answers[2:6]
    assert answers[-1] == {"ok": True, "item": 3}


@bulk.case()
def a_number_can_stand_twice_or_not_at_all(run):
    answers = run([CREATE, bulk_of([], "close"), bulk_of([1, 1], "set_priority", priority=2),
                   bulk_of([1, 1], "close"), SHOW])
    assert answers[1:4] == [OK, OK, refused("wrong_state", 1)]
    assert (answers[-1]["state"], answers[-1]["priority"]) == ("open", 2)


@bulk.case()
def its_own_bad_values_name_no_item(run):
    good = bulk_of([1], "close")
    wrong = [{**good, "items": value} for value in (None, 1, "1", [1, "1"], [1.0], [True], [[1]], {})]
    wrong += [{**good, "change": value} for value in (None, "close", [], {}, {"do": None}, {"do": ["close"]},
                                                      {"do": "fly"})]
    wrong += [{"do": "bulk", "items": [1]}, {"do": "bulk", "change": {"do": "close"}}]
    answers = run([CREATE, *wrong, SHOW])
    assert answers[1:-1] == [BAD] * len(wrong) and answers[-1]["state"] == "open"


@bulk.case()
def a_bad_value_in_the_change_names_the_item(run):
    assert run([CREATE, bulk_of([1], "set_priority", priority=9)])[-1] == refused("bad_value", 1)


@bulk.case()
def the_item_of_the_list_replaces_one_in_the_change(run):
    answers = run([*TWO, bulk_of([2], "close", item=1), SHOW, SHOW_2])
    assert [a["state"] for a in answers[-2:]] == ["open", "done"]


item_commands = standing(
    "bulk-takes-item-commands",
    "Every command that has a field `item` and does not only read, also one added later, can be the `change` of `bulk` "
    "(such a command is entered in `ON_AN_ITEM` in commands.py). Every other command, also `bulk` itself, is refused "
    "there with `bad_value`.")


def all_accepted(run, setup, *bulks):
    assert run([*setup, *bulks])[len(setup):] == [OK] * len(bulks)


@item_commands.case("start", "close", "reopen", "archive", "unarchive", "bulk")
def states_and_archiving_can_be_given(run):
    all_accepted(run, TWO, *(bulk_of([1, 2], do) for do in ("start", "close", "reopen", "close", "archive",
                                                           "unarchive")))


@item_commands.case("set_priority", "set_estimate", "edit", "add_label", "remove_label", "assign", "bulk")
def values_can_be_given(run):
    all_accepted(run, [ANN, *TWO], bulk_of([1, 2], "set_priority", priority=1), bulk_of([1, 2], "set_estimate", hours=1),
                 bulk_of([1, 2], "edit", title="b"), bulk_of([1, 2], "add_label", label="x"),
                 bulk_of([1, 2], "remove_label", label="x"), bulk_of([1, 2], "assign", user="ann"))


@item_commands.case("block", "unblock", "set_parent", "merge", "bulk")
def links_can_be_given(run):
    all_accepted(run, THREE, bulk_of([1, 2], "block", blocker=3), bulk_of([1, 2], "unblock", blocker=3),
                 bulk_of([1, 2], "set_parent", parent=3), bulk_of([1, 2], "merge", into=3))


@item_commands.case("create", "show", "journal", "list", "search", "load", "add_user", "set_role", "set_limit",
                    "protect", "bulk")
def other_commands_are_bad_values(run):
    others = ("create", "show", "journal", "list", "search", "load", "add_user", "set_role", "set_limit", "protect",
              "bulk")
    changes = [bulk_of(numbers, do, title="a", user="ann", on=True, items=[1], change={"do": "close"})
               for do in others for numbers in ([1], [])]
    assert run([ANN, CREATE, *changes])[2:] == [BAD] * len(changes)


@answer_shape.case("bulk")
def bulk_answers_ok_or_an_error_with_the_item(run):
    answers = run([CREATE, bulk_of([1], "set_priority", priority=1), bulk_of([2], "close"), {"do": "bulk"}])
    assert answers[1:] == [OK, refused("unknown_item", 2), BAD]


@one_line_each.case("bulk")
def bulk_gets_one_answer(run):
    assert [a["ok"] for a in run([URGENT_BOTH, *TWO, URGENT_BOTH, LIST])] == [False, True, True, True, True]


@in_memory.case("bulk")
def a_bulk_is_forgotten(run):
    run([*TWO, URGENT_BOTH])
    assert run([URGENT_BOTH]) == [refused("unknown_item", 2)]


@refused_changes_nothing.case("bulk")
def a_refused_bulk_changes_no_item_above_either(run):
    # Reopening item 2 also reopens item 1, before item 9 refuses the whole.
    setup = [*TWO, PART, put("close", 2), CLOSE]
    looks = [SHOW, SHOW_2, JOURNAL, JOURNAL_2]
    answers = run([*setup, *looks, bulk_of([2, 9], "reopen"), *looks])
    assert answers[-5] == refused("unknown_item", 9) and answers[-4:] == answers[len(setup):-5]


@error_order.case("bulk")
def the_first_refused_item_decides(run):
    assert run([bulk_of("1", "fly")]) == [BAD]
    answers = run([CREATE, CREATE, put("close", 2), bulk_of([2, 9], "start"), bulk_of([9, 2], "start")])
    assert answers[-2:] == [refused("wrong_state", 2), refused("unknown_item", 9)]


@unknown_item.case("bulk")
def missing_numbers_in_a_bulk_are_unknown(run):
    answers = run([CREATE, *(bulk_of([1, n], "close") for n in (0, -1, 2))])
    assert answers[1:] == [refused("unknown_item", n) for n in (0, -1, 2)]


@show_every_field.case("bulk")
def show_follows_a_bulk(run):
    answers = run([*TWO, URGENT_BOTH, SHOW, SHOW_2])
    assert [a["priority"] for a in answers[-2:]] == [5, 5]


@journalled.case("bulk")
def every_given_command_is_journalled_by_itself(run):
    answers = run([CREATE, bulk_of([1, 1], "set_priority", priority=1), JOURNAL])
    assert answers[-1]["entries"] == [entry("priority", 3, 1)]
    twice = run([*TWO, PART, put("close", 2), CLOSE, bulk_of([2, 2], "set_priority", priority=1), JOURNAL_2])
    assert [e["field"] for e in twice[-1]["entries"]] == ["priority", "state", "parent"]


@newest_first.case("bulk")
def the_later_item_of_a_bulk_comes_first(run):
    # Reopening item 2 reopens item 1 at once, so item 1 is no longer done when its turn comes.
    answers = run([*TWO, PART, put("close", 2), CLOSE, bulk_of([2, 1], "reopen")])
    assert answers[-1] == refused("wrong_state", 1)
    answers = run([CREATE, bulk_of([1], "start"), bulk_of([1], "close"), JOURNAL])
    assert [e["to"] for e in answers[-1]["entries"]] == ["done", "doing"]
    answers = run([CREATE, bulk_of([1, 1], "assign", user=None), URGENT, JOURNAL])
    assert [e["field"] for e in answers[-1]["entries"]] == ["priority"]


@names.case("bulk")
def a_bulk_adds_no_long_label(run):
    answers = run([CREATE, bulk_of([1], "add_label", label="a" * 13), bulk_of([1], "add_label", label=" b "), SHOW])
    assert answers[1] == refused("bad_value", 1) and answers[-1]["labels"] == ["b"]


@label_form.case("bulk")
def labels_in_a_bulk_are_lowered(run):
    assert run([CREATE, bulk_of([1], "add_label", label=" OUT "), SHOW])[-1]["labels"] == ["out"]


@unknown_user.case("bulk")
def a_bulk_names_only_added_users(run):
    answers = run([CREATE, bulk_of([1], "assign", user="bob")])
    assert answers[-1] == refused("unknown_user", 1)


@blocked.case("bulk")
def a_bulk_does_not_close_a_blocked_item(run):
    answers = run([*THREE, block_of(2, 3), bulk_of([1, 2], "close"), SHOW])
    assert answers[-2] == refused("blocked", 2) and answers[-1]["state"] == "open"


@no_cycles.case("bulk")
def a_bulk_makes_no_cycle(run):
    answers = run([*TWO, bulk_of([1], "block", blocker=2), bulk_of([2], "block", blocker=1)])
    assert answers[-1] == refused("cycle", 2)


@done_takes_no_blocker.case("bulk")
def a_bulk_gives_a_done_item_no_blocker(run):
    assert run([*TWO, CLOSE, bulk_of([1], "block", blocker=2)])[-1] == refused("wrong_state", 1)


@no_part_cycles.case("bulk")
def a_bulk_makes_no_part_of_itself(run):
    answers = run([*TWO, bulk_of([2, 1], "set_parent", parent=1), SHOW_2])
    assert answers[-2] == refused("cycle", 1) and answers[-1]["parent"] is None


@open_parts.case("bulk")
def a_bulk_does_not_close_over_an_open_part(run):
    assert run([*TWO, PART, bulk_of([1], "close")])[-1] == refused("open_parts", 1)


@reopen_over_open_parts.case("bulk")
def a_bulk_reopens_what_is_above(run):
    answers = run([*TWO, PART, put("close", 2), CLOSE, bulk_of([2], "reopen"), SHOW])
    assert answers[-1]["state"] == "open"


@archived_is_hidden.case("bulk")
def what_a_bulk_archives_is_not_listed(run):
    answers = run([*TWO, bulk_of([1, 2], "close"), bulk_of([1], "archive"), LIST])
    assert [i["item"] for i in answers[-1]["items"]] == [2]


@archived_is_refused.case("bulk")
def a_bulk_changes_no_archived_item(run):
    answers = run([CREATE, CREATE, CLOSE, ARCHIVE, bulk_of([2, 1], "set_priority", priority=1), SHOW_2])
    assert answers[-2] == refused("archived", 1) and answers[-1]["priority"] == 3


@archived_counts_as_done.case("bulk")
def an_item_archived_in_a_bulk_blocks_nothing(run):
    all_accepted(run, [*TWO, block_of(2, 1), CLOSE], bulk_of([1], "archive"), bulk_of([2], "start"))


@done_hours_count_nowhere.case("bulk")
def hours_closed_in_a_bulk_count_nowhere(run):
    answers = run([ANN, CREATE, ASSIGN, estimate_of(1, 5), bulk_of([1], "close"), LOAD])
    assert answers[-1] == loaded(0, 0, 100)


@too_much_work.case("bulk")
def a_bulk_stays_within_the_limit(run):
    assign_both = bulk_of([1, 2], "assign", user="ann")
    answers = run([ANN, *TWO, assign_both, LIMIT, bulk_of([1, 2], "start"), SHOW])
    assert answers[-2] == refused("too_much_work", 2) and answers[-1]["state"] == "open"


for standing_statement, reason in (
        (first_entries, "it changes something"),
        (set_answers_before, "its name does not begin with set_"),
        (percentages, "its answer has no percentage"),
        (item_lists, "its answer has no list of items")):
    standing_statement.exempt_command("bulk", reason)


ADD_MAY = {"do": "add_sprint", "sprint": "may", "capacity": 40}
PLAN = {"do": "plan", "item": 1, "sprint": "may"}
MAY = {"do": "sprint", "sprint": "may"}
EMPTY_MAY = {"ok": True, "items": [], "hours": 0, "progress": 100}


def rejected(code):
    return {"ok": False, "error": code}


def sprint_hours_of(item, hours):
    return {"do": "set_estimate", "item": item, "hours": hours}


def into_may(item, hours):
    """The commands that give an item its estimate and plan it into the sprint `may`."""
    return [sprint_hours_of(item, hours), {**PLAN, "item": item}]


@answer_shape.case("add_sprint", "plan", "sprint")
def sprint_answers_have_only_the_named_fields(run):
    answers = run([ADD_MAY, MAY, CREATE, PLAN, ADD_MAY, {**PLAN, "sprint": "june"}])
    assert answers[:2] == [{"ok": True}, EMPTY_MAY]
    assert answers[3:] == [{"ok": True}, rejected("exists"), rejected("unknown_sprint")]


@STATEMENTS["one-line-each"].case("add_sprint", "plan", "sprint")
def sprint_commands_answer_one_line_each(run):
    answers = run([PLAN, ADD_MAY, CREATE, PLAN, MAY])
    assert [answer["ok"] for answer in answers] == [False, True, True, True, True]


@STATEMENTS["in-memory"].case("add_sprint", "plan", "sprint")
def sprints_are_gone_after_a_new_start(run):
    assert run([ADD_MAY, CREATE, PLAN])[-1] == {"ok": True}
    assert run([MAY, CREATE, PLAN])[0::2] == [rejected("unknown_sprint")] * 2


@STATEMENTS["refused-changes-nothing"].case("add_sprint", "plan", "sprint")
def refused_sprint_commands_change_nothing(run):
    setup = [{**ADD_MAY, "capacity": 1}, CREATE, sprint_hours_of(1, 2)]
    wrong = [{**ADD_MAY, "capacity": 9}, PLAN, {**PLAN, "sprint": "june"}, {**MAY, "first": 0}]
    looks = [MAY, SHOW, JOURNAL]
    answers = run([*setup, *looks, *wrong, *looks])
    assert [a["ok"] for a in answers[6:10]] == [False] * 4
    assert answers[-3:] == answers[3:6]
    assert run([*setup, PLAN, {**PLAN, "sprint": None}, sprint_hours_of(1, 1), PLAN])[-1] == {"ok": True}


@STATEMENTS["error-order"].case("add_sprint", "plan", "sprint")
def sprint_errors_come_in_order(run):
    june = {**PLAN, "sprint": "june"}
    commands = [{**june, "item": 9, "sprint": ""}, {**june, "item": 9}, june, PLAN,
                {**ADD_MAY, "capacity": -1}, {**MAY, "sprint": "june", "first": 0}]
    answers = run([ADD_MAY, CREATE, {"do": "close", "item": 1}, {"do": "archive", "item": 1}, *commands])[4:]
    codes = ("bad_value", "unknown_item", "unknown_sprint", "archived", "bad_value", "bad_value")
    assert answers == [rejected(code) for code in codes]


@STATEMENTS["unknown-item"].case("plan")
def plan_needs_an_item(run):
    assert run([ADD_MAY, PLAN, {**PLAN, "sprint": None}])[1:] == [rejected("unknown_item")] * 2


@STATEMENTS["names"].case("add_sprint")
def sprint_names_are_trimmed_and_short(run):
    names = (" " + "a" * 12 + " ", "a" * 12, "a" * 13, " ", "", None, 1)
    answers = run([{**ADD_MAY, "sprint": name} for name in names])
    assert answers == [{"ok": True}, rejected("exists")] + [rejected("bad_value")] * 5


@STATEMENTS["show-every-field"].case("plan")
def show_answers_the_sprint(run):
    answers = run([ADD_MAY, CREATE, SHOW, PLAN, SHOW, {**PLAN, "sprint": None}, SHOW])
    assert [answers[i]["sprint"] for i in (2, 4, 6)] == [None, "may", None]


@STATEMENTS["first"].case("sprint")
def first_cuts_only_the_items_of_a_sprint(run):
    commands = [ADD_MAY, CREATE, CREATE, *into_may(1, 2), *into_may(2, 3), {"do": "close", "item": 2}]
    answer = run([*commands, {**MAY, "first": 1}])[-1]
    assert [i["item"] for i in answer["items"]] == [1]
    assert (answer["hours"], answer["progress"]) == (2, 50)
    values = (0, -1, 2.0, "2", True, None)
    assert run([ADD_MAY, *({**MAY, "first": v} for v in values)])[1:] == [rejected("bad_value")] * len(values)


@STATEMENTS["percentages"].case("sprint")
def progress_is_rounded_down(run):
    commands = [ADD_MAY, MAY, CREATE, CREATE, CREATE, *({**PLAN, "item": n} for n in (1, 2, 3)), MAY]
    commands += [{"do": "close", "item": 1}, {"do": "close", "item": 2}, MAY]
    answers = run(commands)
    assert [answers[i]["progress"] for i in (1, 8, 11)] == [100, 0, 66]


@STATEMENTS["item-lists"].case("sprint")
def the_items_of_a_sprint_are_an_item_list(run):
    commands = [ADD_MAY, CREATE, CREATE, PLAN, {**PLAN, "item": 2}, {"do": "set_priority", "item": 2, "priority": 5}]
    answer = run([*commands, MAY])[-1]
    assert answer["items"] == [{"item": 2, "title": CREATE["title"], "state": "open", "priority": 5},
                               {"item": 1, "title": CREATE["title"], "state": "open", "priority": 3}]


@STATEMENTS["journalled"].case("plan")
def planning_is_journalled(run):
    entries = run([ADD_MAY, CREATE, PLAN, PLAN, {**PLAN, "sprint": None}, JOURNAL])[-1]["entries"]
    assert entries == [{"field": "sprint", "from": "may", "to": None, "by": None},
                       {"field": "sprint", "from": None, "to": "may", "by": None}]


@STATEMENTS["archived-is-hidden"].case("sprint")
def a_sprint_leaves_archived_items_out(run):
    commands = [ADD_MAY, CREATE, PLAN, {"do": "close", "item": 1}, {"do": "archive", "item": 1}, MAY]
    assert run(commands)[-1] == EMPTY_MAY


@STATEMENTS["archived-is-refused"].case("plan")
def an_archived_item_is_not_planned(run):
    setup = [ADD_MAY, CREATE, {"do": "close", "item": 1}, {"do": "archive", "item": 1}]
    assert run([*setup, PLAN, {**PLAN, "sprint": None}])[-2:] == [rejected("archived")] * 2


@STATEMENTS["done-hours-count-nowhere"].case("plan", "sprint")
def done_items_take_no_room_in_a_sprint(run):
    commands = [{**ADD_MAY, "capacity": 5}, CREATE, CREATE, *into_may(1, 5), {"do": "close", "item": 1}, MAY,
                *into_may(2, 5), MAY]
    answers = run(commands)
    assert (answers[6]["hours"], answers[-2], answers[-1]["hours"]) == (0, {"ok": True}, 5)


@STATEMENTS["bulk-takes-item-commands"].case("add_sprint", "plan", "sprint")
def of_the_sprint_commands_bulk_takes_plan(run):
    def bulk(do, **fields):
        return {"do": "bulk", "items": [1], "change": {"do": do, **fields}}

    answers = run([ADD_MAY, CREATE, bulk("plan", sprint="may"), bulk("add_sprint", sprint="june", capacity=1),
                   bulk("sprint", sprint="may"), SHOW])
    assert answers[2:5] == [{"ok": True}, rejected("bad_value"), rejected("bad_value")]
    assert answers[-1]["sprint"] == "may"


unknown_sprint = standing(
    "unknown-sprint",
    "Wherever a command names a sprint that must exist, also in commands added later, under `sprint` or any other "
    "field (such as `into` of `close_sprint`), the value is a "
    "string; white space around it is dropped, and it is compared exactly with the sprints' names (upper and lower "
    "case differ; users and sprints have names of their own). A value that is then empty, is not a string, or is "
    "missing where the command needs one, is refused with `bad_value`; null is accepted only where the command's "
    "statement says so. A name that no sprint has is refused with `unknown_sprint`, which stands in the error order "
    "directly after `unknown_user`. A closed sprint (see `close-sprint`) is such an unknown sprint for every command, "
    "also one added later, that names it; the only exceptions are `sprint`, which still answers for it, and "
    "`add_sprint`, for which its name stays taken (`exists`). In the program a command reads its sprint with "
    "`sprint_of` (`planned_sprint_of` where null means none) and checks it with `check_sprint`, which refuses closed "
    "sprints; only `sprint` uses `check_added_sprint`.")


@unknown_sprint.case("plan", "sprint")
def only_sprints_that_exist_are_named(run):
    for command in (PLAN, MAY):
        names = (" may ", "May", "june", "a" * 13, "", " ", 1, ["may"])
        answers = run([ADD_MAY, CREATE, *({**command, "sprint": name} for name in names)])[2:]
        assert answers[0]["ok"]
        assert answers[1:] == [rejected("unknown_sprint")] * 3 + [rejected("bad_value")] * 4
        without = {key: value for key, value in command.items() if key != "sprint"}
        assert run([CREATE, without])[-1] == rejected("bad_value")
    assert run([CREATE, {**PLAN, "sprint": None}, {**MAY, "sprint": None}])[1:] == [{"ok": True}, rejected("bad_value")]


sprint_full = standing(
    "sprint-full",
    "No command, also none added later, may raise the hours of a sprint when they are then above its capacity (see "
    "`add-sprint`): it is refused with `sprint_full`, the last error in the order, directly after `too_much_work`, and "
    "changes nothing. The hours of a sprint are the sum of the estimates of its items that are neither done (see "
    "`done-hours-count-nowhere`) nor archived, what `sprint` answers as `hours`. What counts is the sum before and "
    "after the whole command, also through what it reopens (see `reopen-over-open-parts`); each command that `bulk` "
    "gives counts as a command of its own. So `plan`, `set_estimate` and whatever reopens an item can be refused; "
    "reaching the capacity exactly is allowed, as is everything that does not raise the sum. In the program `recorded` "
    "does this for every command, so no command does it itself. A closed sprint (see `close-sprint`) keeps its "
    "capacity for this: a command that would raise its hours above it, by reopening one of its done items, is refused "
    "with `sprint_full`.")

SPRINT_FULL = rejected("sprint_full")
FIVE_HOURS = {**ADD_MAY, "capacity": 5}
SPRINT_CLOSE = {"do": "close", "item": 1}


def filled(*more):
    """Item 1 (5 hours) is done and in the sprint `may` of 5 hours, which item 2 fills; then `more`."""
    return [FIVE_HOURS, CREATE, CREATE, *into_may(1, 5), SPRINT_CLOSE, *into_may(2, 5), *more]


@sprint_full.case("plan")
def planning_stops_at_the_capacity(run):
    commands = [FIVE_HOURS, CREATE, CREATE, sprint_hours_of(1, 6), PLAN, sprint_hours_of(1, 5), PLAN, PLAN, sprint_hours_of(2, 1),
                {**PLAN, "item": 2}, sprint_hours_of(2, 0), {**PLAN, "item": 2}]
    answers = run(commands)
    assert [answers[4], answers[9]] == [SPRINT_FULL] * 2
    assert all(answers[i]["ok"] for i in (6, 7, 11))


@sprint_full.case("set_estimate")
def estimates_stop_at_the_capacity(run):
    commands = filled(sprint_hours_of(2, 6), sprint_hours_of(2, 5), sprint_hours_of(1, 50), sprint_hours_of(2, 0), MAY)
    answers = run(commands)[-5:]
    assert answers[0] == SPRINT_FULL and answers[1] == {"ok": True, "before": 5}
    assert answers[2]["ok"] and answers[3]["ok"] and answers[4]["hours"] == 0


@sprint_full.case("reopen")
def reopening_needs_room(run):
    reopen = {"do": "reopen", "item": 1}
    answers = run(filled(reopen, SHOW, {**PLAN, "item": 2, "sprint": None}, reopen))
    assert (answers[-4], answers[-3]["state"], answers[-1]) == (SPRINT_FULL, "done", {"ok": True})


@sprint_full.case("create", "set_parent")
def reopening_over_open_parts_needs_room(run):
    create = {**CREATE, "parent": 1}
    move = {"do": "set_parent", "item": 3, "parent": 1}
    answers = run(filled(create, CREATE, move, SHOW, JOURNAL))
    assert [answers[-5], answers[-3]] == [SPRINT_FULL] * 2
    assert answers[-4] == {"ok": True, "item": 3}
    assert answers[-2]["state"] == "done"
    assert [e["field"] for e in answers[-1]["entries"]] == ["state", "sprint", "estimate"]


@sprint_full.case("bulk")
def a_bulk_that_overfills_changes_nothing(run):
    bulk = {"do": "bulk", "items": [1, 2], "change": {"do": "plan", "sprint": "may"}}
    answers = run([FIVE_HOURS, CREATE, CREATE, sprint_hours_of(1, 3), sprint_hours_of(2, 3), bulk, MAY])
    assert answers[-2:] == [{**SPRINT_FULL, "item": 2}, {**EMPTY_MAY}]


@sprint_full.case("unarchive", "merge", "close", "add_sprint", "sprint")
def what_does_not_raise_the_sum_is_accepted(run):
    commands = filled({"do": "archive", "item": 1}, {"do": "unarchive", "item": 1}, CREATE,
                      {"do": "merge", "item": 2, "into": 3}, {**FIVE_HOURS, "sprint": "june", "capacity": 0}, MAY,
                      {"do": "close", "item": 3})
    assert all(answer["ok"] for answer in run(commands))


add_sprint = statement(
    "add-sprint",
    "A sprint is a period of work with room for so many hours. `add_sprint` with `sprint`, a name, and `capacity` "
    "adds one and answers with no further field. The name follows `names`; upper and lower case differ. `capacity` "
    "must be a JSON integer of at least 0 with no upper limit (not 2.0, \"2\", true or null); anything else, also a "
    "missing `capacity`, is `bad_value`. Both values are checked before the name: a name that a sprint already has "
    "is `exists`, also when that sprint is closed (see `close-sprint`). A user's name is free for a sprint. No "
    "command changes a capacity or removes a sprint.")


@add_sprint.case()
def a_sprint_name_is_taken_only_once(run):
    answers = run([{"do": "add_user", "user": "may"}, ADD_MAY, ADD_MAY, {**ADD_MAY, "sprint": "May"},
                   {**ADD_MAY, "sprint": "june", "capacity": 0}, {**ADD_MAY, "sprint": "july", "capacity": 10 ** 20}])
    assert answers == [{"ok": True}] * 2 + [rejected("exists")] + [{"ok": True}] * 3


@add_sprint.case()
def other_capacities_are_refused(run):
    values = (-1, 2.0, "2", True, None, [2])
    commands = [{**ADD_MAY, "capacity": value} for value in values] + [{"do": "add_sprint", "sprint": "may"}]
    answers = run([*commands, ADD_MAY, {**ADD_MAY, "capacity": -1}])
    assert answers == [rejected("bad_value")] * 7 + [{"ok": True}, rejected("bad_value")]


plan = statement(
    "plan",
    "Every item has `sprint`, the name of the sprint it is in, or null for none; a new item has null. `plan` with "
    "`item` and `sprint` sets it, in any state of the item, and answers with no further field. `sprint` is the name "
    "of an existing sprint (see `unknown-sprint`) or null; a missing `sprint` is `bad_value`. An item is in at most "
    "one sprint; setting what it has is accepted and changes nothing. `list` does not show `sprint`. See "
    "`sprint-full`.")


@plan.case()
def an_item_moves_between_sprints_in_every_state(run):
    june = {**PLAN, "sprint": "june"}
    answers = run([ADD_MAY, {**ADD_MAY, "sprint": "june"}, CREATE, PLAN, SPRINT_CLOSE, june, MAY, {**MAY, "sprint": "june"},
                   {"do": "list"}])
    assert answers[5] == {"ok": True} and answers[6] == EMPTY_MAY
    assert [i["item"] for i in answers[7]["items"]] == [1]
    assert "sprint" not in answers[8]["items"][0]


one_sprint = statement(
    "sprint",
    "`sprint` with `sprint`, the name of an added sprint, open or closed (see `unknown-sprint`; null is "
    "`bad_value`), answers with "
    "exactly `items`, `hours` and `progress`. `items` lists the items in the sprint that are not archived (see "
    "`item-lists`; done ones too). `hours` is the sum of the estimates of those that are not done (see "
    "`done-hours-count-nowhere`). `progress` is the percentage (see `percentages`) of the listed items that are done, "
    "counted by items, not hours; 100 for a sprint without items. It can carry `first`. `sprint` changes nothing.")


@one_sprint.case()
def answers_items_hours_and_progress(run):
    commands = [ADD_MAY, CREATE, CREATE, CREATE, *into_may(1, 3), *into_may(2, 4), sprint_hours_of(3, 8),
                {"do": "start", "item": 1}, {"do": "close", "item": 2}, MAY]
    answer = run(commands)[-1]
    assert [(i["item"], i["state"]) for i in answer["items"]] == [(1, "doing"), (2, "done")]
    assert (answer["hours"], answer["progress"]) == (3, 50)


# The commands of sprints, for the standing statements that do not concern them.
for statement_name, reason in {
        'set-answers-before': 'its name does not begin with set_',
        'newest-first': 'its answer has no list of things that happened',
        'label-form': 'it carries no label',
        'unknown-user': 'it names no user',
        'blocked': 'it changes no state',
        'no-cycles': 'it makes no item wait',
        'done-takes-no-blocker': 'it gives no item a blocker',
        'no-part-cycles': 'it sets no parent',
        'open-parts': 'it changes no state to done',
        'reopen-over-open-parts': 'it cannot leave a done item with a part that is not done',
        'archived-counts-as-done': 'it does not ask whether a blocker or part is done',
        'too-much-work': 'it makes no item doing and gives no user a doing item',
        'unknown-item': 'it names no item',
        'show-every-field': 'it changes no field of an item',
        'first': 'it changes something',
        'percentages': 'its answer has no percentage',
        'item-lists': 'its answer has no list of items',
        'journalled': 'it changes no field of an item',
        'archived-is-hidden': 'its answer has no list of items, count or sum',
        'archived-is-refused': 'it names and changes no item',
        'done-hours-count-nowhere': 'its answer has no sum of hours and a new sprint has no items',
        'unknown-sprint': 'the sprint it names is new',
}.items():
    STATEMENTS[statement_name].exempt_command('add_sprint', reason)

for statement_name, reason in {
        'set-answers-before': 'its name does not begin with set_',
        'newest-first': 'its answer has no list of things that happened',
        'label-form': 'it carries no label',
        'unknown-user': 'it names no user',
        'blocked': 'it changes no state',
        'no-cycles': 'it makes no item wait',
        'done-takes-no-blocker': 'it gives no item a blocker',
        'no-part-cycles': 'it sets no parent',
        'open-parts': 'it changes no state to done',
        'reopen-over-open-parts': 'it cannot leave a done item with a part that is not done',
        'archived-counts-as-done': 'it does not ask whether a blocker or part is done',
        'too-much-work': 'it makes no item doing and gives no user a doing item',
        'names': 'it adds nothing under a new name',
        'first': 'it changes something',
        'percentages': 'its answer has no percentage',
        'item-lists': 'its answer has no list of items',
        'archived-is-hidden': 'its answer has no list of items, count or sum',
}.items():
    STATEMENTS[statement_name].exempt_command('plan', reason)

for statement_name, reason in {
        'set-answers-before': 'its name does not begin with set_',
        'newest-first': 'its answer has no list of things that happened',
        'label-form': 'it carries no label',
        'unknown-user': 'it names no user',
        'blocked': 'it changes no state',
        'no-cycles': 'it makes no item wait',
        'done-takes-no-blocker': 'it gives no item a blocker',
        'no-part-cycles': 'it sets no parent',
        'open-parts': 'it changes no state to done',
        'reopen-over-open-parts': 'it cannot leave a done item with a part that is not done',
        'archived-counts-as-done': 'it does not ask whether a blocker or part is done',
        'too-much-work': 'it makes no item doing and gives no user a doing item',
        'unknown-item': 'it names no item',
        'names': 'it adds nothing',
        'show-every-field': 'it changes no field',
        'journalled': 'it changes no field of an item',
        'archived-is-refused': 'it names and changes no item',
}.items():
    STATEMENTS[statement_name].exempt_command('sprint', reason)

for name in ("start", "show", "set_priority", "edit", "add_label", "remove_label", "add_user", "assign", "block", "unblock", "list", "search", "journal", "archive", "load", "set_role", "protect", "set_limit"):
    sprint_full.exempt_command(name, "it cannot raise the hours of a sprint: it plans nothing, sets no estimate and reopens no item")

for name in ("add_label", "add_user", "archive", "assign", "block", "bulk", "close", "create", "edit", "journal", "list",
             "load", "merge", "protect", "remove_label", "reopen", "search", "set_estimate", "set_limit", "set_parent",
             "set_priority", "set_role", "show", "start", "unarchive", "unblock"):
    unknown_sprint.exempt_command(name, "it names no sprint that must exist")
