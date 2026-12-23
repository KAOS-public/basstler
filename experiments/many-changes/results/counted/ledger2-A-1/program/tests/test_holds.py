import pytest

from test_accounts import OK, Bank, balance, bank, command, refused  # noqa: F401
from test_audit import audit, commands
from test_closing import close
from test_fees import set_fee, withdraw
from test_history import entries, entry, history
from test_limits import before, set_limit
from test_transfers import balances, funded, transfer  # noqa: F401


def hold(bank, amount, account="ann"):
    return bank.handle(command("hold", account, amount=amount))


def release(bank, number):
    return bank.handle({"do": "release", "hold": number})


def capture(bank, number):
    return bank.handle({"do": "capture", "hold": number})


def holds(bank, account="ann", **fields):
    return bank.handle(command("holds", account, **fields))


def available(bank, account="ann"):
    return bank.handle(command("available", account))


def held(number):
    return {"ok": True, "hold": number}


def open_holds(*pairs):
    return {"ok": True, "holds": [{"hold": n, "amount": a} for n, a in pairs]}


def free(amount):
    return {"ok": True, "available": amount}


@pytest.fixture
def holding(funded):  # noqa: F811
    """ann has 300, of which 100 are on hold 1."""
    assert hold(funded, 100) == held(1)
    return funded


def test_a_hold_leaves_balance_and_history_alone(holding):
    assert balances(holding) == [300, 0]
    assert history(holding) == entries(entry(1, "deposit", 300, 300))
    assert available(holding) == free(200)


def test_numbers_go_over_all_accounts_and_refused_holds_get_none(holding):
    assert hold(holding, 1, "bob") == refused("insufficient")
    assert hold(holding, 5, "bank") == held(2)
    assert release(holding, 2) == OK
    assert hold(holding, 5) == held(3)


def test_holds_are_listed_highest_number_first(holding):
    hold(holding, 5, "bank")
    hold(holding, 20)
    assert holds(holding) == open_holds((3, 20), (1, 100))
    assert holds(holding, first=1) == open_holds((3, 20))
    assert holds(holding, "bob") == open_holds()


def test_release_frees_the_money(holding):
    assert release(holding, 1) == OK
    assert available(holding) == free(300)
    assert holds(holding) == open_holds()
    assert balances(holding) == [300, 0]


def test_capture_takes_the_money_without_a_fee(holding):
    set_fee(holding, "withdraw", 1000)
    set_fee(holding, "transfer", 1000)
    assert capture(holding, 1) == {"ok": True, "left": 200}
    assert balances(holding) == [200, 0]
    assert history(holding)["entries"][1:] == [entry(2, "capture", -100, 200)]
    assert history(holding, "bank") == entries()
    assert holds(holding) == open_holds()


def test_capture_of_everything_with_other_holds(holding):
    assert hold(holding, 200) == held(2)
    assert capture(holding, 1) == {"ok": True, "left": 0}
    assert capture(holding, 2) == {"ok": True, "left": 0}
    assert balances(holding) == [0, 0]


@pytest.mark.parametrize("take", [withdraw, lambda b, a: transfer(b, amount=a), hold])
def test_money_on_hold_cannot_be_used(holding, take):
    assert take(holding, 201) == refused("insufficient")
    assert take(holding, 200)["ok"] is True


def test_the_fee_cannot_use_money_on_hold(holding):
    set_fee(holding, "withdraw", 1000)
    assert withdraw(holding, 182) == refused("insufficient")
    assert withdraw(holding, 181) == {"ok": True, "balance": 100, "left": 0}


def test_limit_counts_with_holds(holding):
    set_limit(holding, 50)
    assert available(holding) == free(250)
    assert hold(holding, 250) == held(2)
    assert set_limit(holding, 49) == refused("insufficient")
    assert set_limit(holding, 50) == before(50)


@pytest.mark.parametrize("end", [release, capture])
@pytest.mark.parametrize("number", [0, 2, -1, 1.0, True, "1", None, [1], {}])
def test_unknown_hold(holding, end, number):
    assert end(holding, number) == refused("unknown_hold")
    assert holds(holding) == open_holds((1, 100))


@pytest.mark.parametrize("first_end", [release, capture])
@pytest.mark.parametrize("second_end", [release, capture])
def test_an_ended_hold_is_unknown(holding, first_end, second_end):
    assert first_end(holding, 1)["ok"] is True
    assert second_end(holding, 1) == refused("unknown_hold")


def test_account_with_a_hold_cannot_be_closed(bank):  # noqa: F811
    set_limit(bank, 10)
    hold(bank, 10)
    assert close(bank) == refused("not_empty")
    release(bank, 1)
    assert close(bank) == OK
    assert hold(bank, 1) == refused("closed")
    assert holds(bank) == open_holds()
    assert available(bank) == free(0)


def test_frozen_account(holding):
    holding.handle(command("freeze"))
    assert hold(holding, 1) == refused("frozen")
    assert hold(holding, 999) == refused("frozen")
    assert capture(holding, 1) == refused("frozen")
    assert available(holding) == free(0)
    assert holds(holding) == open_holds((1, 100))
    assert release(holding, 1) == OK


def test_capture_from_the_bank():
    new = Bank()
    assert available(new, "bank") == free(None)
    assert hold(new, 10**30, "bank") == held(1)
    assert available(new, "bank") == free(None)
    assert capture(new, 1) == {"ok": True, "left": None}
    assert balance(new, "bank")["balance"] == -(10**30)


@pytest.mark.parametrize("amount", [0, -1, 1.5, True, "5", None])
def test_bad_amount_comes_before_unknown_account(bank, amount):  # noqa: F811
    assert hold(bank, amount, "eve") == refused("bad_amount")
    assert holds(bank, "eve", first=amount) == refused("bad_amount")


@pytest.mark.parametrize("ask", [holds, available, lambda b, a: hold(b, 1, a)])
def test_missing_account(bank, ask):  # noqa: F811
    assert ask(bank, "eve") == refused("unknown_account")


def test_only_the_changing_commands_are_audited(holding):
    release(holding, 1)
    hold(holding, 1)
    capture(holding, 2)
    holds(holding)
    available(holding)
    assert audit(holding) == commands(
        "open", "open", "deposit", "hold", "release", "hold", "capture"
    )
