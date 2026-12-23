from kit import standing, statement

line_protocol = statement(
    "line_protocol",
    "The program is started with `python3 main.py`, reads one JSON object per line from standard input and writes one "
    "JSON object per line to standard output, the answer to that command, before it reads the next line. The field `do` "
    "names the command.")


@line_protocol.case()
def one_answer_per_command_in_order(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "nope"}, {"do": "list"}])
    assert [a["ok"] for a in answers] == [True, False, True]


memory_only = statement(
    "memory_only",
    "Everything is kept in memory only: each start of the program has no items. Only the Python standard library is used.")


@memory_only.case()
def a_new_start_is_empty(run):
    run([{"do": "create", "title": "a"}])
    assert run([{"do": "list"}]) == [{"ok": True, "items": []}]


unknown_command = statement(
    "unknown_command",
    "A `do` that names no command is refused with `unknown_command`, whatever other fields it has.")


@unknown_command.case()
def an_unknown_do_is_refused(run):
    assert run([{"do": "destroy", "item": 7, "title": " "}]) == [{"ok": False, "error": "unknown_command"}]


answer_shape = standing(
    "answer_shape",
    "An accepted command answers `{\"ok\": true}` plus exactly the fields named for it. A refused command answers "
    "exactly `{\"ok\": false, \"error\": \"<code>\"}`; the one addition is the field `item` of a `bulk` refused for one of "
    "its items (see `bulk_refused`).")


@answer_shape.case("create")
def create_answers_the_number(run):
    assert run([{"do": "create", "title": "a"}]) == [{"ok": True, "item": 1}]
    assert run([{"do": "create", "title": ""}]) == [{"ok": False, "error": "bad_value"}]


@answer_shape.case("show")
def show_answers_the_item(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "show", "item": 1}])
    assert answers[-1] == {"ok": True, "item": 1, "title": "a", "state": "open", "priority": 3,
                           "labels": [], "assignee": None, "blocked_by": [], "parent": None, "archived": False, "estimate": 0, "sprint": None}


@answer_shape.case("close", "reopen")
def state_changes_answer_only_ok(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "close", "item": 1}, {"do": "reopen", "item": 1}])
    assert answers[1:] == [{"ok": True}, {"ok": True}]


@answer_shape.case("start")
def start_answers_only_ok(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "start", "item": 1}, {"do": "start", "item": 1}])
    assert answers[1:] == [{"ok": True}, {"ok": False, "error": "wrong_state"}]


@answer_shape.case("set_priority")
def set_priority_answers_before(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "set_priority", "item": 1, "priority": 2}])
    assert answers[-1] == {"ok": True, "before": 3}


@answer_shape.case("edit", "add_label", "remove_label")
def title_and_label_changes_answer_only_ok(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "edit", "item": 1, "title": "b"},
                   {"do": "add_label", "item": 1, "label": "c"}, {"do": "remove_label", "item": 1, "label": "c"}])
    assert answers[1:] == [{"ok": True}] * 3


@answer_shape.case("add_user", "assign")
def user_commands_answer_only_ok(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "add_user", "user": "ann"},
                   {"do": "assign", "item": 1, "user": "ann"}, {"do": "add_user", "user": "ann"},
                   {"do": "assign", "item": 1, "user": "bob"}])
    assert answers[1:] == [{"ok": True}, {"ok": True}, {"ok": False, "error": "exists"},
                           {"ok": False, "error": "unknown_user"}]


@answer_shape.case("list")
def list_answers_items(run):
    assert run([{"do": "list"}]) == [{"ok": True, "items": []}]


@answer_shape.case("journal")
def journal_answers_entries(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "journal", "item": 1}])
    assert answers[-1] == {"ok": True, "entries": []}


refused_changes_nothing = standing("refused_changes_nothing", "A refused command changes nothing at all.")


@refused_changes_nothing.case("set_priority")
def refused_set_priority_keeps_the_priority(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "set_priority", "item": 1, "priority": 6},
                   {"do": "show", "item": 1}])
    assert answers[2]["priority"] == 3


