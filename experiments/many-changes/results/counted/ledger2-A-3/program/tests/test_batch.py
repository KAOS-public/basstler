import pytest

from bank import Bank
from commands import answer
from test_undo import (
    SCRIPT,
    after,
    everything_seen,
    new_run,
    next_numbers_and_settings,
    ok,
    refused,
)


def part(do, **fields):
    return {"do": do, **fields}


def deposit(amount, name="ann"):
    return part("deposit", account=name, amount=amount)


@pytest.fixture
def run():
    run = new_run()
    run("open", account="ann")
    run("open", account="bob")
    return run


def batch(run, *commands):
    return run("batch", commands=list(commands))


def refused_at(code, at):
    return {**refused(code), "at": at}


def test_answers_with_the_answers_of_its_commands_in_order(run):
    reply = batch(
        run,
        deposit(100),
        part("transfer", amount=30, to="bob", **{"from": "ann"}),
        part("balance", account="bob"),
    )
    assert reply == ok(results=[ok(balance=100), ok(left=70), ok(balance=30)])


def test_an_empty_batch(run):
    assert batch(run) == ok(results=[])
    assert run("audit") == ok(commands=["open", "open", "batch"])


def test_history_has_the_entries_of_the_commands(run):
    run("set_fee", kind="withdraw", rate=1000)
    batch(run, deposit(100), part("withdraw", account="ann", amount=50))
    entries = run("history", account="ann")["entries"]
    assert [entry["kind"] for entry in entries] == ["deposit", "withdraw", "fee"]


@pytest.mark.parametrize(
    "bad, code",
    [
        (part("withdraw", account="ann", amount=101), "insufficient"),
        (deposit(0), "bad_amount"),
        (deposit(1, "zed"), "unknown_account"),
        (part("nothing"), "unknown_command"),
        (part(["undo"]), "unknown_command"),
        (part("release", hold=9), "unknown_hold"),
    ],
)
def test_a_refused_command_refuses_the_whole_batch(bad, code):
    run = after(SCRIPT)
    never = after(SCRIPT)
    spent = part("withdraw", account="bank", amount=1)
    first = [deposit(1), part("hold", account="ann", amount=1), spent]
    if code == "insufficient":
        bad = {**bad, "amount": 10_000}
    assert batch(run, *first, bad, deposit(1)) == refused_at(code, len(first))
    assert everything_seen(run) == everything_seen(never)
    assert next_numbers_and_settings(run) == next_numbers_and_settings(never)


def test_a_later_command_sees_what_an_earlier_one_did(run):
    spend = part("withdraw", account="ann", amount=5)
    assert batch(run, spend, deposit(5)) == refused_at("insufficient", 0)
    assert batch(run, deposit(5), spend)["ok"]


@pytest.mark.parametrize("inner", [part("undo"), part("batch", commands=[])])
def test_batch_and_undo_are_not_allowed_inside(run, inner):
    # Refused as a whole, even if an earlier command would be refused itself.
    assert batch(run, deposit(0), inner) == refused("bad_command")
    assert batch(run, deposit(5), inner) == refused("bad_command")
    assert run("balance", account="ann") == ok(balance=0)
    assert run("audit") == ok(commands=["open", "open"])


def test_bad_command_without_anything_to_undo():
    assert batch(new_run(), part("undo")) == refused("bad_command")


def test_one_undo_takes_all_of_it_back(run):
    batch(run, deposit(5), deposit(7))
    assert run("audit") == ok(commands=["open", "open", "batch"])
    assert run("undo") == ok()
    assert run("balance", account="ann") == ok(balance=0)
    assert run("history", account="ann") == ok(entries=[])


def test_changing_the_given_commands_later_does_not_change_the_past():
    bank = Bank()
    inner = part("open", account="ann")
    answer(bank, part("batch", commands=[inner]))
    inner["account"] = "eve"
    answer(bank, part("open", account="bob"))
    answer(bank, part("undo"))
    assert bank.names() == ["bank", "ann"]
