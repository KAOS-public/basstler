import pytest

from tests.answers import command, ok, refused


def transfer(source, target, amount):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


def refused_at(code, position):
    return {"ok": False, "error": code, "at": position}


@pytest.fixture
def funded(send):
    send("open", account="ann")
    send("open", account="bob")
    send("deposit", account="ann", amount=100)
    return send


def state(send):
    names = ("ann", "bob", "bank")
    return [send("accounts"), send("audit")] + [
        send(do, account=name) for name in names for do in ("history", "holds", "available")
    ]


def test_answers_the_results_in_order(funded):
    batch = [command("deposit", account="bob", amount=5), transfer("ann", "bob", 30)]
    assert funded("batch", commands=batch) == ok(results=[ok(balance=5), ok(left=70)])
    assert funded("balance", account="bob") == ok(balance=35)


def test_history_entries_are_those_of_the_commands(funded):
    funded("set_fee", kind="transfer", rate=1000)
    funded("batch", commands=[transfer("ann", "bob", 10), command("deposit", account="ann", amount=1)])
    entries = funded("history", account="ann")["entries"]
    assert [(entry["number"], entry["kind"]) for entry in entries] == [
        (1, "deposit"), (2, "transfer"), (4, "fee"), (6, "deposit"),
    ]


def test_empty_batch_is_a_command(send):
    assert send("batch", commands=[]) == ok(results=[])
    assert send("audit") == ok(commands=["batch"])


def test_listed_once_and_undone_at_once(funded):
    before = state(funded)
    funded("batch", commands=[transfer("ann", "bob", 1), command("hold", account="ann", amount=2)])
    assert funded("audit") == ok(commands=["open", "open", "deposit", "batch"])
    assert funded("undo") == ok()
    assert state(funded) == before


def test_audit_inside_does_not_list_the_batch(send):
    batch = [command("open", account="ann"), command("audit")]
    assert send("batch", commands=batch)["results"][1] == ok(commands=[])


@pytest.mark.parametrize("last, code", [
    (command("nope"), "unknown_command"),
    ({}, "unknown_command"),
    (command("open", account=" "), "bad_name"),
    (command("deposit", account="ann", amount=0), "bad_amount"),
    (command("balance", account="eve"), "unknown_account"),
    (transfer("ann", "bank", 1000), "insufficient"),
])
def test_one_refusal_changes_nothing(funded, last, code):
    funded("hold", account="ann", amount=1)
    before = state(funded)
    batch = [
        command("open", account="new"),
        transfer("ann", "bob", 40),
        command("hold", account="ann", amount=2),
        command("release", hold=1),
        command("set_limit", account="ann", limit=9),
        command("set_fee", kind="withdraw", rate=50),
        command("freeze", account="bob"),
        last,
        command("close", account="new"),
    ]
    assert funded("batch", commands=batch) == refused_at(code, 7)
    assert state(funded) == before
    assert funded("balance", account="new") == refused("unknown_account")
    assert funded("set_fee", kind="withdraw", rate=0) == ok(before=0)
    assert funded("set_limit", account="ann", limit=0) == ok(before=0)
    assert funded("hold", account="ann", amount=1) == ok(hold=2)


def test_refusal_of_the_first_command(send):
    assert send("batch", commands=[command("balance", account="eve")]) == refused_at(
        "unknown_account", 0
    )
    assert send("undo") == refused("nothing_to_undo")


def test_money_must_be_there_at_each_turn(funded):
    batch = [transfer("bob", "ann", 1), command("deposit", account="bob", amount=1)]
    assert funded("batch", commands=batch) == refused_at("insufficient", 0)


@pytest.mark.parametrize("forbidden", [command("undo"), command("batch", commands=[])])
@pytest.mark.parametrize("earlier", [
    [], [command("nope")], [command("open", account="new")],
])
def test_bad_command(send, forbidden, earlier):
    assert send("batch", commands=earlier + [forbidden]) == refused("bad_command")
    assert send("audit") == ok(commands=[])
    assert send("balance", account="new") == refused("unknown_account")


def test_undo_after_a_refused_batch(funded):
    funded("batch", commands=[command("nope")])
    assert funded("undo") == ok()
    assert funded("balance", account="ann") == ok(balance=0)


def test_commands_are_answered_as_when_given_alone(funded):
    funded("hold", account="ann", amount=10)
    batch = [
        command("capture", hold=1),
        command("history", account="ann", first=1),
        command("close", account="bob"),
        command("accounts", first=1),
    ]
    results = funded("batch", commands=batch)["results"]
    assert results[0] == ok(left=90)
    assert [entry["kind"] for entry in results[1]["entries"]] == ["deposit"]
    assert results[3] == ok(accounts=[{"account": "bank", "balance": 0}])


@pytest.mark.parametrize("blocker, later, code", [
    ("close", "deposit", "closed"),
    ("freeze", "withdraw", "frozen"),
])
def test_later_commands_see_the_earlier_ones(funded, blocker, later, code):
    batch = [command(blocker, account="bob"), command(later, account="bob", amount=1)]
    assert funded("batch", commands=batch) == refused_at(code, 1)
    assert funded("deposit", account="bob", amount=1) == ok(balance=1)


def test_batch_of_reading_commands_is_listed_and_undone(funded):
    funded("batch", commands=[command("total")])
    assert funded("audit")["commands"][-1] == "batch"
    assert funded("undo") == ok()
    assert funded("audit") == ok(commands=["open", "open", "deposit"])
    assert funded("balance", account="ann") == ok(balance=100)