@refused_changes_nothing.case("create")
def refused_create_takes_no_number(run):
    answers = run([{"do": "create", "title": "  "}, {"do": "list"}, {"do": "create", "title": "a"}])
    assert answers[1]["items"] == []
    assert answers[2]["item"] == 1


@refused_changes_nothing.case("close", "reopen")
def refused_state_change_keeps_the_state(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "reopen", "item": 1}, {"do": "show", "item": 1},
                   {"do": "close", "item": 1}, {"do": "close", "item": 1}, {"do": "show", "item": 1}])
    assert answers[2]["state"] == "open"
    assert answers[5]["state"] == "done"


@refused_changes_nothing.case("show")
def refused_show_creates_no_item(run):
    assert run([{"do": "show", "item": 1}, {"do": "list"}])[-1]["items"] == []


@refused_changes_nothing.case("start")
def refused_start_keeps_the_state(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "close", "item": 1}, {"do": "start", "item": 1},
                   {"do": "show", "item": 1}])
    assert answers[2]["ok"] is False
    assert answers[3]["state"] == "done"


@refused_changes_nothing.case("list")
def refused_list_keeps_the_items(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "list", "first": 0}, {"do": "list"}])
    assert answers[2]["items"] == [{"item": 1, "title": "a", "state": "open", "priority": 3}]


@refused_changes_nothing.case("journal")
def refused_journal_keeps_the_journal(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "start", "item": 1}, {"do": "journal", "item": 1, "first": 0},
                   {"do": "start", "item": 1}, {"do": "journal", "item": 1}])
    assert answers[-1]["entries"] == [{"field": "state", "from": "open", "to": "doing", "by": None}]


@refused_changes_nothing.case("edit", "add_label", "remove_label")
def refused_title_and_label_changes_keep_the_item(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "add_label", "item": 1, "label": "b"},
                   {"do": "edit", "item": 1, "title": " "}, {"do": "add_label", "item": 1, "label": "c" * 13},
                   {"do": "remove_label", "item": 1, "label": " "}, {"do": "show", "item": 1}])
    assert [a["ok"] for a in answers[2:5]] == [False] * 3
    assert (answers[5]["title"], answers[5]["labels"]) == ("a", ["b"])


@refused_changes_nothing.case("add_user")
def refused_add_user_adds_no_user(run):
    answers = run([{"do": "add_user", "user": "a" * 13}, {"do": "create", "title": "a"},
                   {"do": "assign", "item": 1, "user": "a" * 13}])
    assert answers[-1] == {"ok": False, "error": "unknown_user"}


@refused_changes_nothing.case("assign")
def refused_assign_keeps_the_assignee(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "add_user", "user": "ann"},
                   {"do": "assign", "item": 1, "user": "ann"}, {"do": "assign", "item": 1, "user": "bob"},
                   {"do": "assign", "item": 1}, {"do": "show", "item": 1}])
    assert answers[-1]["assignee"] == "ann"


error_order = standing(
    "error_order",
    "When several errors apply to one command, the answer is the one that comes first in this order: "
    "`unknown_command`, `not_allowed`, `bad_value`, `unknown_item`, `unknown_user`, `unknown_sprint`, `exists`, `archived`, `wrong_state`, `cycle`, `blocked`, `open_parts`, `too_much_work`, `sprint_full`. Later requirements say where a new error stands "
    "in this order. For `bulk` the order holds within its own values and then within each item, as said in "
    "`bulk_refused`: an item earlier in `items` decides before a later one.")


@error_order.case("close", "reopen")
def a_missing_item_is_not_in_a_wrong_state(run):
    answers = run([{"do": "close", "item": 1}, {"do": "reopen", "item": 1}])
    assert [a["error"] for a in answers] == ["unknown_item", "unknown_item"]


@error_order.case("start")
def a_missing_item_is_not_started_in_a_wrong_state(run):
    assert run([{"do": "start", "item": 1}]) == [{"ok": False, "error": "unknown_item"}]


