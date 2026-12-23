import json
import subprocess
import sys

from conftest import ROOT


def test_program_answers_each_line_before_the_next():
    with subprocess.Popen([sys.executable, "main.py"], cwd=ROOT, text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        for number in (1, 2):
            p.stdin.write('{"do": "create", "title": "x"}\n')
            p.stdin.flush()
            assert json.loads(p.stdout.readline()) == {"ok": True,
                                                       "item": number}
        p.stdin.close()


def test_create_show_and_states(run):
    assert run.ok("create", title="  Paint  ") == {"item": 1}
    shown = run.ok("show", item=1)
    assert shown["title"] == "Paint" and shown["state"] == "open"
    assert shown["priority"] == 3 and shown["archived"] is False
    assert run.error("reopen", item=1) == "wrong_state"
    run.ok("start", item=1)
    assert run.error("start", item=1) == "wrong_state"
    run.ok("close", item=1)
    assert run.error("close", item=1) == "wrong_state"
    run.ok("reopen", item=1)


def test_refusals(run):
    assert run.error("fly") == "unknown_command"
    assert run.error("create", title="  ") == "bad_value"
    assert run.error("show", item=9) == "unknown_item"
    assert run.error("edit", item=9, title=" ") == "bad_value"
    assert run.ok("create", title="a") == {"item": 1}


def test_list_order_filter_and_first(run):
    run.make(3)
    assert run.ok("set_priority", item=3, priority=5) == {"before": 3}
    run.ok("start", item=2)
    assert [i["item"] for i in run.ok("list")["items"]] == [3, 1, 2]
    assert [i["item"] for i in run.ok("list", state="doing")["items"]] == [2]
    assert [i["item"] for i in run.ok("list", first=1)["items"]] == [3]
    assert run.error("list", first=0) == "bad_value"
    assert run.error("list", state="x") == "bad_value"
    assert run.error("set_priority", item=9, priority=6) == "bad_value"


def test_journal_newest_first_and_alphabetical(run):
    run.make()
    run.ok("add_user", user="ann")
    run.ok("set_estimate", item=1, hours=2)
    run.ok("close", item=1)
    run.ok("set_estimate", item=1, hours=2)
    entries = run.ok("journal", item=1)["entries"]
    assert [e["field"] for e in entries] == ["state", "estimate"]
    assert entries[0] == {"field": "state", "from": "open", "to": "done",
                          "by": None}
    assert len(run.ok("journal", item=1, first=1)["entries"]) == 1


def test_labels(run):
    run.make()
    run.ok("add_label", item=1, label=" Outside ")
    run.ok("add_label", item=1, label="art")
    assert run.ok("show", item=1)["labels"] == ["art", "outside"]
    assert run.ok("show", item=1, first=1)["labels"] == ["art"]
    assert run.error("add_label", item=1, label="x" * 13) == "bad_value"
    assert run.error("add_label", item=1, label=" ") == "bad_value"
    run.ok("remove_label", item=1, label="OUTSIDE")
    run.ok("remove_label", item=1, label="x" * 13)
    assert run.ok("show", item=1)["labels"] == ["art"]


def test_rename_label_spares_archived(run):
    run.make(2)
    for item in (1, 2):
        run.ok("add_label", item=item, label="a")
    run.ok("add_label", item=1, label="b")
    run.ok("close", item=2)
    run.ok("archive", item=2)
    run.ok("rename_label", label="A", name="b")
    assert run.ok("show", item=1)["labels"] == ["b"]
    assert run.ok("show", item=2)["labels"] == ["a"]
