import pytest

from helpers import refused

OK = {"ok": True}


def command(do, **fields):
    return {"do": do, **fields}


def on_ann(do, **fields):
    return command(do, account="ann", **fields)


def move(source, target, amount):
    return command("transfer", **{"from": source, "to": target, "amount": amount})


def refused_at(code, position):
    return {**refused(code), "at": position}


@pytest.fixture
def bank(ask):
    """A bank where Ann has 100 and Bob nothing."""
    ask("open", account="ann")
    ask("open", account="bob")
    ask("deposit", account="ann", amount=100)
    return ask


def seen(ask):
    """All that can be read of the bank."""
    return [ask("accounts"), ask("total"), ask("audit")] + [
        ask(do, account=account)
        for account in ("ann", "bob", "cid", "bank")
        for do in ("history", "holds", "available")
    ]


def test_answers_with_the_answers_in_order(bank):
    commands = [on_ann("deposit", amount=5), move("ann", "bob", 105)]
    assert bank("batch", commands=commands) == {
        "ok": True,
        "results": [{"ok": True, "balance": 105}, {"ok": True, "left": 0}],
    }
    assert bank("balance", account="bob") == {"ok": True, "balance": 105}


def test_reads_see_what_came_before_and_take_first(bank):
    commands = [
        on_ann("withdraw", amount=1),
        command("audit"),
        on_ann("history", first=1),
    ]
    results = bank("batch", commands=commands)["results"]
    assert results[1]["commands"] == ["open", "open", "deposit"]
    assert [entry["kind"] for entry in results[2]["entries"]] == ["deposit"]


def test_empty_batch_is_a_command(bank):
    assert bank("batch", commands=[]) == {"ok": True, "results": []}
    assert bank("audit")["commands"][-1] == "batch"


@pytest.mark.parametrize(
    "last, code",
    [
        (on_ann("withdraw", amount=1000), "insufficient"),
        (move("ann", "cid", 0), "bad_amount"),
        (on_ann("open"), "exists"),
        (command("balance", account=" "), "bad_name"),
        (command("nope"), "unknown_command"),
        (command("release", hold=9), "unknown_hold"),
    ],
)
def test_one_refusal_changes_nothing(bank, last, code):
    before = seen(bank)
    commands = [
        command("open", account="cid"),
        on_ann("hold", amount=10),
        move("ann", "cid", 20),
        command("set_fee", kind="transfer", rate=500),
        on_ann("set_limit", limit=7),
        command("freeze", account="bob"),
        last,
    ]
    assert bank("batch", commands=commands) == refused_at(code, 6)
    assert seen(bank) == before
    assert bank("hold", account="ann", amount=1) == {"ok": True, "hold": 1}
    assert bank("transfer", **{"from": "ann", "to": "bob", "amount": 99}) == {
        "ok": True,
        "left": 0,
    }
    assert bank("history", account="bob")["entries"][0]["number"] == 3


def test_the_first_refusal_counts(bank):
    commands = [on_ann("withdraw", amount=101), command("nope")]
    assert bank("batch", commands=commands) == refused_at("insufficient", 0)


@pytest.mark.parametrize("do", ["batch", "undo"])
def test_bad_command_comes_before_everything_in_the_batch(bank, do):
    before = seen(bank)
    commands = [
        on_ann("deposit", amount=1),
        command("nope"),
        command(do, commands=[]),
    ]
    assert bank("batch", commands=commands) == refused("bad_command")
    assert seen(bank) == before


def test_is_listed_and_undone_as_one(bank):
    before = seen(bank)
    bank("batch", commands=[on_ann("deposit", amount=1), move("ann", "bob", 2)])
    assert bank("audit")["commands"] == ["open", "open", "deposit", "batch"]
    entries = bank("history", account="ann")["entries"]
    assert [entry["kind"] for entry in entries] == ["deposit", "deposit", "transfer"]
    assert bank("undo") == OK
    assert seen(bank) == before


def test_a_refusal_keeps_earlier_batches(bank):
    bank("batch", commands=[on_ann("deposit", amount=1)])
    before = seen(bank)
    commands = [on_ann("deposit", amount=1), on_ann("open")]
    assert bank("batch", commands=commands) == refused_at("exists", 1)
    assert seen(bank) == before


def test_undo_runs_the_batch_as_it_was_given(bank):
    commands = [on_ann("deposit", amount=1)]
    bank("batch", commands=commands)
    commands[0]["amount"] = 50
    bank("open", account="cid")
    bank("undo")
    assert bank("balance", account="ann") == {"ok": True, "balance": 101}