@error_order.case("set_priority")
def a_bad_priority_comes_before_a_missing_item(run):
    assert run([{"do": "set_priority", "item": 1, "priority": 0}]) == [{"ok": False, "error": "bad_value"}]


@error_order.case("journal")
def a_bad_first_comes_before_a_missing_item(run):
    assert run([{"do": "journal", "item": 1, "first": 0}]) == [{"ok": False, "error": "bad_value"}]


@error_order.case("edit", "add_label", "remove_label")
def a_bad_title_or_label_comes_before_a_missing_item(run):
    answers = run([{"do": "edit", "item": 1, "title": " "}, {"do": "add_label", "item": 1, "label": "a" * 13},
                   {"do": "remove_label", "item": 1, "label": ""}])
    assert answers == [{"ok": False, "error": "bad_value"}] * 3


@error_order.case("assign")
def a_bad_user_then_a_missing_item_then_an_unknown_user(run):
    answers = run([{"do": "assign", "item": 1, "user": 1}, {"do": "assign", "item": 1, "user": "bob"}])
    assert [a["error"] for a in answers] == ["bad_value", "unknown_item"]


error_order.exempt_command("add_user", "bad_value and exists cannot both apply: no user has a refused name")
error_order.exempt_command("show", "only unknown_item can apply to it")
error_order.exempt_command("list", "only bad_value can apply to it")


@error_order.case("block")
def a_missing_item_then_wrong_state_then_cycle(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "close", "item": 1}, {"do": "block", "item": 1, "blocker": 9},
                   {"do": "block", "item": 1, "blocker": 1}])
    assert [a["error"] for a in answers[2:]] == ["unknown_item", "wrong_state"]


@error_order.case("start", "close")
def wrong_state_comes_before_blocked(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"}, {"do": "start", "item": 1},
                   {"do": "block", "item": 1, "blocker": 2}, {"do": "start", "item": 1}, {"do": "close", "item": 2},
                   {"do": "close", "item": 1}, {"do": "reopen", "item": 2}, {"do": "close", "item": 1}])
    assert [answers[4]["error"], answers[8]["error"]] == ["wrong_state", "wrong_state"]


error_order.exempt_command("unblock", "only unknown_item can apply to it")

@answer_shape.case("block", "unblock")
def blocking_answers_only_ok(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"}, {"do": "block", "item": 1, "blocker": 2},
                   {"do": "block", "item": 2, "blocker": 1}, {"do": "close", "item": 1},
                   {"do": "unblock", "item": 1, "blocker": 2}])
    assert answers[2:] == [{"ok": True}, {"ok": False, "error": "cycle"}, {"ok": False, "error": "blocked"},
                           {"ok": True}]


@refused_changes_nothing.case("block", "unblock")
def refused_blocking_keeps_the_blockers(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"}, {"do": "block", "item": 1, "blocker": 2},
                   {"do": "block", "item": 2, "blocker": 1}, {"do": "unblock", "item": 1, "blocker": 9},
                   {"do": "show", "item": 1}, {"do": "show", "item": 2}])
    assert [a["ok"] for a in answers[3:5]] == [False, False]
    assert [a["blocked_by"] for a in answers[5:]] == [[2], []]


@answer_shape.case("set_parent")
def set_parent_answers_before(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "set_parent", "item": 1, "parent": None},
                   {"do": "set_parent", "item": 1, "parent": 1}])
    assert answers[1:] == [{"ok": True, "before": None}, {"ok": False, "error": "cycle"}]


@refused_changes_nothing.case("set_parent")
def refused_set_parent_keeps_the_parent(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b", "parent": 1},
                   {"do": "set_parent", "item": 1, "parent": 2}, {"do": "set_parent", "item": 2, "parent": 9},
                   {"do": "set_parent", "item": 2}, {"do": "show", "item": 1}, {"do": "show", "item": 2}])
    assert [a["ok"] for a in answers[2:5]] == [False] * 3
    assert [a["parent"] for a in answers[5:]] == [None, 1]


