"""How the program is started and how it answers."""

import json
import subprocess
import sys
import threading
from pathlib import Path

from kit import standing, statement

PROGRAM = Path(__file__).resolve().parent.parent

CREATE = {"do": "create", "title": "Paint the door"}
SHOW = {"do": "show", "item": 1}
START = {"do": "start", "item": 1}
CLOSE = {"do": "close", "item": 1}
REOPEN = {"do": "reopen", "item": 1}
LIST = {"do": "list"}

lines = statement(
    "one_answer_per_line",
    "`python3 main.py` reads one JSON object per line from standard input (UTF-8) and writes one JSON object per line to "
    "standard output, the answer to that command, before it reads the next line. The field `do` names the command. "
    "It ends when its input ends.",
)


@lines.case()
def answers_while_input_is_still_open(run):
    with subprocess.Popen([sys.executable, "main.py"], cwd=PROGRAM, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          encoding="utf-8") as process:
        watchdog = threading.Timer(10, process.kill)
        watchdog.start()
        try:
            for number in (1, 2):
                process.stdin.write(json.dumps(CREATE) + "\n")
                process.stdin.flush()
                assert json.loads(process.stdout.readline()) == {"ok": True, "item": number}
            process.stdin.close()
            assert process.stdout.read() == ""
            assert process.wait() == 0
        finally:
            watchdog.cancel()


memory = statement(
    "kept_in_memory_with_standard_library",
    "The program keeps everything in memory, so each start has no items and numbers begin at 1. It uses only the Python "
    "standard library.",
)


@memory.case()
def a_new_start_is_empty(run):
    run([CREATE])
    assert run([LIST]) == [{"ok": True, "items": []}]


@memory.case()
def runs_without_installed_packages(run):
    done = subprocess.run([sys.executable, "-S", "main.py"], cwd=PROGRAM, input=json.dumps(CREATE) + "\n",
                          capture_output=True, encoding="utf-8", timeout=10)
    assert json.loads(done.stdout) == {"ok": True, "item": 1}


accepted = standing(
    "accepted_answer",
    "An accepted command answers `{\"ok\": true}` plus exactly the fields named for that command, no others.",
)


@accepted.case("create")
def create_answers_the_number(run):
    assert run([CREATE]) == [{"ok": True, "item": 1}]


@accepted.case("show")
def show_answers_the_fields(run):
    assert run([CREATE, SHOW])[-1] == {"ok": True, "item": 1, "title": "Paint the door", "state": "open", "priority": 3, "labels": [], "assignee": None, "blocked_by": [], "parent": None, "archived": False, "estimate": 0}


@accepted.case("close", "reopen")
def state_changes_answer_only_ok(run):
    assert run([CREATE, CLOSE, REOPEN])[1:] == [{"ok": True}, {"ok": True}]


@accepted.case("start")
def start_answers_only_ok(run):
    assert run([CREATE, START])[-1] == {"ok": True}


@accepted.case("list")
def list_answers_the_items(run):
    assert run([LIST]) == [{"ok": True, "items": []}]


@accepted.case("set_priority")
def set_priority_answers_only_ok(run):
    assert run([CREATE, {"do": "set_priority", "item": 1, "priority": 1}])[-1] == {"ok": True}


@accepted.case("journal")
def journal_answers_the_entries(run):
    assert run([CREATE, {"do": "journal", "item": 1}])[-1] == {"ok": True, "entries": []}


refused = standing(
    "refused_changes_nothing",
    "A refused command answers exactly `{\"ok\": false, \"error\": \"<code>\"}` and changes nothing at all, not even the "
    "number the next item gets. Design: a command raises `Refused` before it changes anything.",
)


@refused.case("create")
def refused_create_uses_no_number(run):
    answers = run([{"do": "create", "title": " "}, LIST, CREATE])
    assert answers == [{"ok": False, "error": "bad_value"}, {"ok": True, "items": []}, {"ok": True, "item": 1}]


@refused.case("show")
def refused_show_creates_nothing(run):
    assert run([SHOW, LIST]) == [{"ok": False, "error": "unknown_item"}, {"ok": True, "items": []}]


@refused.case("close")
def refused_close_keeps_the_item(run):
    answers = run([CREATE, CLOSE, SHOW, CLOSE, SHOW])
    assert answers[3] == {"ok": False, "error": "wrong_state"}
    assert answers[4] == answers[2]


