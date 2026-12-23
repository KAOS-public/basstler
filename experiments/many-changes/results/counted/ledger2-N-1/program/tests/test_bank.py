import pytest


def run(bank, do, account="ann", **fields):
    return bank.handle({"do": do, "account": account, **fields})


def accepted(**fields):
    return {"ok": True, **fields}


def refused(error):
    return {"ok": False, "error": error}


def test_open_starts_at_zero(bank):
    assert run(bank, "open", "bob") == accepted()
    assert run(bank, "balance", "bob") == accepted(balance=0)


def test_deposit_and_withdraw_answer_new_balance(bank):
    assert run(bank, "deposit", amount=500) == accepted(balance=600)
    assert run(bank, "withdraw", amount=200) == accepted(balance=400, left=400)
    assert run(bank, "balance") == accepted(balance=400)


def test_whole_balance_can_be_withdrawn_but_no_more(bank):
    assert run(bank, "withdraw", amount=101) == refused("insufficient")
    assert run(bank, "withdraw", amount=100) == accepted(balance=0, left=0)


def test_open_twice_is_refused_and_keeps_money(bank):
    assert run(bank, "open") == refused("exists")
    assert run(bank, "balance") == accepted(balance=100)


@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_bad_new_name(bank, name):
    assert run(bank, "open", name) == refused("bad_name")


def test_blanks_are_dropped_before_the_length_check(bank):
    name = "a" * 12
    assert run(bank, "open", f"  {name}  ") == accepted()
    assert run(bank, "balance", name) == accepted(balance=0)
    assert run(bank, "open", " ann ") == refused("exists")


@pytest.mark.parametrize("name", ["bob", "", "a" * 13, " ann "])
@pytest.mark.parametrize("do", ["deposit", "withdraw", "balance"])
def test_lookup_of_missing_account(bank, do, name):
    assert run(bank, do, name, amount=1) == refused("unknown_account")


@pytest.mark.parametrize("amount", [0, -1, 1.5, 5.0, True, False, "5", None])
@pytest.mark.parametrize("do", ["deposit", "withdraw"])
def test_bad_amount_wins_over_unknown_account(bank, do, amount):
    assert run(bank, do, amount=amount) == refused("bad_amount")
    assert run(bank, do, "bob", amount=amount) == refused("bad_amount")
    assert run(bank, "balance") == accepted(balance=100)


@pytest.mark.parametrize("do", ["shut", "", "Open", 5, None, ["open"], {}])
def test_unknown_command_wins_over_everything(bank, do):
    assert run(bank, do, "", amount=0) == refused("unknown_command")


def transfer(bank, source="ann", target="bob", amount=1):
    command = {"do": "transfer", "from": source, "to": target, "amount": amount}
    return bank.handle(command)


def balances(bank):
    return [run(bank, "balance", name)["balance"] for name in ("ann", "bob")]


def test_transfer_moves_money_and_answers_what_is_left(two_accounts):
    assert transfer(two_accounts, amount=30) == accepted(left=70)
    assert balances(two_accounts) == [70, 30]
    assert transfer(two_accounts, amount=70) == accepted(left=0)
    assert balances(two_accounts) == [0, 100]


def test_transfer_of_more_than_the_balance_changes_nothing(two_accounts):
    assert transfer(two_accounts, amount=101) == refused("insufficient")
    assert balances(two_accounts) == [100, 0]


@pytest.mark.parametrize("amount", [1, 101])
def test_same_account_wins_over_insufficient(two_accounts, amount):
    answer = transfer(two_accounts, target="ann", amount=amount)
    assert answer == refused("same_account")
    assert balances(two_accounts) == [100, 0]


@pytest.mark.parametrize(
    "source, target",
    [("cat", "bob"), ("ann", "cat"), ("cat", "cat"), ("ann", " ann "), ("", "bob")],
)
def test_transfer_with_missing_account(two_accounts, source, target):
    answer = transfer(two_accounts, source, target, amount=101)
    assert answer == refused("unknown_account")
    assert balances(two_accounts) == [100, 0]


@pytest.mark.parametrize("target", ["ann", "cat"])
def test_bad_amount_wins_over_other_transfer_errors(two_accounts, target):
    assert transfer(two_accounts, target=target, amount=0) == refused("bad_amount")
