import pytest

from bank import Bank
from commands import answer


@pytest.fixture
def bank():
    bank = Bank()
    assert answer(bank, {"do": "open", "account": "ann"}) == {"ok": True}
    return bank


def run(bank, do, account="ann", **more):
    return answer(bank, {"do": do, "account": account, **more})


def ok(balance):
    return {"ok": True, "balance": balance}


def taken(balance):
    """The answer to a withdrawal; without credit, all of the balance is left."""
    return {"ok": True, "balance": balance, "left": balance}


def refused(code):
    return {"ok": False, "error": code}


def test_new_account_is_empty(bank):
    assert run(bank, "balance") == ok(0)


def test_deposit_and_withdraw(bank):
    assert run(bank, "deposit", amount=500) == ok(500)
    assert run(bank, "withdraw", amount=200) == taken(300)
    assert run(bank, "balance") == ok(300)


def test_whole_balance_can_be_withdrawn_but_no_more(bank):
    run(bank, "deposit", amount=5)
    assert run(bank, "withdraw", amount=6) == refused("insufficient")
    assert run(bank, "withdraw", amount=5) == taken(0)


def test_name_in_use(bank):
    run(bank, "deposit", amount=5)
    assert run(bank, "open") == refused("exists")
    assert run(bank, "open", " ann ") == refused("exists")
    assert run(bank, "balance") == ok(5)


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
@pytest.mark.parametrize("amount", [0, -1, 1.5, 2.0, True, False, "5", None])
def test_bad_amount(bank, do, amount):
    assert run(bank, do, amount=amount) == refused("bad_amount")
    assert run(bank, "balance") == ok(0)


@pytest.mark.parametrize("do", ["deposit", "withdraw", "balance"])
@pytest.mark.parametrize("account", ["bob", "", " ann ", "x" * 13])
def test_unknown_account(bank, do, account):
    assert run(bank, do, account, amount=1) == refused("unknown_account")


@pytest.mark.parametrize("do", ["nap", "", None, 1, [], {}])
def test_unknown_command(bank, do):
    assert run(bank, do, "", amount=0) == refused("unknown_command")


def test_blanks_around_a_new_name_are_dropped(bank):
    assert run(bank, "open", "  bob  ") == {"ok": True}
    assert run(bank, "balance", "bob") == ok(0)


def test_longest_name_is_measured_without_blanks(bank):
    assert run(bank, "open", " " + "x" * 12 + " ") == {"ok": True}


@pytest.mark.parametrize("account", ["", "   ", "x" * 13])
def test_bad_name(bank, account):
    assert run(bank, "open", account) == refused("bad_name")


def test_bad_amount_comes_before_unknown_account(bank):
    assert run(bank, "withdraw", "bob", amount=0) == refused("bad_amount")


def test_unknown_account_comes_before_insufficient(bank):
    assert run(bank, "withdraw", "bob", amount=1) == refused("unknown_account")


def transfer(bank, source="ann", target="bob", amount=100):
    return answer(bank, {"do": "transfer", "from": source, "to": target, "amount": amount})


@pytest.fixture
def two_accounts(bank):
    run(bank, "open", "bob")
    run(bank, "deposit", amount=500)
    return bank


def balances(bank):
    return [run(bank, "balance", name)["balance"] for name in ("ann", "bob")]


def test_transfer_moves_money_and_answers_what_is_left(two_accounts):
    assert transfer(two_accounts, amount=100) == {"ok": True, "left": 400}
    assert balances(two_accounts) == [400, 100]


def test_whole_balance_can_be_transferred_but_no_more(two_accounts):
    assert transfer(two_accounts, amount=501) == refused("insufficient")
    assert balances(two_accounts) == [500, 0]
    assert transfer(two_accounts, amount=500) == {"ok": True, "left": 0}
    assert balances(two_accounts) == [0, 500]


@pytest.mark.parametrize("amount", [1, 501])
def test_transfer_to_the_same_account(two_accounts, amount):
    assert transfer(two_accounts, target="ann", amount=amount) == refused("same_account")
    assert balances(two_accounts) == [500, 0]