@refused.case("reopen")
def refused_reopen_keeps_the_item(run):
    answers = run([CREATE, SHOW, REOPEN, SHOW])
    assert answers[2] == {"ok": False, "error": "wrong_state"}
    assert answers[3] == answers[1]


@refused.case("start")
def refused_start_keeps_the_item(run):
    answers = run([CREATE, CLOSE, SHOW, START, SHOW])
    assert answers[3] == {"ok": False, "error": "wrong_state"}
    assert answers[4] == answers[2]


@refused.case("list")
def refused_list_changes_nothing(run):
    answers = run([CREATE, LIST, {"do": "list", "state": "closed"}, LIST, CREATE])
    assert answers[2] == {"ok": False, "error": "bad_value"}
    assert answers[3] == answers[1]
    assert answers[4] == {"ok": True, "item": 2}

@refused.case("set_priority")
def refused_set_priority_keeps_the_item(run):
    bad = {"do": "set_priority", "item": 1, "priority": 6}
    unknown_number = {"do": "set_priority", "item": 2, "priority": 1}
    answers = run([CREATE, SHOW, bad, unknown_number, SHOW])
    assert [a["error"] for a in answers[2:4]] == ["bad_value", "unknown_item"]
    assert answers[4] == answers[1]


@refused.case("journal")
def refused_journal_changes_nothing(run):
    answers = run([CREATE, START, {"do": "journal", "item": 2}, {"do": "journal", "item": 1}, CREATE])
    assert answers[2] == {"ok": False, "error": "unknown_item"}
    assert len(answers[3]["entries"]) == 1
    assert answers[4] == {"ok": True, "item": 2}


order = standing(
    "error_order",
    "When several errors apply to one command, it answers the one that comes first in this order: `unknown_command`, "
    "`not_allowed`, `bad_value`, `unknown_item`, `unknown_user`, `exists`, `archived`, `wrong_state`, `cycle`, `blocked`, `open_parts`. Later requirements say where a new error stands in the order.",
)


@order.case()
def unknown_command_comes_first(run):
    answers = run([{"do": "destroy", "title": "", "item": 9}])
    assert answers == [{"ok": False, "error": "unknown_command"}]


@order.case("close", "reopen")
def unknown_item_comes_before_wrong_state(run):
    assert run([CLOSE, REOPEN]) == [{"ok": False, "error": "unknown_item"}] * 2


@order.case("start")
def unknown_item_comes_before_wrong_state_on_start(run):
    assert run([START]) == [{"ok": False, "error": "unknown_item"}]


@order.case("set_priority")
def bad_value_comes_before_unknown_item(run):
    assert run([{"do": "set_priority", "item": 9, "priority": 0}]) == [{"ok": False, "error": "bad_value"}]


@order.case("create")
def bad_value_comes_before_an_unknown_parent(run):
    commands = [{**CREATE, "title": " ", "parent": 9}, {**CREATE, "parent": 9}]
    assert [a["error"] for a in run(commands)] == ["bad_value", "unknown_item"]


@order.case("set_parent")
def bad_value_then_unknown_item_then_cycle(run):
    parent = {"do": "set_parent", "item": 9, "parent": 9}
    answers = run([CREATE, {**parent, "parent": "1"}, parent, {**parent, "item": 1}, {**parent, "item": 1, "parent": 1}])
    assert [a["error"] for a in answers[1:]] == ["bad_value", "unknown_item", "unknown_item", "cycle"]


@order.case("close")
def blocked_comes_before_open_parts(run):
    answers = run([CREATE, CREATE, {**CREATE, "parent": 1}, {"do": "block", "item": 1, "blocker": 2}, CLOSE,
                   {"do": "close", "item": 2}, CLOSE])
    assert [answers[4]["error"], answers[6]["error"]] == ["blocked", "open_parts"]


order.exempt_command("show", "only `unknown_item` can apply to it")
order.exempt_command("journal", "only `unknown_item` can apply to it")
order.exempt_command("list", "only `bad_value` can apply to it")

unknown = statement("unknown_command", "Any `do` that names no command is refused with `unknown_command`.")


@unknown.case()
def other_names_are_unknown(run):
    names = ["delete", "Create", "list_items", "execute", ""]
    assert run([{"do": name} for name in names]) == [{"ok": False, "error": "unknown_command"}] * len(names)


