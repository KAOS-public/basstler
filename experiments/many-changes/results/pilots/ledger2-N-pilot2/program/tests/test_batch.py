import pytest
from helpers import OK, refused


def batch(run, *commands):
    return run("batch", commands=list(commands))


def command(do, **fields):
    return {"do": do, **fields}


DEPOSIT = command("deposit", account="ann", amount=5)
TOO_MUCH = command("withdraw", account="ann", amount=999)


def snapshot(run):
    return [
        run("accounts"),
        run("audit"),
        run("history", account="ann"),
        run("history", account="bob"),
        run("holds", account="ann"),
    ]


def test_answers_with_the_answers_in_order(busy):
    reply = batch(
        busy,
        DEPOSIT,
        command("transfer", **{"from": "ann", "to": "bob", "amount": 10}),
        command("accounts", first=1),
    )
    assert reply == {
        "ok": True,
        "results": [
            {"ok": True, "balance": 205},
            {"ok": True, "left": 195},
            {"ok": True, "accounts": [{"account": "bank", "balance": 0}]},
        ],
    }


@pytest.mark.parametrize(
    "bad, code",
    [
        (TOO_MUCH, "insufficient"),
        (command("nope"), "unknown_command"),
        ({}, "unknown_command"),
        (command("deposit", account="ann", amount=0), "bad_amount"),
        (command("balance", account="eve"), "unknown_account"),
    ],
)
def test_one_refusal_refuses_all_and_changes_nothing(busy, bad, code):
    before = snapshot(busy)
    reply = batch(
        busy,
        DEPOSIT,
        command("hold", account="ann", amount=1),
        command("open", account="eve2"),
        bad,
        DEPOSIT,
    )
    assert reply == {"ok": False, "error": code, "at": 3}
    assert snapshot(busy) == before
    assert busy("hold", account="ann", amount=1) == {"ok": True, "hold": 1}


def test_refusal_at_the_first_position(run):
    assert batch(run, TOO_MUCH) == {
        "ok": False,
        "error": "unknown_account",
        "at": 0,
    }
    assert run("undo") == refused("nothing_to_undo")


def test_history_entries_are_those_of_the_commands(run):
    run("open", account="ann")
    batch(run, DEPOSIT, command("withdraw", account="ann", amount=2))
    entries = run("history", account="ann")["entries"]
    assert [(e["number"], e["kind"]) for e in entries] == [
        (1, "deposit"),
        (2, "withdraw"),
    ]


def test_audited_once_and_undone_at_once(busy):
    before = snapshot(busy)
    batch(busy, DEPOSIT, DEPOSIT)
    assert busy("audit")["commands"][-2:] == ["transfer", "batch"]
    assert busy("undo") == OK
    assert snapshot(busy) == before


def test_an_earlier_batch_survives_undo_and_a_refused_batch(run):
    batch(run, command("open", account="ann"), DEPOSIT)
    before = snapshot(run)
    run("deposit", account="ann", amount=1)
    run("undo")
    assert snapshot(run) == before
    assert batch(run, DEPOSIT, TOO_MUCH)["at"] == 1
    assert snapshot(run) == before


@pytest.mark.parametrize("commands", [[], [command("total")]])
def test_a_batch_that_changes_nothing_is_still_one_command(run, commands):
    assert batch(run, *commands)["ok"]
    assert run("audit")["commands"] == ["batch"]
    assert run("undo") == OK
    assert run("audit")["commands"] == []


@pytest.mark.parametrize("inner", [command("undo"), command("batch", commands=[])])
@pytest.mark.parametrize("earlier", [DEPOSIT, TOO_MUCH, command("nope")])
def test_batch_or_undo_inside_is_bad_command(busy, inner, earlier):
    before = snapshot(busy)
    assert batch(busy, earlier, inner) == refused("bad_command")
    assert snapshot(busy) == before


def test_undo_inside_is_bad_command_with_nothing_to_undo(run):
    assert batch(run, command("undo")) == refused("bad_command")