@error_order.case("create")
def a_bad_value_comes_before_a_missing_parent(run):
    answers = run([{"do": "create", "title": " ", "parent": 9}, {"do": "create", "title": "a", "parent": "9"}])
    assert [a["error"] for a in answers] == ["bad_value", "bad_value"]


@error_order.case("set_parent")
def a_bad_parent_then_a_missing_item_then_a_cycle(run):
    answers = run([{"do": "set_parent", "item": 1, "parent": "1"}, {"do": "set_parent", "item": 1, "parent": 1}])
    assert [a["error"] for a in answers] == ["bad_value", "unknown_item"]


@error_order.case("close")
def wrong_state_and_blocked_come_before_open_parts(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b", "parent": 1},
                   {"do": "create", "title": "c"}, {"do": "block", "item": 1, "blocker": 3}, {"do": "close", "item": 1},
                   {"do": "close", "item": 3}, {"do": "close", "item": 1}])
    assert [answers[4]["error"], answers[6]["error"]] == ["blocked", "open_parts"]


@answer_shape.case("search")
def search_answers_items(run):
    assert run([{"do": "search"}]) == [{"ok": True, "items": []}]


@refused_changes_nothing.case("search")
def refused_search_keeps_the_items(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "search", "assignee": "bob"}, {"do": "list"}])
    assert answers[1]["ok"] is False
    assert answers[2]["items"] == [{"item": 1, "title": "a", "state": "open", "priority": 3}]


@error_order.case("search")
def a_bad_value_comes_before_an_unknown_user(run):
    answers = run([{"do": "search", "assignee": "bob", "state": "closed"},
                   {"do": "search", "assignee": "bob", "first": 0}])
    assert [a["error"] for a in answers] == ["bad_value", "bad_value"]


@answer_shape.case("archive", "unarchive")
def archiving_answers_only_ok(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "close", "item": 1}, {"do": "archive", "item": 1},
                   {"do": "unarchive", "item": 1}, {"do": "unarchive", "item": 1}])
    assert answers[2:] == [{"ok": True}, {"ok": True}, {"ok": False, "error": "wrong_state"}]


@refused_changes_nothing.case("archive", "unarchive")
def refused_archiving_keeps_the_item(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "archive", "item": 1}, {"do": "unarchive", "item": 1},
                   {"do": "show", "item": 1}, {"do": "journal", "item": 1}])
    assert answers[3]["archived"] is False
    assert answers[4]["entries"] == []


@error_order.case("archive", "start", "close", "reopen")
def archived_comes_before_wrong_state(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "close", "item": 1}, {"do": "archive", "item": 1},
                   {"do": "archive", "item": 1}, {"do": "start", "item": 1}, {"do": "close", "item": 1},
                   {"do": "reopen", "item": 1}])
    assert [a["error"] for a in answers[3:]] == ["archived"] * 4


@error_order.case("block", "set_parent", "assign")
def unknown_things_come_before_archived_and_archived_before_the_rest(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "close", "item": 1}, {"do": "archive", "item": 1},
                   {"do": "block", "item": 1, "blocker": 9}, {"do": "assign", "item": 1, "user": "bob"},
                   {"do": "block", "item": 1, "blocker": 1}, {"do": "set_parent", "item": 1, "parent": 1}])
    assert [a["error"] for a in answers[3:]] == ["unknown_item", "unknown_user", "archived", "archived"]


error_order.exempt_command("unarchive", "bad_value cannot apply to it, and only unknown_item comes before wrong_state")


@answer_shape.case("set_estimate", "load")
def estimate_and_load_answers(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "add_user", "user": "ann"},
                   {"do": "set_estimate", "item": 1, "hours": 5}, {"do": "load", "user": "ann"}])
    assert answers[2:] == [{"ok": True, "before": 0}, {"ok": True, "hours": 0, "count": 0, "share": 0}]


@refused_changes_nothing.case("set_estimate", "load")
def refused_estimate_and_load_keep_everything(run):
    answers = run([{"do": "create", "title": "a"}, {"do": "set_estimate", "item": 1, "hours": -1},
                   {"do": "load", "user": "ann"}, {"do": "show", "item": 1}, {"do": "journal", "item": 1},
                   {"do": "add_user", "user": "ann"}])
    assert [a["ok"] for a in answers[1:3]] == [False, False]
    assert (answers[3]["estimate"], answers[4]["entries"], answers[5]) == (0, [], {"ok": True})