@accepted.case("edit", "add_label", "remove_label")
def changes_of_title_and_labels_answer_only_ok(run):
    commands = [{"do": "edit", "item": 1, "title": "Sweep"}, {"do": "add_label", "item": 1, "label": "a"},
                {"do": "remove_label", "item": 1, "label": "a"}]
    assert run([CREATE, *commands])[1:] == [{"ok": True}] * 3


@refused.case("edit", "add_label", "remove_label")
def refused_changes_of_title_and_labels_keep_the_item(run):
    bad = [{"do": "edit", "item": 1, "title": " "}, {"do": "add_label", "item": 1, "label": " "},
           {"do": "remove_label", "item": 1, "label": " "}, {"do": "edit", "item": 2, "title": "x"},
           {"do": "add_label", "item": 2, "label": "x"}, {"do": "remove_label", "item": 2, "label": "x"}]
    answers = run([CREATE, {"do": "add_label", "item": 1, "label": "a"}, SHOW, *bad, SHOW, CREATE])
    assert [a["error"] for a in answers[3:9]] == ["bad_value"] * 3 + ["unknown_item"] * 3
    assert answers[9] == answers[2]
    assert answers[10] == {"ok": True, "item": 2}


@order.case("edit", "add_label", "remove_label")
def bad_value_comes_before_unknown_item_for_title_and_labels(run):
    commands = [{"do": "edit", "item": 9, "title": ""}, {"do": "add_label", "item": 9, "label": ""},
                {"do": "remove_label", "item": 9, "label": ""}]
    assert run(commands) == [{"ok": False, "error": "bad_value"}] * 3


@accepted.case("add_user", "assign")
def user_commands_answer_only_ok(run):
    commands = [{"do": "add_user", "user": "ann"}, {"do": "assign", "item": 1, "user": "ann"},
                {"do": "assign", "item": 1, "user": None}]
    assert run([CREATE, *commands])[1:] == [{"ok": True}] * 3


@refused.case("add_user")
def refused_add_user_keeps_the_users(run):
    add = {"do": "add_user", "user": "ann"}
    answers = run([add, add, {**add, "user": " "}, CREATE, {"do": "assign", "item": 1, "user": "ann"}])
    assert [a["error"] for a in answers[1:3]] == ["exists", "bad_value"]
    assert answers[3:] == [{"ok": True, "item": 1}, {"ok": True}]


@refused.case("assign")
def refused_assign_keeps_the_item(run):
    assign = {"do": "assign", "item": 1, "user": "ann"}
    bad = [{**assign, "user": " "}, {**assign, "item": 2}, {**assign, "user": "bob"}]
    answers = run([CREATE, {"do": "add_user", "user": "ann"}, assign, SHOW, *bad, SHOW,
                   {"do": "journal", "item": 1}, {"do": "add_user", "user": "bob"}])
    assert [a["error"] for a in answers[4:7]] == ["bad_value", "unknown_item", "unknown_user"]
    assert answers[7] == answers[3]
    assert len(answers[8]["entries"]) == 1
    assert answers[9] == {"ok": True}


@order.case("assign")
def bad_value_then_unknown_item_then_unknown_user(run):
    assign = {"do": "assign", "item": 9, "user": "ann"}
    answers = run([{**assign, "user": ""}, assign])
    assert [a["error"] for a in answers] == ["bad_value", "unknown_item"]


order.exempt_command("add_user", "only `bad_value` or `exists` can apply to it, never both: an empty name is never in use")


@accepted.case("block", "unblock")
def blocking_answers_only_ok(run):
    commands = [{"do": "block", "item": 1, "blocker": 2}, {"do": "unblock", "item": 1, "blocker": 2}]
    assert run([CREATE, CREATE, *commands])[2:] == [{"ok": True}] * 2


@refused.case("block", "unblock")
def refused_blocking_keeps_the_items(run):
    block = {"do": "block", "item": 1, "blocker": 2}
    bad = [{**block, "item": 2, "blocker": 1}, {**block, "blocker": 9}, {**block, "do": "unblock", "blocker": 9}]
    looks = [SHOW, {"do": "show", "item": 2}, {"do": "journal", "item": 1}, {"do": "journal", "item": 2}]
    answers = run([CREATE, CREATE, block, *looks, *bad, *looks])
    assert [a["error"] for a in answers[7:10]] == ["cycle", "unknown_item", "unknown_item"]
    assert answers[10:] == answers[3:7]