@pytest.mark.parametrize(
    "source, target",
    [("eve", "bob"), ("ann", "eve"), ("eve", "eve"), ("ann", " ann "), ("ann", "")],
)
def test_transfer_with_unknown_account(two_accounts, source, target):
    assert transfer(two_accounts, source, target, 501) == refused("unknown_account")
    assert balances(two_accounts) == [500, 0]


def test_transfer_bad_amount_comes_before_accounts(two_accounts):
    assert transfer(two_accounts, "eve", "eve", 0) == refused("bad_amount")


def history(bank, account="ann", **more):
    return run(bank, "history", account, **more)


def entry(number, kind, amount, balance, day=1):
    return dict(number=number, kind=kind, amount=amount, balance=balance, day=day)


def listed(*entries):
    return {"ok": True, "entries": list(entries)}


def test_new_account_has_no_history(bank):
    assert history(bank) == listed()


def test_history_is_oldest_first_and_numbered_over_all_accounts(two_accounts):
    run(two_accounts, "withdraw", amount=50)
    transfer(two_accounts, amount=100)
    run(two_accounts, "deposit", "bob", amount=7)
    assert history(two_accounts) == listed(
        entry(1, "deposit", 500, 500),
        entry(2, "withdraw", -50, 450),
        entry(3, "transfer", -100, 350),
    )
    assert history(two_accounts, "bob") == listed(
        entry(4, "transfer", 100, 100),
        entry(5, "deposit", 7, 107),
    )


@pytest.mark.parametrize(
    "request_",
    [
        {"do": "withdraw", "account": "ann", "amount": 501},
        {"do": "deposit", "account": "ann", "amount": 0},
        {"do": "transfer", "from": "ann", "to": "ann", "amount": 1},
        {"do": "transfer", "from": "ann", "to": "eve", "amount": 1},
        {"do": "transfer", "from": "bob", "to": "ann", "amount": 1},
    ],
)
def test_refused_command_is_not_recorded_and_uses_no_number(two_accounts, request_):
    assert not answer(two_accounts, request_)["ok"]
    assert history(two_accounts) == listed(entry(1, "deposit", 500, 500))
    assert history(two_accounts, "bob") == listed()
    run(two_accounts, "deposit", "bob", amount=1)
    assert history(two_accounts, "bob") == listed(entry(2, "deposit", 1, 1))


def test_change_of_zero_cents_is_not_recorded(bank):
    bank.deposit("ann", 0)
    assert history(bank) == listed()


def test_changing_an_answer_does_not_change_the_history(bank):
    run(bank, "deposit", amount=5)
    history(bank)["entries"][0]["amount"] = 9
    assert history(bank) == listed(entry(1, "deposit", 5, 5))


@pytest.mark.parametrize("first, count", [(1, 1), (2, 2), (3, 2), (10**30, 2)])
def test_first_keeps_only_the_first_entries(bank, first, count):
    run(bank, "deposit", amount=5)
    run(bank, "deposit", amount=5)
    entries = [entry(1, "deposit", 5, 5), entry(2, "deposit", 5, 10)]
    assert history(bank, first=first) == listed(*entries[:count])


@pytest.mark.parametrize("first", [0, -1, 1.0, True, "1", None])
@pytest.mark.parametrize("account", ["ann", "eve"])
def test_bad_first(bank, account, first):
    assert history(bank, account, first=first) == refused("bad_amount")


def test_history_of_unknown_account(bank):
    assert history(bank, "eve", first=1) == refused("unknown_account")


def test_commands_without_a_list_ignore_first(bank):
    assert run(bank, "balance", first=0) == ok(0)


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
def test_freezing_and_unfreezing_can_be_repeated(bank, do):
    assert run(bank, do) == {"ok": True}
    assert run(bank, do) == {"ok": True}


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
@pytest.mark.parametrize("account", ["eve", " ann ", ""])
def test_freezing_an_unknown_account(bank, do, account):
    assert run(bank, do, account) == refused("unknown_account")


@pytest.mark.parametrize(
    "request_",
    [
        {"do": "withdraw", "account": "ann", "amount": 1},
        {"do": "withdraw", "account": "ann", "amount": 501},
        {"do": "transfer", "from": "ann", "to": "bob", "amount": 1},
        {"do": "transfer", "from": "ann", "to": "bob", "amount": 501},
    ],
)
def test_no_money_leaves_a_frozen_account(two_accounts, request_):
    run(two_accounts, "deposit", "bob", amount=10)
    run(two_accounts, "freeze")
    assert answer(two_accounts, request_) == refused("frozen")
    assert balances(two_accounts) == [500, 10]
    assert history(two_accounts) == listed(entry(1, "deposit", 500, 500))
    assert history(two_accounts, "bob") == listed(entry(2, "deposit", 10, 10))


