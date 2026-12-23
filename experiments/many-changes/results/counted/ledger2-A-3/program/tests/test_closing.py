import pytest

from bank import Bank
from commands import HANDLERS, answer, only_reads


def ok(**fields):
    return {"ok": True, **fields}


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def run():
    bank = Bank()
    run = lambda do, **fields: answer(bank, {"do": do, **fields})
    run("open", account="ann")
    run("open", account="bob")
    return run


@pytest.fixture
def closed(run):
    """`ann` has had money, has paid it all out again and is closed."""
    run("deposit", account="ann", amount=10)
    run("withdraw", account="ann", amount=10)
    assert run("close", account="ann") == ok()
    return run


def transfer(run, source, target, amount=1):
    return run("transfer", amount=amount, to=target, **{"from": source})


def test_closed_account_still_answers_balance_and_history(closed):
    assert closed("balance", account="ann") == ok(balance=0)
    entries = closed("history", account="ann")["entries"]
    assert [entry["amount"] for entry in entries] == [10, -10]


# A new command that changes something and names an account needs its fields here.
NAMING = {
    "close": [{"account": "ann"}],
    "rename": [{"account": "ann", "name": "anna"}],
    "deposit": [{"account": "ann", "amount": 1}],
    "withdraw": [{"account": "ann", "amount": 1}],
    "transfer": [
        {"from": "ann", "to": "bob", "amount": 1},
        {"from": "bob", "to": "ann", "amount": 1},
    ],
    "split": [
        {"from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 1},
        {"from": "bob", "to": [{"account": "ann", "weight": 1}], "amount": 1},
    ],
    "set_owner": [{"account": "ann", "owner": "Ann Lee"}],
    "freeze": [{"account": "ann"}],
    "unfreeze": [{"account": "ann"}],
    "set_limit": [{"account": "ann", "limit": 1}],
    "set_minimum": [{"account": "ann", "amount": 0}],
    "hold": [{"account": "ann", "amount": 1}],
    "set_daily_limit": [{"account": "ann", "amount": 1}],
    "schedule": [
        {"from": "ann", "to": "bob", "amount": 1, "day": 2},
        {"from": "bob", "to": "ann", "amount": 1, "day": 2},
    ],
}
# A closed account has no holds or payments; the others here name nothing.
NAMING_NONE = {"set_fee", "interest", "release", "capture", "next_day", "undo"}
NAMING_NONE |= {"cancel_payment"}
OPENING = {"open"}  # answers `exists`, which precedes `closed`
NAMING_INSIDE = {"batch"}  # names accounts only in the commands it holds


def test_every_changing_command_is_covered():
    changing = {do for do, handler in HANDLERS.items() if not only_reads(handler)}
    assert changing == NAMING.keys() | NAMING_NONE | OPENING | NAMING_INSIDE


@pytest.mark.parametrize(
    "do, fields", [(do, fields) for do, cases in NAMING.items() for fields in cases]
)
def test_commands_naming_a_closed_account_are_refused(closed, do, fields):
    before = closed("audit")
    assert closed(do, **fields) == refused("closed")
    assert closed("audit") == before
    assert closed("balance", account="ann") == ok(balance=0)
    assert closed("balance", account="bob") == ok(balance=0)


def test_a_batch_naming_a_closed_account_is_refused(closed):
    commands = [{"do": "deposit", "account": "ann", "amount": 1}]
    assert closed("batch", commands=commands) == {**refused("closed"), "at": 0}


def test_name_stays_taken(closed):
    assert closed("open", account=" ann ") == refused("exists")


def test_closed_account_leaves_the_list(closed):
    names = [item["account"] for item in closed("accounts")["accounts"]]
    assert names == ["bank", "bob"]
    assert closed("total") == ok(total=0)


def test_closing_is_audited(closed):
    assert closed("audit")["commands"][-1] == "close"


@pytest.mark.parametrize("name", ["eve", " ann "])
def test_closing_an_unknown_account(run, name):
    assert run("close", account=name) == refused("unknown_account")


def test_bank_cannot_be_closed_even_when_frozen_or_not_empty(run):
    assert run("close", account="bank") == refused("reserved")
    run("deposit", account="bank", amount=1)
    run("freeze", account="bank")
    assert run("close", account="bank") == refused("reserved")


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
def test_balance_must_be_zero(run, do):
    run("set_limit", account="ann", limit=5)
    run(do, account="ann", amount=1)
    assert run("close", account="ann") == refused("not_empty")
    assert run("deposit", account="ann", amount=1)["ok"]


def test_frozen_comes_before_not_empty(run):
    run("deposit", account="ann", amount=1)
    run("freeze", account="ann")
    assert run("close", account="ann") == refused("frozen")


def test_frozen_account_cannot_be_closed(run):
    run("freeze", account="ann")
    assert run("close", account="ann") == refused("frozen")
    run("unfreeze", account="ann")
    assert run("close", account="ann") == ok()


def test_order_of_errors_around_closed(closed):
    closed("freeze", account="bob")
    assert transfer(closed, "ann", "eve") == refused("unknown_account")
    assert transfer(closed, "ann", "ann") == refused("same_account")
    assert transfer(closed, "ann", "bob") == refused("closed")
    assert transfer(closed, "bob", "ann") == refused("closed")
    assert closed("deposit", account="ann", amount=0) == refused("bad_amount")


@pytest.mark.parametrize("kind", ["withdraw", "transfer"])
def test_closed_comes_before_a_frozen_bank(closed, kind):
    closed("set_fee", kind=kind, rate=1)
    closed("freeze", account="bank")
    if kind == "withdraw":
        assert closed("withdraw", account="ann", amount=1) == refused("closed")
    else:
        assert transfer(closed, "ann", "bob") == refused("closed")