@order.case("block", "unblock")
def unknown_item_then_wrong_state_then_cycle(run):
    block = {"do": "block", "item": 1, "blocker": 1}
    unknown_blocker = {**block, "blocker": 9}
    answers = run([CREATE, block, CLOSE, unknown_blocker, {**unknown_blocker, "do": "unblock"}, block])
    assert [answers[i]["error"] for i in (1, 3, 4, 5)] == ["cycle", "unknown_item", "unknown_item", "wrong_state"]


@order.case("start", "close")
def wrong_state_comes_before_blocked(run):
    block = {"do": "block", "item": 1, "blocker": 2}
    doing = run([CREATE, CREATE, START, block, START, CLOSE])
    assert [a["error"] for a in doing[-2:]] == ["wrong_state", "blocked"]
    done = run([CREATE, CREATE, {"do": "close", "item": 2}, block, CLOSE, {"do": "reopen", "item": 2}, CLOSE, START])
    assert [a["error"] for a in done[-2:]] == ["wrong_state", "wrong_state"]


@accepted.case("set_parent")
def set_parent_answers_only_ok(run):
    commands = [{"do": "set_parent", "item": 2, "parent": 1}, {"do": "set_parent", "item": 2, "parent": None}]
    assert run([CREATE, CREATE, *commands])[2:] == [{"ok": True}] * 2


@refused.case("set_parent", "create")
def refused_parts_change_nothing(run):
    part = {"do": "set_parent", "item": 2, "parent": 1}
    bad = [{**part, "item": 1, "parent": 2}, {**part, "parent": 9}, {**part, "parent": True},
           {**CREATE, "parent": 9}, {**CREATE, "parent": "1"}]
    looks = [SHOW, {"do": "show", "item": 2}, {"do": "journal", "item": 1}, {"do": "journal", "item": 2}]
    answers = run([CREATE, CREATE, part, {"do": "close", "item": 2}, CLOSE, *looks, *bad, *looks, CREATE])
    assert [a["error"] for a in answers[9:14]] == ["cycle", "unknown_item", "bad_value", "unknown_item", "bad_value"]
    assert answers[14:18] == answers[5:9]
    assert answers[18] == {"ok": True, "item": 3}


@accepted.case("search")
def search_answers_the_items(run):
    assert run([{"do": "search"}]) == [{"ok": True, "items": []}]


@refused.case("search")
def refused_search_changes_nothing(run):
    bad = [{"do": "search", "text": 1}, {"do": "search", "assignee": "ann"}]
    answers = run([CREATE, SHOW, *bad, SHOW, {"do": "add_user", "user": "ann"}, CREATE])
    assert [a["error"] for a in answers[2:4]] == ["bad_value", "unknown_user"]
    assert answers[4] == answers[1]
    assert answers[5:] == [{"ok": True}, {"ok": True, "item": 2}]


@order.case("search")
def bad_value_comes_before_unknown_user(run):
    base = {"do": "search", "assignee": "ann"}
    bad = [{**base, "text": None}, {**base, "label": " "}, {**base, "state": "closed"}]
    assert [a["error"] for a in run([*bad, base])] == ["bad_value"] * 3 + ["unknown_user"]


@accepted.case("archive", "unarchive")
def archiving_answers_only_ok(run):
    commands = [{"do": "archive", "item": 1}, {"do": "unarchive", "item": 1}]
    assert run([CREATE, CLOSE, *commands])[2:] == [{"ok": True}] * 2


@refused.case("archive", "unarchive")
def refused_archiving_keeps_the_item(run):
    answers = run([CREATE, SHOW, {"do": "archive", "item": 1}, {"do": "unarchive", "item": 1}, SHOW])
    assert [a["error"] for a in answers[2:4]] == ["wrong_state"] * 2
    assert answers[4] == answers[1]


@order.case("archive", "unarchive")
def unknown_item_comes_before_wrong_state_when_archiving(run):
    commands = [{"do": "archive", "item": 9}, {"do": "unarchive", "item": 9}]
    assert [a["error"] for a in run(commands)] == ["unknown_item"] * 2


@order.case("start", "close", "reopen", "archive", "block", "unblock", "set_parent", "create", "assign", "edit",
            "set_priority", "add_label", "remove_label")