def test_unfrozen_account_can_pay_again(bank):
    run(bank, "deposit", amount=5)
    run(bank, "freeze")
    run(bank, "freeze")
    run(bank, "unfreeze")
    assert run(bank, "withdraw", amount=5) == taken(0)


def test_money_reaches_a_frozen_account(two_accounts):
    run(two_accounts, "freeze")
    run(two_accounts, "deposit", "bob", amount=10)
    assert run(two_accounts, "deposit", amount=1) == ok(501)
    assert transfer(two_accounts, source="bob", target="ann", amount=10)["ok"]
    assert balances(two_accounts) == [511, 0]


def test_everything_else_stays_possible_while_frozen(two_accounts):
    run(two_accounts, "freeze")
    assert run(two_accounts, "balance") == ok(500)
    assert history(two_accounts) == listed(entry(1, "deposit", 500, 500))
    assert run(two_accounts, "open") == refused("exists")
    assert run(two_accounts, "deposit", "bob", amount=5) == ok(5)


def test_errors_that_come_before_frozen(two_accounts):
    run(two_accounts, "freeze")
    assert run(two_accounts, "deposit", amount=0) == refused("bad_amount")
    assert transfer(two_accounts, target="eve") == refused("unknown_account")
    assert transfer(two_accounts, target="ann") == refused("same_account")


def set_limit(bank, limit, account="ann"):
    return run(bank, "set_limit", account, limit=limit)


def before(limit):
    return {"ok": True, "before": limit}


def test_set_limit_answers_the_limit_valid_until_then(bank):
    assert set_limit(bank, 300) == before(0)
    assert set_limit(bank, 50) == before(300)
    assert set_limit(bank, 0) == before(50)
    assert set_limit(bank, 0) == before(0)


def test_balance_can_go_down_to_minus_the_limit(bank):
    set_limit(bank, 300)
    assert run(bank, "withdraw", amount=301) == refused("insufficient")
    assert run(bank, "withdraw", amount=100) == {"ok": True, "balance": -100, "left": 200}
    assert run(bank, "withdraw", amount=200) == {"ok": True, "balance": -300, "left": 0}
    assert run(bank, "withdraw", amount=1) == refused("insufficient")
    assert history(bank) == listed(
        entry(1, "withdraw", -100, -100), entry(2, "withdraw", -200, -300)
    )


def test_transfer_can_use_the_credit_of_the_source_only(two_accounts):
    set_limit(two_accounts, 300)
    assert transfer(two_accounts, amount=801) == refused("insufficient")
    assert transfer(two_accounts, amount=600) == {"ok": True, "left": 200}
    assert balances(two_accounts) == [-100, 600]
    assert transfer(two_accounts, "bob", "ann", 601) == refused("insufficient")


def test_limit_too_low_for_the_present_balance(bank):
    set_limit(bank, 300)
    run(bank, "withdraw", amount=200)
    assert set_limit(bank, 199) == refused("insufficient")
    assert set_limit(bank, 0) == refused("insufficient")
    assert set_limit(bank, 200) == before(300)
    assert run(bank, "withdraw", amount=1) == refused("insufficient")


def test_deposit_into_an_account_below_zero(bank):
    set_limit(bank, 10)
    run(bank, "withdraw", amount=10)
    assert run(bank, "deposit", amount=3) == ok(-7)


@pytest.mark.parametrize("limit", [-1, 1.5, 0.0, True, False, "5", None])
@pytest.mark.parametrize("account", ["ann", "eve"])
def test_bad_limit(bank, account, limit):
    assert set_limit(bank, limit, account) == refused("bad_amount")
    assert set_limit(bank, 0) == before(0)


@pytest.mark.parametrize("account", ["eve", " ann ", ""])
def test_set_limit_of_unknown_account(bank, account):
    assert set_limit(bank, 5, account) == refused("unknown_account")