@error_order.case("set_estimate")
def bad_hours_then_a_missing_item_then_archived(run):
    answers = run([{"do": "set_estimate", "item": 1, "hours": -1}, {"do": "set_estimate", "item": 1, "hours": 1},
                   {"do": "create", "title": "a"}, {"do": "close", "item": 1}, {"do": "archive", "item": 1},
                   {"do": "set_estimate", "item": 1, "hours": -1}, {"do": "set_estimate", "item": 1, "hours": 1}])
    assert [a.get("error") for a in answers] == ["bad_value", "unknown_item", None, None, None, "bad_value",
                                                 "archived"]


error_order.exempt_command("load", "bad_value and unknown_user cannot both apply: it has only the one value")


@answer_shape.case("set_role", "protect")
def role_and_protection_answers(run):
    answers = run([{"do": "add_user", "user": "ann"}, {"do": "set_role", "user": "ann", "role": "guest"},
                   {"do": "protect", "on": False}])
    assert answers[1:] == [{"ok": True, "before": "member"}, {"ok": True}]


@refused_changes_nothing.case("set_role", "protect")
def refused_role_and_protection_keep_everything(run):
    role = {"do": "set_role", "user": "ann"}
    answers = run([{"do": "add_user", "user": "ann"}, {**role, "role": "boss"}, {"do": "protect", "on": 1},
                   {**role, "role": "guest", "by": "bob"}, {"do": "protect", "on": True, "by": "bob"},
                   {"do": "create", "title": "a"}, {**role, "role": "member"}])
    assert [a["ok"] for a in answers[1:5]] == [False] * 4
    assert answers[-2:] == [{"ok": True, "item": 1}, {"ok": True, "before": "member"}]


@error_order.case("set_role", "protect")
def not_allowed_comes_before_a_bad_value(run):
    answers = run([{"do": "protect", "on": True}, {"do": "set_role", "user": 1, "role": "boss"},
                   {"do": "protect", "on": 1}, {"do": "nope"}])
    assert [a.get("error") for a in answers[1:]] == ["not_allowed", "not_allowed", "unknown_command"]


@error_order.case("set_priority", "set_role", "add_user", "create")
def an_unknown_giver_is_an_unknown_user_in_the_order(run):
    by = {"by": "bob"}
    answers = run([{"do": "add_user", "user": "ann"}, {"do": "set_priority", "item": 1, "priority": 0, **by},
                   {"do": "set_priority", "item": 1, "priority": 1, **by}, {"do": "add_user", "user": "ann", **by},
                   {"do": "set_role", "user": "ann", "role": "boss", **by},
                   {"do": "create", "title": "a", "parent": 9, **by}])
    assert [a["error"] for a in answers[1:]] == ["bad_value", "unknown_item", "unknown_user", "bad_value",
                                                 "unknown_item"]


@answer_shape.case("set_limit")
def set_limit_answers_before(run):
    answers = run([{"do": "add_user", "user": "ann"}, {"do": "set_limit", "user": "ann", "limit": 2}])
    assert answers[-1] == {"ok": True, "before": None}


@refused_changes_nothing.case("set_limit")
def refused_set_limit_keeps_the_limit(run):
    limit = {"do": "set_limit", "user": "ann"}
    answers = run([{"do": "add_user", "user": "ann"}, {**limit, "limit": 2}, {**limit, "limit": -1}, limit,
                   {**limit, "limit": 3}])
    assert [a["ok"] for a in answers[2:4]] == [False, False]
    assert answers[-1]["before"] == 2


@error_order.case("set_limit")
def a_bad_limit_comes_before_an_unknown_user(run):
    answers = run([{"do": "set_limit", "user": "bob", "limit": -1}, {"do": "set_limit", "user": "bob"}])
    assert [a["error"] for a in answers] == ["bad_value", "bad_value"]