def archived_comes_after_unknown_and_bad_and_before_the_rest(run):
    def on(do, **fields):
        return {"do": do, "item": 1, **fields}

    # 1 is archived; 2 is open and holds 3, which is done.
    setup = [CREATE, CREATE, {**CREATE, "parent": 2}, {"do": "close", "item": 3}, CLOSE, on("archive")]
    earlier = [on("block", blocker=9), on("unblock", blocker=9), on("set_parent", parent=9), on("assign", user="bob"),
               on("edit", title=" "), on("set_priority", priority=0), on("add_label", label=" "),
               on("remove_label", label=" "), {**CREATE, "title": " ", "parent": 1}]
    later = [on("start"), on("close"), on("archive"), on("set_parent", parent=1), on("block", blocker=1)]
    answers = run([*setup, *earlier, *later])[len(setup):]
    assert [a["error"] for a in answers] == (
        ["unknown_item"] * 3 + ["unknown_user"] + ["bad_value"] * 5 + ["archived"] * len(later))
    # 2 is open and holds 3, archived, which holds 4: the cycle would also open 3, and `archived` comes first.
    cyclic = [CREATE, CREATE, {**CREATE, "parent": 2}, {**CREATE, "parent": 3}, {"do": "close", "item": 4},
              {"do": "close", "item": 3}, {"do": "archive", "item": 3}, {"do": "set_parent", "item": 2, "parent": 4}]
    assert run(cyclic)[-1]["error"] == "archived"


@accepted.case("set_estimate", "load")
def estimate_commands_answer_their_fields(run):
    commands = [{"do": "add_user", "user": "ann"}, {"do": "set_estimate", "item": 1, "hours": 1},
                {"do": "load", "user": "ann"}]
    assert run([CREATE, *commands])[2:] == [{"ok": True}, {"ok": True, "hours": 0, "count": 0}]


@refused.case("set_estimate", "load")
def refused_estimate_commands_change_nothing(run):
    bad = [{"do": "set_estimate", "item": 1, "hours": -1}, {"do": "set_estimate", "item": 2, "hours": 1},
           {"do": "load", "user": "ann"}]
    answers = run([CREATE, SHOW, *bad, SHOW, {"do": "journal", "item": 1}, {"do": "add_user", "user": "ann"}, CREATE])
    assert [a["error"] for a in answers[2:5]] == ["bad_value", "unknown_item", "unknown_user"]
    assert answers[5] == answers[1]
    assert answers[6]["entries"] == []
    assert answers[7:] == [{"ok": True}, {"ok": True, "item": 2}]


@order.case("set_estimate")
def bad_value_then_unknown_item_then_archived_for_estimates(run):
    def estimate(item, hours):
        return {"do": "set_estimate", "item": item, "hours": hours}

    answers = run([CREATE, CLOSE, {"do": "archive", "item": 1}, estimate(9, -1), estimate(1, -1), estimate(9, 1),
                   estimate(1, 1)])
    assert [a["error"] for a in answers[3:]] == ["bad_value", "bad_value", "unknown_item", "archived"]


order.exempt_command("load", "only `bad_value` or `unknown_user` can apply to it, never both: a bad name names nobody")


@accepted.case("set_role", "protect")
def role_and_protection_commands_answer_only_ok(run):
    commands = [{"do": "add_user", "user": "ann"}, {"do": "set_role", "user": "ann", "role": "member"},
                {"do": "protect", "on": False}]
    assert run(commands) == [{"ok": True}] * 3


@refused.case("set_role", "protect")
def refused_role_and_protection_commands_change_nothing(run):
    add = {"do": "add_user", "user": "ann"}
    bad = [{"do": "set_role", "user": "ann", "role": "boss"}, {"do": "protect", "on": "yes"}]
    answers = run([add, *bad, {**CREATE, "by": "ann"}, CREATE])
    assert [a["error"] for a in answers[1:3]] == ["bad_value"] * 2
    assert [a["item"] for a in answers[3:]] == [1, 2]


@order.case("set_role")
def bad_value_comes_before_unknown_user_for_roles(run):
    base = {"do": "set_role", "user": "zed", "role": "guest"}
    assert [a["error"] for a in run([{**base, "role": "x"}, base])] == ["bad_value", "unknown_user"]


order.exempt_command("protect", "only `not_allowed` or `bad_value` can apply to it; `protected_commands_need_a_member` shows their order")