def test_limit_of_a_frozen_account_can_be_set(bank):
    run(bank, "freeze")
    assert set_limit(bank, 5) == before(0)
    assert history(bank) == listed()
    assert run(bank, "withdraw", amount=1) == refused("frozen")


def test_change_of_zero_cents_is_not_refused_when_frozen(bank):
    run(bank, "freeze")
    assert bank.deposit("ann", 0) == 0


def audit(bank, **more):
    return answer(bank, {"do": "audit", **more})


def audited(*names):
    return {"ok": True, "commands": list(names)}


def test_audit_of_a_new_bank_is_empty():
    assert audit(Bank()) == audited()


def test_audit_lists_accepted_changing_commands_oldest_first(two_accounts):
    run(two_accounts, "withdraw", amount=1)
    transfer(two_accounts)
    run(two_accounts, "freeze")
    run(two_accounts, "freeze")
    run(two_accounts, "unfreeze")
    set_limit(two_accounts, 0)
    assert audit(two_accounts) == audited(
        "open", "open", "deposit", "withdraw", "transfer",
        "freeze", "freeze", "unfreeze", "set_limit",
    )


def test_audit_leaves_out_reading_and_refused_commands(bank):
    run(bank, "balance")
    history(bank)
    audit(bank)
    run(bank, "open")
    run(bank, "withdraw", amount=1)
    run(bank, "deposit", amount=0)
    run(bank, "nap")
    assert audit(bank) == audited("open")


@pytest.mark.parametrize("first, count", [(1, 1), (2, 2), (3, 2)])
def test_first_keeps_only_the_first_audited_commands(bank, first, count):
    run(bank, "freeze")
    assert audit(bank, first=first) == audited(*["open", "freeze"][:count])


@pytest.mark.parametrize("first", [0, -1, 1.0, True, "1", None])
def test_audit_with_bad_first(bank, first):
    assert audit(bank, first=first) == refused("bad_amount")


def test_changing_an_audit_answer_does_not_change_the_audit(bank):
    audit(bank)["commands"].append("nap")
    assert audit(bank) == audited("open")


def set_fee(bank, rate, kind="withdraw"):
    return answer(bank, {"do": "set_fee", "kind": kind, "rate": rate})


def test_bank_account_exists_from_the_start():
    bank = Bank()
    assert run(bank, "balance", "bank") == ok(0)
    assert history(bank, "bank") == listed()
    assert run(bank, "open", " bank ") == refused("exists")
    assert audit(bank) == audited()


def test_bank_can_go_below_zero_without_limit(two_accounts):
    huge = 10**30
    assert run(two_accounts, "withdraw", "bank", amount=huge) == {
        "ok": True, "balance": -huge, "left": None,
    }
    assert transfer(two_accounts, "bank", "ann", 5) == {"ok": True, "left": None}
    assert run(two_accounts, "balance", "bank") == ok(-huge - 5)


def test_limit_of_bank_never_bounds_it(bank):
    run(bank, "withdraw", "bank", amount=100)
    assert set_limit(bank, 0, "bank") == before(0)
    assert set_limit(bank, 7, "bank") == before(0)
    assert run(bank, "withdraw", "bank", amount=100)["balance"] == -200


@pytest.mark.parametrize("kind", ["withdraw", "transfer"])
def test_set_fee_answers_the_rate_valid_until_then(bank, kind):
    assert set_fee(bank, 50, kind) == before(0)
    assert set_fee(bank, 0, kind) == before(50)
    assert audit(bank) == audited("open", "set_fee", "set_fee")


@pytest.mark.parametrize("rate", [-1, 1.5, 0.0, True, "5", None])
def test_bad_rate(bank, rate):
    assert set_fee(bank, rate) == refused("bad_amount")
    assert set_fee(bank, 0) == before(0)


@pytest.mark.parametrize("kind", ["deposit", "", None, 1, [], {}])
def test_fee_of_another_kind(bank, kind):
    assert set_fee(bank, -1, kind) == refused("unknown_command")


@pytest.mark.parametrize("amount, fee", [(1, 1), (200, 1), (201, 2), (400, 2)])
def test_withdraw_fee_is_rounded_up(two_accounts, amount, fee):
    set_fee(two_accounts, 50)
    assert run(two_accounts, "withdraw", amount=amount) == taken(500 - amount - fee)
    assert run(two_accounts, "balance", "bank") == ok(fee)


