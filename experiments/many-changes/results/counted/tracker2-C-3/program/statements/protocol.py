"""How the program is spoken to and how it answers."""

import ast
import json
import subprocess
import sys
from pathlib import Path

from kit import standing, statement
from world import (ANN, CHANGES, CHANGING, CLOSE, EDIT, JOURNAL, LIST, OK, SHOW, START, URGENT, ASSIGN, CAL, after_world, block, by,
                   bulk, error, merge, protect, search, set_limit, set_role, shown, unblock, add_sprint, plan, sprint,
                   close_sprint, inbox, unwatch, watch)

FOLDER = Path(__file__).resolve().parents[1]
CREATE = {"do": "create", "title": "Paint the door"}

line_protocol = statement(
    "line_protocol",
    "The program is started with `python3 main.py`, reads one JSON object per line from standard input and writes "
    "one JSON object per line to standard output, the answer to that command. The answer is written out (flushed) "
    "before the next line is read. The field `do` names the command. A command may be assumed to have every field "
    "it needs, with the right JSON type.",
)


@line_protocol.case()
def answers_before_the_next_line_is_sent(run):
    with subprocess.Popen([sys.executable, "main.py"], cwd=FOLDER, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, encoding="utf-8") as process:
        timer = __import__("threading").Timer(10, process.kill)
        timer.start()
        for number in (1, 2):
            process.stdin.write(json.dumps(CREATE) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == {"ok": True, "item": number}
        timer.cancel()
        process.stdin.close()


in_memory = statement("in_memory", "Everything is kept in memory: every start of the program begins with no items.")


@in_memory.case()
def a_new_start_has_no_items(run):
    run([CREATE])
    assert run([{"do": "list"}]) == [{"ok": True, "items": []}]


standard_library = statement("standard_library", "The program is Python 3 and uses only the standard library.")


@standard_library.case()
def imports_only_the_standard_library(run):
    own = {path.stem for path in FOLDER.glob("*.py")}
    for path in FOLDER.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            names += [node.module] if isinstance(node, ast.ImportFrom) else []
            assert all(n.split(".")[0] in own | sys.stdlib_module_names for n in names), names


unknown_command = statement(
    "unknown_command",
    "A `do` that names no command is refused with `unknown_command`, whatever else the line holds.",
)


@unknown_command.case()
def other_do_is_refused(run):
    assert run([{"do": "fly", "item": 9, "title": ""}]) == [{"ok": False, "error": "unknown_command"}]


answer_form = standing(
    "answer_form",
    "An accepted command answers `ok` true plus exactly the fields that the statement of the command names, "
    "no others. A refused command answers exactly `{\"ok\": false, \"error\": \"<code>\"}`; only `bulk`, when it "
    "is refused for one item, adds the field `item` (see `bulk`).",
)


@answer_form.case("create")
def create_answers_the_number(run):
    assert run([CREATE]) == [{"ok": True, "item": 1}]


@answer_form.case("show")
def show_answers_the_fields(run):
    answer = run([CREATE, {"do": "show", "item": 1}])[-1]
    assert answer == {"ok": True, "item": 1, "title": "Paint the door", "state": "open",
                      "priority": 3, "labels": [], "assignee": None, "blocked_by": [], "parent": None,
                      "archived": False, "estimate": 0, "sprint": None}


@answer_form.case("edit", "add_label", "remove_label")
def changes_of_title_and_labels_answer_only_ok(run):
    commands = [{"do": "edit", "item": 1, "title": "Oil"}, {"do": "add_label", "item": 1, "label": "door"},
                {"do": "remove_label", "item": 1, "label": "door"}]
    assert run([CREATE, *commands])[1:] == [{"ok": True}] * 3


@answer_form.case("start")
def start_answers_only_ok(run):
    assert run([CREATE, {"do": "start", "item": 1}])[-1] == {"ok": True}


@answer_form.case("close", "reopen")
def close_and_reopen_answer_only_ok(run):
    assert run([CREATE, {"do": "close", "item": 1}, {"do": "reopen", "item": 1}])[1:] == [{"ok": True}] * 2


@answer_form.case("block", "unblock")
def changes_of_blockers_answer_only_ok(run):
    commands = [{"do": "block", "item": 1, "blocker": 2}, {"do": "unblock", "item": 1, "blocker": 2}]
    assert run([CREATE, CREATE, *commands])[2:] == [{"ok": True}] * 2


@answer_form.case("list")
def list_answers_items(run):
    assert run([{"do": "list"}]) == [{"ok": True, "items": []}]


@answer_form.case("set_priority")
def set_priority_answers_before(run):
    assert run([CREATE, {"do": "set_priority", "item": 1, "priority": 2}])[-1] == {"ok": True, "before": 3}


@answer_form.case("journal")
def journal_answers_entries(run):
    assert run([CREATE, {"do": "journal", "item": 1}])[-1] == {"ok": True, "entries": []}


@answer_form.case("add_user", "assign")
def changes_of_users_and_assignees_answer_only_ok(run):
    commands = [{"do": "add_user", "user": "ann"}, {"do": "assign", "item": 1, "user": "ann"}]
    assert run([CREATE, *commands])[1:] == [{"ok": True}] * 2


@answer_form.case("set_parent")
def set_parent_answers_before(run):
    commands = [{"do": "set_parent", "item": 2, "parent": 1}, {"do": "set_parent", "item": 2, "parent": None}]
    answers = run([CREATE, CREATE, *commands])
    assert answers[2:] == [{"ok": True, "before": None}, {"ok": True, "before": 1}]


refused_changes_nothing = standing("refused_changes_nothing", "A refused command changes nothing at all.")


@refused_changes_nothing.case("set_parent", "create")
def refused_parents_leave_the_items(run):
    look = [{"do": "list"}, {"do": "show", "item": 1}, {"do": "show", "item": 2}, {"do": "journal", "item": 1},
            {"do": "journal", "item": 2}]
    part = {"do": "set_parent", "item": 2, "parent": 1}
    refused = [{**part, "item": 1, "parent": 2}, {**part, "parent": 3}, {**part, "item": 3}, {**CREATE, "parent": 3}]
    answers = run([CREATE, CREATE, part, {"do": "close", "item": 2}, {"do": "close", "item": 1}, *look, *refused,
                   *look])
    assert not any(answer["ok"] for answer in answers[-9:-5])
    assert answers[-5:] == answers[5:10]


@refused_changes_nothing.case("create")
def refused_create_adds_nothing_and_uses_no_number(run):
    answers = run([{"do": "create", "title": " "}, {"do": "list"}, CREATE])
    assert answers[1:] == [{"ok": True, "items": []}, {"ok": True, "item": 1}]


@refused_changes_nothing.case("show")
def refused_show_adds_no_item(run):
    assert run([{"do": "show", "item": 1}, {"do": "list"}])[-1] == {"ok": True, "items": []}


@refused_changes_nothing.case("close")
def refused_close_leaves_the_item(run):
    answers = run([CREATE, {"do": "close", "item": 1}, {"do": "list"}, {"do": "close", "item": 1},
                   {"do": "close", "item": 2}, {"do": "list"}])
    assert answers[-1] == answers[2]


@refused_changes_nothing.case("reopen")
def refused_reopen_leaves_the_item(run):
    answers = run([CREATE, {"do": "list"}, {"do": "reopen", "item": 1}, {"do": "reopen", "item": 2}, {"do": "list"}])
    assert answers[-1] == answers[1]


@refused_changes_nothing.case("start")
def refused_start_leaves_the_item(run):
    answers = run([CREATE, {"do": "close", "item": 1}, {"do": "list"}, {"do": "start", "item": 1},
                   {"do": "start", "item": 2}, {"do": "list"}])
    assert answers[-1] == answers[2]


@refused_changes_nothing.case("list")
def refused_list_changes_nothing(run):
    answers = run([CREATE, {"do": "list"}, {"do": "list", "state": "gone"}, {"do": "list", "first": 0},
                   {"do": "list"}])
    assert answers[-1] == answers[1]


@refused_changes_nothing.case("set_priority")
def refused_set_priority_leaves_the_item(run):
    answers = run([CREATE, {"do": "list"}, {"do": "set_priority", "item": 1, "priority": 6},
                   {"do": "set_priority", "item": 2, "priority": 1}, {"do": "list"}])
    assert answers[-1] == answers[1]


@refused_changes_nothing.case("journal", "start")
def refused_commands_leave_the_journal(run):
    journal = {"do": "journal", "item": 1}
    start = {"do": "start", "item": 1}
    answers = run([CREATE, start, journal, start, {**journal, "first": 0}, {"do": "journal", "item": 2}, journal])
    assert answers[-1] == answers[2]


@refused_changes_nothing.case("edit", "add_label", "remove_label")
def refused_changes_of_title_and_labels_leave_the_item(run):
    show = {"do": "show", "item": 1}
    journal = {"do": "journal", "item": 1}
    refused = [{"do": "edit", "item": 1, "title": " "}, {"do": "add_label", "item": 1, "label": "abcdefghijklm"},
               {"do": "remove_label", "item": 1, "label": " "}, {"do": "edit", "item": 2, "title": "Oil"},
               {"do": "add_label", "item": 2, "label": "a"}, {"do": "remove_label", "item": 2, "label": "door"}]
    answers = run([CREATE, {"do": "add_label", "item": 1, "label": "door"}, show, journal, *refused, show, journal])
    assert answers[-2:] == answers[2:4]


@refused_changes_nothing.case("add_user", "assign")
def refused_user_commands_leave_users_and_items(run):
    ann = {"do": "add_user", "user": "ann"}
    assign = {"do": "assign", "item": 1, "user": "ann"}
    show = {"do": "show", "item": 1}
    journal = {"do": "journal", "item": 1}
    refused = [ann, {**ann, "user": "abcdefghijklm"}, {**assign, "user": "bob"}, {**assign, "item": 2}]
    answers = run([CREATE, ann, assign, show, journal, *refused, show, journal, {**assign, "user": "abcdefghijklm"}])
    assert answers[-3:-1] == answers[3:5]
    assert answers[-1] == {"ok": False, "error": "unknown_user"}


@refused_changes_nothing.case("block", "unblock")
def refused_changes_of_blockers_leave_the_items(run):
    look = [{"do": "show", "item": 1}, {"do": "show", "item": 2}, {"do": "journal", "item": 1},
            {"do": "journal", "item": 2}]
    block = {"do": "block", "item": 2, "blocker": 1}
    refused = [{**block, "item": 1, "by": 2}, {**block, "blocker": 3}, {**block, "item": 3},
               {"do": "unblock", "item": 2, "blocker": 3}, {"do": "unblock", "item": 3, "blocker": 1}]
    answers = run([CREATE, CREATE, block, *look, *refused, *look])
    assert not any(answer["ok"] for answer in answers[-9:-4])
    assert answers[-4:] == answers[3:7]


error_order = standing(
    "error_order",
    "When several errors apply to one command, the answer is the one that comes first in this order: "
    "`unknown_command`, `not_allowed`, `bad_value`, `unknown_item`, `unknown_user`, `unknown_sprint`, `exists`, `archived`, `wrong_state`, `cycle`, `blocked`, `open_parts`, `too_much_work`, `sprint_full`. A later "
    "requirement that adds an error says where it stands in this order.",
)


@error_order.case("close")
def close_of_a_missing_item_is_unknown_item(run):
    answers = run([CREATE, {"do": "close", "item": 1}, {"do": "close", "item": 2}])
    assert answers[-1] == {"ok": False, "error": "unknown_item"}


@error_order.case("reopen")
def reopen_of_a_missing_item_is_unknown_item(run):
    assert run([CREATE, {"do": "reopen", "item": 2}])[-1] == {"ok": False, "error": "unknown_item"}


@error_order.case("start")
def start_of_a_missing_item_is_unknown_item(run):
    answers = run([CREATE, {"do": "start", "item": 1}, {"do": "start", "item": 2}])
    assert answers[-1] == {"ok": False, "error": "unknown_item"}


@error_order.case("set_priority")
def a_bad_priority_comes_before_a_missing_item(run):
    answer = run([{"do": "set_priority", "item": 1, "priority": 0}])[-1]
    assert answer == {"ok": False, "error": "bad_value"}


@error_order.case("journal")
def a_bad_first_comes_before_a_missing_item(run):
    answer = run([{"do": "journal", "item": 1, "first": 0}])[-1]
    assert answer == {"ok": False, "error": "bad_value"}


@error_order.case("edit", "add_label", "remove_label")
def a_bad_title_or_label_comes_before_a_missing_item(run):
    asks = [{"do": "edit", "item": 1, "title": " "}, {"do": "add_label", "item": 1, "label": " "},
            {"do": "add_label", "item": 1, "label": "abcdefghijklm"}, {"do": "remove_label", "item": 1, "label": ""}]
    assert run(asks) == [{"ok": False, "error": "bad_value"}] * 4


@error_order.case("assign")
def a_missing_item_comes_before_a_missing_user(run):
    answer = run([{"do": "assign", "item": 1, "user": "bob"}])[-1]
    assert answer == {"ok": False, "error": "unknown_item"}


@error_order.case("block")
def block_errors_come_in_order(run):
    block = {"do": "block", "item": 1, "blocker": 1}
    close = {"do": "close", "item": 1}
    answers = run([CREATE, block, close, block, {**block, "blocker": 2}])
    assert [answers[1]["error"], answers[3]["error"], answers[4]["error"]] == ["cycle", "wrong_state", "unknown_item"]


@error_order.case("unblock")
def unblock_of_missing_items_is_unknown_item(run):
    assert run([{"do": "unblock", "item": 1, "blocker": 1}]) == [{"ok": False, "error": "unknown_item"}]


@error_order.case("create")
def a_bad_title_comes_before_a_missing_parent(run):
    asks = [{"do": "create", "title": " ", "parent": 7}, {**CREATE, "parent": 7}]
    assert [answer["error"] for answer in run(asks)] == ["bad_value", "unknown_item"]


@error_order.case("set_parent")
def a_missing_item_or_parent_is_unknown_item(run):
    part = {"do": "set_parent", "item": 1, "parent": 2}
    answers = run([CREATE, part, {**part, "item": 2, "parent": 2}])
    assert [answer["error"] for answer in answers[1:]] == ["unknown_item"] * 2


@error_order.case("close")
def blocked_comes_before_open_parts(run):
    close = {"do": "close", "item": 1}
    commands = [{"do": "block", "item": 1, "blocker": 2}, {"do": "set_parent", "item": 3, "parent": 1}, close,
                {"do": "unblock", "item": 1, "blocker": 2}, close]
    answers = run([CREATE, CREATE, CREATE, *commands])
    assert [answers[5]["error"], answers[7]["error"]] == ["blocked", "open_parts"]


error_order.exempt_command("add_user", "only bad_value or exists can apply, and no name is refused with both")
error_order.exempt_command("show", "only unknown_item can apply to it")
error_order.exempt_command("list", "only bad_value can apply to it")


own_names = standing(
    "own_names",
    "Whenever a command adds something under a name of its own (a title is not such a name), white space around "
    "the name is dropped, and a name that is then empty or longer than 12 characters is refused with `bad_value`. "
    "The name without the surrounding white space is the one kept. A label is such a name; it is kept in lower "
    "case (see `label_form`), and its length is that of the form kept.",
)


@own_names.case("add_label")
def an_added_label_has_at_most_12_characters(run):
    asks = [{"do": "add_label", "item": 1, "label": label} for label in ("  ABCDEFGHIJKL  ", "abcdefghijklm")]
    answers = run([CREATE, *asks, {"do": "show", "item": 1}])
    assert answers[1:3] == [{"ok": True}, {"ok": False, "error": "bad_value"}]
    assert answers[3]["labels"] == ["abcdefghijkl"]


@own_names.case("add_user")
def a_user_name_is_trimmed_and_has_at_most_12_characters(run):
    asks = [{"do": "add_user", "user": name} for name in ("  Abcdefghijkl  ", "abcdefghijklm", "", " \t\n")]
    assign = {"do": "assign", "item": 1, "user": "Abcdefghijkl"}
    answers = run([CREATE, *asks, assign, {"do": "show", "item": 1}])
    assert answers[1:5] == [{"ok": True}, *[{"ok": False, "error": "bad_value"}] * 3]
    assert answers[-1]["assignee"] == "Abcdefghijkl"


own_names.exempt_command("block", "it adds no name, only the number of an item")
own_names.exempt_command("unblock", "it adds nothing")
own_names.exempt_command("assign", "it adds nothing, it names a user that exists")
own_names.exempt_command("edit", "it changes a title, which is not a name")
own_names.exempt_command("remove_label", "it adds nothing, so a long label is accepted and changes nothing")
own_names.exempt_command("create", "it adds an item under a title, which is not a name")
own_names.exempt_command("show", "it adds nothing")
own_names.exempt_command("start", "it adds nothing")
own_names.exempt_command("close", "it adds nothing")
own_names.exempt_command("reopen", "it adds nothing")
own_names.exempt_command("list", "it adds nothing")
own_names.exempt_command("set_priority", "it adds nothing")
own_names.exempt_command("journal", "it adds nothing")
own_names.exempt_command("set_parent", "it adds no name, only the number of an item")


command_design = statement(
    "command_design",
    "Design: `main.py` only reads and writes lines; `tracker.py` holds the items, the users and one method per command, "
    "listed in the table `Tracker.commands`. A command that only reads and answers with a list is also entered in "
    "`Tracker.listings` with the name of that list; `first` is then checked (before the method runs) and applied "
    "for it, so the method does not handle it. A method refuses by raising `Refused(code)`, and makes all its checks, "
    "in the order of the errors, before it changes anything. Every list of items in an answer is made by "
    "`item_list`; lists, searches, counts and sums of items are made from `Tracker._present`, which leaves out "
    "the archived ones. Sums of hours and limits on them are made with `hours_of` from `Tracker._with_hours`, which also leaves out the done ones; every percentage is made by `percentage`. A `set_` method changes the field through `Tracker._set`, which answers `before`; whole "
    "numbers are checked by `whole_number`; `trimmed` trims titles and names and refuses empty ones; the user an item is "
    "to hold, or that is searched for, is checked by `Tracker._assignee` (a user that must be there by `Tracker._user`), "
    "and a state that a command carries by `state_of`; a value that must be one of a few words is checked by `one_of`. "
    "`watch` and `unwatch` change `Tracker.watching`, pairs of item number and user. `remove_user` takes the user out "
    "of `users`, `limits`, `watching` and the inbox (`Inbox.forget`) and unassigns their items; the numbers of "
    "archived ones are kept in `Tracker.left_assigned`, and `unarchive` unassigns those. After each command "
    "`Tracker._journaled` hands what `Journal.record` wrote to `Tracker.inbox` (`inbox.py`), which keeps the notices; "
    "only accepted commands reach it, so what it delivers is never taken back. `inbox` leaves out those of archived items. "
    "`Tracker.users` holds the role of each user. Protection is checked only by `Tracker._allows`, before anything "
    "else: a command is restricted unless it is in `READ_ONLY`. That `by` names a user is checked only by "
    "`Tracker._given_by_a_user`, which takes the command back unless it was refused with an error in "
    "`BEFORE_UNKNOWN_USER`. Commands are taken back with `_saved` and `_restore`, which hold all that commands "
    "change, the inbox too; new state is added there. "
    "`Tracker.limits` holds the limit of each user (None for none). No method refuses `too_much_work`: "
    "`Tracker._within_limits` runs every command around `_sparing_archived`, so that all other errors of the "
    "command come first, and takes it back when `Tracker._broken_limit` finds a broken limit: more work than a user limit allows (`Tracker._overloads`), then "
    "more hours than a sprint has room for (`Tracker._overfills`). `Tracker.sprints` holds the capacity of each "
    "sprint, `Tracker.closed_sprints` the names of the closed ones. A sprint that a command names is checked "
    "by `Tracker._open_sprint` (`_open_sprint_or_none` where `null` is allowed), which takes a closed one for "
    "unknown; only `sprint` uses `Tracker._kept_sprint`, which finds closed ones too. Two fields that must differ "
    "are checked by `Tracker._check_distinct`. `not_done` picks the items whose hours "
    "count, and `hours_in` sums those of one sprint. "
    " `list` and `search` pick their items through `Tracker._matching`, with the tests that "
    "`Tracker.conditions` makes; the conditions are checked in the order given to it. Every command reads a label through `label_of`, "
    "and a command that adds a name checks it with `new_name`. "
    "An item that a command names is looked up by `_find` (field `item`) or `_numbered` (any other field). A state "
    "is changed by a command only through `Tracker._move`, which refuses `blocked` and `open_parts`; a blocker is "
    "added only after `Tracker._check_new_blocker`. The parent an item is to hold is checked by `Tracker._parent`, "
    "and `Tracker._upwards` walks from an item to all it is a part of. `bulk` gives the commands named in "
    "`FOR_ONE_ITEM` (a new command with a field `item` that does more than read is added there) through "
    "`Tracker._given_by_a_user`, once for each item, and takes all back when one is refused; it is journaled once, "
    "as a whole, and is not itself guarded against archived items. A `Refused` can carry further fields of the "
    "answer. After every command, `Tracker._carried_out` "
    "lets `Tracker._reopen_incomplete` open done items with parts that are not done, so no method does that itself. No method refuses `archived`: "
    "`Tracker._sparing_archived` runs every command not in `REACHES_ARCHIVED`, and refuses it, taking back what it "
    "did, when `Tracker._numbered` has met an archived item or an archived item has changed; its refusals with an "
    "error in `AFTER_ARCHIVED` become `archived` then (a later error that comes after `archived` is added there). `show` answers with a deep copy of the item. "
    "No method writes the journal: `Tracker._journaled` compares what `show` gives for every item before and after "
    "each command, and `journal.py` keeps the differences, each with the `by` of the command. So a new field, also a derived one, is journaled as soon "
    "as `show` gives it, and `show` must give nothing that is not a field of the item (the journal is kept apart). "
    "`merge` checks everything in `Tracker._check_merge` (it moves several blockers at once, so it does not use "
    "`_check_new_blocker` for each, which would mix up the order of the errors). It looks up every item it is about to "
    "change with `_numbered`, so that `archived` also comes before its `cycle`. It finds parts with `Tracker._parts`, "
    "waiting items with `Tracker._waiting_for`, and whether an item is within another with `Tracker._is_within`.",
)


@command_design.case()
def a_refusal_is_an_answer_and_the_program_goes_on(run):
    answers = run([{"do": "show", "item": 1}, CREATE])
    assert answers == [{"ok": False, "error": "unknown_item"}, {"ok": True, "item": 1}]


@answer_form.case("search")
def search_answers_items(run):
    assert run([{"do": "search"}]) == [{"ok": True, "items": []}]


@refused_changes_nothing.case("search")
def refused_search_changes_nothing(run):
    look = [{"do": "list"}, {"do": "journal", "item": 1}]
    refused = [{"do": "search", "state": "gone"}, {"do": "search", "label": " "}, {"do": "search", "assignee": "bob"},
               {"do": "search", "first": 0}]
    answers = run([CREATE, *look, *refused, *look, {"do": "search", "assignee": "bob"}])
    assert answers[-3:-1] == answers[1:3]
    assert answers[-1] == {"ok": False, "error": "unknown_user"}


@error_order.case("search")
def a_bad_value_comes_before_an_unknown_user(run):
    ask = {"do": "search", "assignee": "bob"}
    asks = [{**ask, "state": "gone"}, {**ask, "label": ""}, {**ask, "first": 0}, ask]
    assert [answer["error"] for answer in run(asks)] == ["bad_value"] * 3 + ["unknown_user"]


own_names.exempt_command("search", "it adds nothing, so a long label is accepted and finds nothing")


def archive(item=1):
    return {"do": "archive", "item": item}


def unarchive(item=1):
    return {"do": "unarchive", "item": item}


@answer_form.case("archive", "unarchive")
def archiving_answers_only_ok(run):
    assert run([CREATE, {"do": "close", "item": 1}, archive(), unarchive()])[2:] == [{"ok": True}] * 2


@refused_changes_nothing.case("archive", "unarchive")
def refused_archiving_leaves_the_item(run):
    look = [{"do": "show", "item": 1}, {"do": "journal", "item": 1}]
    answers = run([CREATE, *look, archive(), unarchive(), archive(2), unarchive(2), *look])
    assert not any(answer["ok"] for answer in answers[3:7])
    assert answers[-2:] == answers[1:3]


@error_order.case("archive", "unarchive")
def archiving_a_missing_item_is_unknown_item(run):
    assert run([archive(), unarchive()]) == [{"ok": False, "error": "unknown_item"}] * 2


@error_order.case("assign", "block", "set_parent", "close")
def archived_stands_before_wrong_state_and_after_unknown(run):
    close = {"do": "close", "item": 1}
    asks = [{"do": "assign", "item": 1, "user": "bob"}, {"do": "block", "item": 1, "blocker": 3},
            {"do": "set_parent", "item": 1, "parent": 3}, {"do": "block", "item": 1, "blocker": 2},
            {"do": "block", "item": 1, "blocker": 1}, {"do": "set_parent", "item": 1, "parent": 1}, close]
    answers = run([CREATE, CREATE, close, archive(), *asks])[4:]
    errors = ["unknown_user", "unknown_item", "unknown_item", *["archived"] * 4]
    assert [answer["error"] for answer in answers] == errors


for name in ("archive", "unarchive"):
    own_names.exempt_command(name, "it adds nothing")


ESTIMATE = {"do": "set_estimate", "item": 1, "hours": 5}
LOAD = {"do": "load", "user": "ann"}


@answer_form.case("set_estimate")
def set_estimate_answers_before(run):
    assert run([CREATE, ESTIMATE])[-1] == {"ok": True, "before": 0}


@answer_form.case("load", "add_user")
def load_answers_hours_count_and_share(run):
    answer = run([{"do": "add_user", "user": "ann"}, LOAD])[-1]
    assert answer == {"ok": True, "hours": 0, "count": 0, "share": 100}


@refused_changes_nothing.case("set_estimate", "load")
def refused_estimates_and_loads_change_nothing(run):
    look = [{"do": "show", "item": 1}, {"do": "journal", "item": 1}]
    refused = [{**ESTIMATE, "hours": -1}, {**ESTIMATE, "item": 2}, LOAD]
    answers = run([CREATE, ESTIMATE, *look, *refused, *look])
    assert not any(answer["ok"] for answer in answers[4:7])
    assert answers[-2:] == answers[2:4]


@error_order.case("set_estimate")
def bad_hours_then_missing_item_then_archived(run):
    build = [CREATE, {"do": "close", "item": 1}, {"do": "archive", "item": 1}]
    asks = [{**ESTIMATE, "item": 2, "hours": -1}, {**ESTIMATE, "item": 2}, {**ESTIMATE, "hours": -1}, ESTIMATE]
    errors = [answer["error"] for answer in run([*build, *asks])[3:]]
    assert errors == ["bad_value", "unknown_item", "bad_value", "archived"]


error_order.exempt_command("load", "only unknown_user can apply to it")
own_names.exempt_command("set_estimate", "it adds nothing")
own_names.exempt_command("load", "it adds nothing")


@refused_changes_nothing.case(*CHANGING)
def commands_of_an_unknown_giver_change_nothing(run):
    look = [SHOW, shown(2), shown(3), JOURNAL, {**JOURNAL, "item": 2}, LIST, search()]
    asks = [by("eve", command) for command in CHANGES]
    answers = after_world(run, [*look, *asks, *look, CREATE, CAL, set_role("cal", "member")])
    assert answers[-3 - len(look):-3] == answers[:len(look)]
    assert answers[-3:] == [{"ok": True, "item": 4}, OK, {"ok": True, "before": "member"}]


@refused_changes_nothing.case("set_role", "protect")
def refused_roles_and_protection_change_nothing(run):
    asks = [set_role("bob", "admin"), by("bob", set_role("bob", "member")), by("bob", protect(False))]
    answers = after_world(run, [by("ann", protect(True)), *[by("ann", asks[0]), *asks[1:]], by("bob", START),
                                by("ann", set_role("bob", "guest"))])
    assert answers[-2:] == [error("not_allowed"), {"ok": True, "before": "guest"}]


@error_order.case(*CHANGING)
def not_allowed_comes_before_every_other_error(run):
    asks = [{"do": "fly"}, {**URGENT, "priority": 0}, {**START, "item": 9}, {**ASSIGN, "user": "eve"}, ANN,
            {"do": "start", "item": 3}, {**CREATE, "title": " "}]
    answers = after_world(run, [by("ann", protect(True)), *asks])[1:]
    assert [answer["error"] for answer in answers] == ["unknown_command", *["not_allowed"] * 6]
    on = by("ann", protect(True))
    assert after_world(run, [on, *CHANGES])[1:] == [error("not_allowed")] * len(CHANGES)


@error_order.case("edit", "add_user", "archive", "set_role")
def an_unknown_giver_keeps_the_place_of_unknown_user(run):
    asks = [{**EDIT, "title": " "}, {**EDIT, "item": 9}, ANN, {**EDIT, "item": 3}, {"do": "archive", "item": 1},
            set_role("eve", "admin")]
    answers = after_world(run, [by("eve", command) for command in asks])
    codes = ["bad_value", "unknown_item", "unknown_user", "unknown_user", "unknown_user", "bad_value"]
    assert [answer["error"] for answer in answers] == codes


@answer_form.case("set_role", "protect")
def roles_and_protection_answers(run):
    assert run([ANN, set_role("ann", "guest"), protect(False)])[1:] == [{"ok": True, "before": "member"}, OK]


for name in ("set_role", "protect"):
    own_names.exempt_command(name, "it adds no name")


@answer_form.case("set_limit")
def set_limit_answers_before(run):
    assert run([ANN, set_limit("ann", 2)])[-1] == {"ok": True, "before": None}


@refused_changes_nothing.case("set_limit")
def refused_limits_keep_the_limit(run):
    asks = [set_limit("ann", -1), set_limit("eve", 1), by("eve", set_limit("ann", 7)), by("bob", set_limit("ann", 7))]
    answers = after_world(run, [set_limit("ann", 3), by("ann", protect(True)), *[by("ann", ask) for ask in asks[:2]],
                                *asks[2:], by("ann", set_limit("ann", None))])
    assert not any(answer["ok"] for answer in answers[2:-1])
    assert answers[-1] == {"ok": True, "before": 3}


@error_order.case("set_limit")
def a_bad_limit_comes_before_an_unknown_user(run):
    asks = [set_limit("eve", -1), set_limit("eve", 1)]
    assert run(asks) == [error("bad_value"), error("unknown_user")]


@error_order.case("start", "assign")
def too_much_work_comes_last(run):
    start_two = {"do": "start", "item": 2}
    close = {"do": "close", "item": 1}
    build = [ANN, CREATE, CREATE, ASSIGN, {**ASSIGN, "item": 2}, block(1, 2), set_limit("ann", 0)]
    asks = [CLOSE, by("eve", start_two), start_two, unblock(1, 2), close, START, close, archive(), ASSIGN]
    answers = run([*build, *asks])[len(build):]
    assert answers[:3] == [error("blocked"), error("unknown_user"), error("too_much_work")]
    assert [answers[5], answers[8]] == [error("wrong_state"), error("archived")]


own_names.exempt_command("set_limit", "it adds no name")


@answer_form.case("merge")
def merge_answers_only_ok(run):
    assert run([CREATE, CREATE, merge(1, 2)])[-1] == OK


@refused_changes_nothing.case("merge")
def a_refused_merge_leaves_the_items(run):
    build = [CREATE, CREATE, CREATE, {"do": "add_label", "item": 1, "label": "door"},
             {"do": "set_parent", "item": 3, "parent": 1}, block(2, 1), ANN]
    look = [SHOW, shown(2), shown(3), JOURNAL, {**JOURNAL, "item": 2}, {**JOURNAL, "item": 3}]
    asks = [merge(1, 2), merge(1, 3), merge(1, 1), merge(1, 9), by("eve", merge(1, 2))]
    answers = run([*build, *look, *asks, *look])[len(build):]
    assert not any(answer["ok"] for answer in answers[6:11])
    assert answers[11:] == answers[:6]


@error_order.case("merge")
def merge_errors_come_in_order(run):
    build = [CREATE, CREATE, CREATE, CREATE, block(2, 1), block(3, 1), {"do": "close", "item": 4}, {"do": "archive", "item": 4}]
    asks = [merge(9, 9), by("eve", merge(1, 9)), by("eve", merge(1, 4)), merge(1, 4), merge(4, 1), merge(1, 2)]
    codes = [answer["error"] for answer in run([*build, *asks])[len(build):]]
    assert codes == ["bad_value", "unknown_item", "unknown_user", "archived", "archived", "cycle"]


own_names.exempt_command("merge", "it adds no new name, only labels that were added before")


@answer_form.case("bulk")
def bulk_answers_ok_or_the_error_of_an_item(run):
    answers = run([CREATE, bulk([1], "set_priority", priority=2), bulk([1, 2], "start")])
    assert answers[1:] == [OK, {"ok": False, "error": "unknown_item", "item": 2}]


@refused_changes_nothing.case("bulk")
def a_refused_bulk_leaves_items_and_journals(run):
    look = [SHOW, shown(2), JOURNAL, {**JOURNAL, "item": 2}]
    asks = [bulk([1, 2, 3], "start"), bulk([1, 1], "close"), bulk([2, 1], "set_priority", priority=9),
            by("eve", bulk([1], "start"))]
    answers = run([CREATE, CREATE, *look, *asks, *look])
    assert not any(answer["ok"] for answer in answers[6:10])
    assert answers[-4:] == answers[2:6]


@error_order.case("bulk")
def bulk_errors_come_in_order(run):
    build = [CREATE, {"do": "close", "item": 1}, {"do": "archive", "item": 1}]
    asks = [by("eve", bulk([9], "create")), by("eve", bulk([9], "start")), by("eve", bulk([1], "start")),
            bulk([1, 9], "start"), bulk([9, 1], "start")]
    answers = run([*build, *asks])[len(build):]
    assert answers == [error("bad_value"), {**error("unknown_item"), "item": 9}, error("unknown_user"),
                       {**error("archived"), "item": 1}, {**error("unknown_item"), "item": 9}]


@own_names.case("bulk", "add_label")
def a_label_added_in_bulk_has_at_most_12_characters(run):
    asks = [bulk([1], "add_label", label=label) for label in ("  ABCDEFGHIJKL  ", "abcdefghijklm")]
    answers = run([CREATE, *asks, SHOW])
    assert answers[1:3] == [OK, {**error("bad_value"), "item": 1}]
    assert answers[3]["labels"] == ["abcdefghijkl"]


@answer_form.case("add_sprint", "plan")
def sprint_changes_answer_only_ok(run):
    assert run([CREATE, add_sprint("may", 4), plan(1), plan(1, None)])[1:] == [OK] * 3


@answer_form.case("sprint")
def sprint_answers_items_hours_and_progress(run):
    assert run([add_sprint("may", 4), sprint()])[-1] == {"ok": True, "items": [], "hours": 0, "progress": 100}


@error_order.case("add_sprint")
def a_bad_sprint_value_comes_before_exists(run):
    answers = run([add_sprint("may", 1), add_sprint("may", -1), add_sprint("may", 2)])
    assert answers[1:] == [error("bad_value"), error("exists")]


@error_order.case("plan")
def unknown_sprint_stands_after_unknown_user_and_before_archived(run):
    build = [CREATE, {"do": "close", "item": 1}, {"do": "archive", "item": 1}]
    asks = [plan(9, "no"), by("eve", plan(1, "no")), plan(1, "no"), plan(1, None)]
    codes = [answer["error"] for answer in run([*build, *asks])[3:]]
    assert codes == ["unknown_item", "unknown_user", "unknown_sprint", "archived"]


@error_order.case("sprint")
def a_bad_first_comes_before_an_unknown_sprint(run):
    asks = [{**sprint("no"), "first": 0}, by("eve", sprint("no")), sprint("no")]
    assert run(asks) == [error("bad_value"), error("unknown_user"), error("unknown_sprint")]


@own_names.case("add_sprint")
def a_sprint_name_is_trimmed_and_has_at_most_12_characters(run):
    asks = [add_sprint(name, 1) for name in ("  Abcdefghijkl  ", "abcdefghijklm", " \t")]
    answers = run([*asks, sprint("Abcdefghijkl")])
    assert answers[:3] == [OK, error("bad_value"), error("bad_value")]
    assert answers[3]["ok"]


own_names.exempt_command("plan", "it adds nothing, it names a sprint that exists")
own_names.exempt_command("sprint", "it adds nothing")


@refused_changes_nothing.case("add_sprint", "plan", "sprint")
def refused_sprint_commands_change_nothing(run):
    look = [{"do": "show", "item": 1}, {"do": "journal", "item": 1}, sprint()]
    refused = [add_sprint("may", 9), add_sprint("june", -1), plan(1, "june"), plan(2), sprint("june")]
    answers = run([CREATE, add_sprint("may", 0), plan(1), *look, *refused, *look, plan(2, None),
                   {"do": "set_estimate", "item": 1, "hours": 1}])
    assert not any(answer["ok"] for answer in answers[6:11])
    assert answers[11:14] == answers[3:6]
    assert answers[-1] == error("sprint_full")


@answer_form.case("close_sprint")
def closing_a_sprint_answers_only_ok(run):
    assert run([add_sprint("may", 4), close_sprint()])[-1] == OK


@error_order.case("close_sprint")
def closing_errors_come_in_order(run):
    build = [add_sprint("may", 9), add_sprint("june", 0), CREATE, {"do": "set_estimate", "item": 1, "hours": 1}, plan(1)]
    asks = [by("eve", close_sprint("no", "no")), by("eve", close_sprint("no")), close_sprint("no"),
            close_sprint("may", "june")]
    codes = [answer["error"] for answer in run([*build, *asks])[len(build):]]
    assert codes == ["bad_value", "unknown_user", "unknown_sprint", "sprint_full"]


@refused_changes_nothing.case("close_sprint")
def a_refused_closing_leaves_the_sprint_open(run):
    build = [add_sprint("may", 9), add_sprint("june", 0), CREATE, {"do": "set_estimate", "item": 1, "hours": 1}, plan(1)]
    look = [SHOW, JOURNAL, sprint()]
    asks = [close_sprint("may", "june"), close_sprint("may", "may"), by("eve", close_sprint())]
    answers = run([*build, *look, *asks, *look, plan(1)])[len(build):]
    assert not any(answer["ok"] for answer in answers[3:6])
    assert answers[6:9] == answers[:3]
    assert answers[-1] == OK


own_names.exempt_command("close_sprint", "it adds nothing, it names sprints that exist")


@answer_form.case("watch", "unwatch", "inbox")
def watching_answers(run):
    commands = [ANN, CREATE, watch(), unwatch(), inbox()]
    assert run(commands)[2:] == [OK, OK, {"ok": True, "notices": []}]


@refused_changes_nothing.case("inbox", "watch", "unwatch", "bulk")
def a_refused_command_leaves_watching_and_inbox(run):
    refused = [bulk([1, 9], "unwatch", user="ann"), bulk([2, 9], "watch", user="ann"), by("eve", unwatch(1)),
               by("eve", watch(2)), inbox(first=0)]
    commands = [ANN, CREATE, CREATE, watch(1), *refused, START, {**START, "item": 2}, inbox()]
    answers = run(commands)
    assert not any(answer["ok"] for answer in answers[4:9])
    assert answers[-1]["notices"] == [{"item": 1, "field": "state"}]


@error_order.case("inbox", "watch", "unwatch")
def watching_errors_come_in_order(run):
    asks = [by("eve", inbox("eve", first=0)), by("eve", inbox()), watch(9, "eve"), watch(3, "eve"), unwatch(3)]
    codes = [answer["error"] for answer in after_world(run, asks)]
    assert codes == ["bad_value", "unknown_user", "unknown_item", "unknown_user", "archived"]


own_names.exempt_command("watch", "it adds nothing under a name, it names a user that exists")
own_names.exempt_command("unwatch", "it adds nothing under a name")
own_names.exempt_command("inbox", "it only reads")
