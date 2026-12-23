import pytest

from bank import Bank
from commands import execute

OK = {"ok": True}
ANN = {"do": "open", "account": "ann"}


def deposit(amount, name="ann"):
    return {"do": "deposit", "account": name, "amount": amount}


def batch(*commands):
    return {"do": "batch", "commands": list(commands)}


def refused(code, **more):
    return {"ok": False, "error": code, **more}


def new_bank(*requests):
    bank = Bank()
    for request in requests:
        assert execute(bank, request)["ok"], request
    return bank


def state(bank):
    reads = [{"do": "accounts"}, {"do": "audit"},
             {"do": "history", "account": "ann"},
             {"do": "holds", "account": "ann"}]
    return [execute(bank, read) for read in reads]


def test_runs_in_order_and_answers_each():
    bank = new_bank()
    answer = execute(bank, batch(
        ANN, deposit(100),
        {"do": "transfer", "from": "ann", "to": "bank", "amount": 40},
        {"do": "hold", "account": "ann", "amount": 10},
        {"do": "release", "hold": 1},
        {"do": "history", "account": "ann", "first": 1}))
    assert answer == {"ok": True, "results": [
        OK, {"ok": True, "balance": 100}, {"ok": True, "left": 60},
        {"ok": True, "hold": 1}, OK,
        {"ok": True, "entries": [
            {"number": 1, "kind": "deposit", "amount": 100, "balance": 100,
             "day": 1}]}]}


@pytest.mark.parametrize("last, code", [
    ({"do": "withdraw", "account": "ann", "amount": 1000}, "insufficient"),
    (deposit(0), "bad_amount"),
    ({"do": "open", "account": " "}, "bad_name"),
    ({"do": "nonsense"}, "unknown_command"),
    ("deposit", "unknown_command"),
])
def test_one_refusal_refuses_all_and_changes_nothing(last, code):
    bank = new_bank(ANN, deposit(5))
    before = state(bank)
    answer = execute(bank, batch(
        deposit(10), {"do": "hold", "account": "ann", "amount": 1}, last,
        deposit(1)))
    assert answer == refused(code, at=2)
    assert state(bank) == before
    # No number was used up.
    assert execute(bank, {"do": "hold", "account": "ann", "amount": 1}) == {
        "ok": True, "hold": 1}
    execute(bank, deposit(1))
    history = execute(bank, {"do": "history", "account": "ann"})
    assert history["entries"][-1]["number"] == 2


def test_is_one_command_for_audit_and_undo():
    bank = new_bank(ANN)
    before = state(bank)
    execute(bank, batch(deposit(1), deposit(2)))
    assert execute(bank, {"do": "audit"})["commands"] == ["open", "batch"]
    assert execute(bank, {"do": "undo"}) == OK
    assert state(bank) == before


def test_refusal_after_an_accepted_batch_keeps_that_batch():
    bank = new_bank(batch(ANN, deposit(3)))
    before = state(bank)
    assert execute(bank, batch(deposit(1), ANN)) == refused("exists", at=1)
    assert state(bank) == before


@pytest.mark.parametrize("barred", [batch(), {"do": "undo"}])
def test_batch_and_undo_are_bad_commands(barred):
    bank = new_bank(ANN)
    before = state(bank)
    answer = execute(bank, batch(deposit(1), deposit(0), barred))
    assert answer == refused("bad_command")
    assert state(bank) == before


def test_nothing_to_undo_is_not_reached_inside_a_batch():
    assert execute(Bank(), batch({"do": "undo"})) == refused("bad_command")


@pytest.mark.parametrize("commands", [None, 5, "undo", {}])
def test_commands_that_are_no_list(commands):
    request = {"do": "batch", "commands": commands}
    assert execute(Bank(), request) == refused("bad_command")


@pytest.mark.parametrize("commands", [[], [{"do": "total"}]])
def test_batch_that_changes_nothing_is_still_recorded(commands):
    bank = new_bank(batch(*commands))
    assert execute(bank, {"do": "audit"})["commands"] == ["batch"]