def test_fee_entries_follow_those_of_the_command(two_accounts):
    set_fee(two_accounts, 1000, "transfer")
    assert transfer(two_accounts) == {"ok": True, "left": 390}
    assert history(two_accounts)["entries"][1:] == [
        entry(2, "transfer", -100, 400),
        entry(4, "fee", -10, 390),
    ]
    assert history(two_accounts, "bob") == listed(entry(3, "transfer", 100, 100))
    assert history(two_accounts, "bank") == listed(entry(5, "fee", 10, 10))


def test_transfer_to_bank_pays_the_fee_too(two_accounts):
    set_fee(two_accounts, 1000, "transfer")
    transfer(two_accounts, target="bank")
    assert history(two_accounts, "bank") == listed(
        entry(3, "transfer", 100, 100), entry(5, "fee", 10, 110)
    )


def test_each_kind_has_its_own_rate(two_accounts):
    set_fee(two_accounts, 1000, "withdraw")
    transfer(two_accounts)
    assert run(two_accounts, "balance", "bank") == ok(0)


def test_no_fee_when_money_leaves_bank(two_accounts):
    set_fee(two_accounts, 1000, "withdraw")
    set_fee(two_accounts, 1000, "transfer")
    run(two_accounts, "withdraw", "bank", amount=100)
    transfer(two_accounts, "bank", "bob")
    assert run(two_accounts, "balance", "bank") == ok(-200)
    assert balances(two_accounts) == [500, 100]


PAYMENTS = {
    "withdraw": {"do": "withdraw", "account": "ann"},
    "transfer": {"do": "transfer", "from": "ann", "to": "bob"},
}


@pytest.mark.parametrize("do", PAYMENTS)
def test_money_must_cover_amount_and_fee(two_accounts, do):
    set_fee(two_accounts, 1000, do)
    payment = {**PAYMENTS[do], "amount": 455}
    assert answer(two_accounts, payment) == refused("insufficient")
    assert balances(two_accounts) == [500, 0]
    assert history(two_accounts, "bank") == listed()
    set_limit(two_accounts, 1)
    assert answer(two_accounts, payment)["ok"]
    assert run(two_accounts, "balance") == ok(-1)


@pytest.mark.parametrize("amount", [1, 501])
@pytest.mark.parametrize("do", PAYMENTS)
def test_frozen_bank_receives_a_fee(two_accounts, do, amount):
    set_fee(two_accounts, 1, do)
    set_limit(two_accounts, 2)
    run(two_accounts, "freeze", "bank")
    payment = {**PAYMENTS[do], "amount": amount}
    assert answer(two_accounts, payment)["ok"]
    assert run(two_accounts, "balance", "bank") == ok(1)


def test_frozen_bank_cannot_pay_but_can_be_paid(two_accounts):
    run(two_accounts, "freeze", "bank")
    assert transfer(two_accounts, "bank", "bob") == refused("frozen")
    assert run(two_accounts, "withdraw", "bank", amount=1) == refused("frozen")
    assert transfer(two_accounts, "ann", "bank")["ok"]


def account_list(bank, **more):
    return answer(bank, {"do": "accounts", **more})


def total(bank):
    return answer(bank, {"do": "total"})


def listed_accounts(*accounts):
    return {
        "ok": True,
        "accounts": [{"account": name, "balance": money} for name, money in accounts],
    }


def test_accounts_lists_all_accounts_with_balances(two_accounts):
    expected = listed_accounts(("bank", 0), ("ann", 500), ("bob", 0))
    assert account_list(two_accounts) == expected


def test_accounts_are_sorted_by_name_ignoring_case_then_by_plain_text():
    bank = Bank()
    for name in ["bob", "ann", "Carl", "Ann", "_x", "aNN", "Bea"]:
        run(bank, "open", name)
    names = [entry["account"] for entry in account_list(bank)["accounts"]]
    assert names == ["bank", "_x", "Ann", "aNN", "ann", "Bea", "bob", "Carl"]


def test_first_cuts_the_sorted_accounts(two_accounts):
    assert account_list(two_accounts, first=2) == listed_accounts(("bank", 0), ("ann", 500))
    assert account_list(two_accounts, first=0) == refused("bad_amount")