@error_order.case("start", "assign")
def every_other_error_comes_before_too_much_work(run):
    start = {"do": "start", "item": 1}
    answers = run([{"do": "add_user", "user": "ann"}, {"do": "create", "title": "a"}, {"do": "create", "title": "b"},
                   {"do": "assign", "item": 1, "user": "ann"}, {"do": "set_limit", "user": "ann", "limit": 0},
                   {"do": "block", "item": 1, "blocker": 2}, {"do": "close", "item": 1}, {**start, "by": "bob"},
                   {"do": "unblock", "item": 1, "blocker": 2}, {**start, "by": "bob"}, start])
    assert [answers[i]["error"] for i in (6, 7, 9, 10)] == ["blocked", "unknown_user", "unknown_user", "too_much_work"]


@answer_shape.case("merge")
def merge_answers_only_ok(run):
    merge = {"do": "merge", "item": 1, "into": 2}
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"}, merge, merge])
    assert answers[2:] == [{"ok": True}, {"ok": False, "error": "wrong_state"}]


@refused_changes_nothing.case("merge")
def refused_merge_keeps_everything(run):
    # 2 waits for 1, so merging them is a cycle; 3 is a part of 1
    look = [{"do": "show", "item": number} for number in (1, 2, 3)]
    given = [{"do": "create", "title": "a"}, {"do": "create", "title": "b"},
             {"do": "create", "title": "c", "parent": 1}, {"do": "add_label", "item": 1, "label": "d"},
             {"do": "block", "item": 2, "blocker": 1}]
    answers = run([*given, *look, {"do": "merge", "item": 1, "into": 2}, *look])
    assert answers[-4] == {"ok": False, "error": "cycle"}
    assert answers[-3:] == answers[-7:-4]


@error_order.case("merge")
def the_errors_of_a_merge_in_order(run):
    def merge(item, into):
        return {"do": "merge", "item": item, "into": into}

    # 2 waits for the done 1
    answers = run([{"do": "create", "title": "a"}, {"do": "create", "title": "b"},
                   {"do": "block", "item": 2, "blocker": 1}, {"do": "close", "item": 1}, merge(9, 9), merge(1, 9),
                   merge(1, 2), {"do": "archive", "item": 1}, merge(1, 2)])
    assert [a.get("error") for a in answers if not a["ok"]] == ["bad_value", "unknown_item", "wrong_state", "archived"]



def bulk(items, name, **fields):
    return {"do": "bulk", "items": items, "change": {"do": name, **fields}}


@answer_shape.case("bulk")
def bulk_answers_only_ok_or_names_the_item(run):
    answers = run([{"do": "create", "title": "a"}, bulk([1], "set_priority", priority=1), bulk([1, 2], "close")])
    assert answers[1:] == [{"ok": True}, {"ok": False, "error": "unknown_item", "item": 2}]


@refused_changes_nothing.case("bulk")
def refused_bulk_keeps_everything(run):
    # the part 2 is reopened by the first item, which opens 1 too; 3 is refused
    given = [{"do": "create", "title": "a"}, {"do": "create", "title": "b", "parent": 1},
             {"do": "create", "title": "c"}, {"do": "close", "item": 2}, {"do": "close", "item": 1}]
    look = [{"do": "show", "item": 1}, {"do": "show", "item": 2}, {"do": "journal", "item": 1}]
    answers = run([*given, *look, bulk([2, 3], "reopen"), *look])
    assert answers[-4] == {"ok": False, "error": "wrong_state", "item": 3}
    assert answers[-3:] == answers[-7:-4]


@error_order.case("bulk")
def not_allowed_and_bad_values_of_bulk_come_first(run):
    answers = run([bulk([9], "nope"), {**bulk([9], "close"), "by": 1}, {"do": "protect", "on": True}, bulk([9], "nope")])
    assert [(a.get("error"), a.get("item")) for a in answers] == [
        ("bad_value", None), ("bad_value", None), (None, None), ("not_allowed", None)]