def test_total_adds_all_balances_including_the_bank(two_accounts):
    answer(two_accounts, {"do": "set_fee", "kind": "transfer", "rate": 100})
    transfer(two_accounts, amount=100)
    assert total(two_accounts) == {"ok": True, "total": 500}
    transfer(two_accounts, source="bank", target="bob", amount=50)
    assert total(two_accounts) == {"ok": True, "total": 500}


def test_total_can_be_negative(bank):
    run(bank, "set_limit", limit=100)
    run(bank, "withdraw", amount=70)
    assert total(bank) == {"ok": True, "total": -70}


def test_accounts_and_total_are_left_out_of_audit(bank):
    account_list(bank)
    total(bank)
    assert answer(bank, {"do": "audit"}) == {"ok": True, "commands": ["open"]}


@pytest.fixture
def closed(two_accounts):
    """ann has a history and is closed; bob is open with 500."""
    transfer(two_accounts, amount=500)
    assert run(two_accounts, "close") == {"ok": True}
    return two_accounts


def test_closed_account_still_answers_balance_and_history(closed):
    assert run(closed, "balance") == ok(0)
    assert history(closed, first=1) == listed(entry(1, "deposit", 500, 500))


@pytest.mark.parametrize(
    "request_",
    [
        {"do": "deposit", "account": "ann", "amount": 1},
        {"do": "withdraw", "account": "ann", "amount": 1},
        {"do": "transfer", "from": "ann", "to": "bob", "amount": 1},
        {"do": "transfer", "from": "bob", "to": "ann", "amount": 1},
        {"do": "transfer", "from": "bob", "to": "ann", "amount": 501},
        {"do": "set_limit", "account": "ann", "limit": 5},
        {"do": "freeze", "account": "ann"},
        {"do": "unfreeze", "account": "ann"},
        {"do": "close", "account": "ann"},
    ],
)
def test_closed_account_refuses_other_commands(closed, request_):
    before_history = history(closed, "bob")
    assert answer(closed, request_) == refused("closed")
    assert balances(closed) == [0, 500]
    assert history(closed, "bob") == before_history


def test_name_of_a_closed_account_stays_taken(closed):
    assert run(closed, "open") == refused("exists")


def test_closed_account_is_not_listed(closed):
    assert account_list(closed) == listed_accounts(("bank", 0), ("bob", 500))
    assert account_list(closed, first=1) == listed_accounts(("bank", 0))
    assert total(closed) == {"ok": True, "total": 500}


def test_close_is_audited_only_when_accepted(closed):
    run(closed, "close")
    assert audit(closed)["commands"][-2:] == ["transfer", "close"]


@pytest.mark.parametrize("amount", [1, -1])
def test_account_with_money_or_debt_cannot_be_closed(bank, amount):
    set_limit(bank, 1)
    bank.deposit("ann", amount)
    assert run(bank, "close") == refused("not_empty")
    assert account_list(bank)["accounts"][1]["account"] == "ann"


def test_frozen_empty_account_can_be_closed(bank):
    run(bank, "freeze")
    assert run(bank, "close") == {"ok": True}


def test_frozen_account_with_money_is_not_empty(bank):
    run(bank, "deposit", amount=1)
    run(bank, "freeze")
    assert run(bank, "close") == refused("not_empty")


@pytest.mark.parametrize("balance", [0, 5])
def test_bank_cannot_be_closed(bank, balance):
    bank.deposit("bank", balance)
    run(bank, "freeze", "bank")
    assert run(bank, "close", "bank") == refused("reserved")


@pytest.mark.parametrize("account", ["eve", " ann ", ""])
def test_close_unknown_account(bank, account):
    assert run(bank, "close", account) == refused("unknown_account")


def test_errors_around_closed(closed):
    assert run(closed, "deposit", amount=0) == refused("bad_amount")
    assert transfer(closed, target="eve") == refused("unknown_account")
    assert transfer(closed, target="ann") == refused("same_account")
    run(closed, "freeze", "bob")
    assert transfer(closed, "bob", "ann") == refused("closed")


def test_closed_comes_before_a_frozen_bank(closed):
    set_fee(closed, 100, "transfer")
    run(closed, "freeze", "bank")
    assert transfer(closed, "bob", "ann") == refused("closed")
