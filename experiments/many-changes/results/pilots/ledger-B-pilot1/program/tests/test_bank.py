import pytest

from bank import Bank


@pytest.fixture
def bank():
    bank = Bank()
    assert bank.execute({"do": "open", "account": "ann"}) == {"ok": True}
    return bank


def run(bank, do, account="ann", **fields):
    return bank.execute({"do": do, "account": account, **fields})


def refused(code):
    return {"ok": False, "error": code}


def balance(cents):
    return {"ok": True, "balance": cents}


def test_new_account_has_zero_balance(bank):
    assert run(bank, "balance") == balance(0)


def test_deposit_and_withdraw_answer_new_balance(bank):
    assert run(bank, "deposit", amount=500) == balance(500)
    assert run(bank, "withdraw", amount=200) == balance(300)
    assert run(bank, "balance") == balance(300)


def test_whole_balance_can_be_withdrawn(bank):
    run(bank, "deposit", amount=1)
    assert run(bank, "withdraw", amount=1) == balance(0)


def test_overdraft_is_refused_and_changes_nothing(bank):
    run(bank, "deposit", amount=100)
    assert run(bank, "withdraw", amount=101) == refused("insufficient")
    assert run(bank, "balance") == balance(100)


def transfer(bank, source, target, amount):
    return bank.execute(
        {"do": "transfer", "from": source, "to": target, "amount": amount})


@pytest.fixture
def two_accounts(bank):
    run(bank, "open", "bob")
    run(bank, "deposit", amount=100)
    return bank


def assert_balances(bank, ann, bob):
    assert run(bank, "balance", "ann") == balance(ann)
    assert run(bank, "balance", "bob") == balance(bob)


@pytest.mark.parametrize("amount", [40, 100])
def test_transfer_moves_money(two_accounts, amount):
    assert transfer(two_accounts, "ann", "bob", amount) == {"ok": True}
    assert_balances(two_accounts, 100 - amount, amount)


@pytest.mark.parametrize("source, target, amount, code", [
    ("ann", "bob", 101, "insufficient"),
    ("ann", "bob", 0, "bad_amount"),
    ("ann", "bob", True, "bad_amount"),
    ("eve", "eve", 0, "bad_amount"),
    ("eve", "bob", 5, "unknown_account"),
    ("ann", "eve", 5, "unknown_account"),
    ("ann", "eve", 101, "unknown_account"),
    ("eve", "eve", 5, "unknown_account"),
    ("ann", "ann", 5, "same_account"),
    ("ann", "ann", 101, "same_account"),
])
def test_refused_transfer_changes_nothing(
        two_accounts, source, target, amount, code):
    assert transfer(two_accounts, source, target, amount) == refused(code)
    assert_balances(two_accounts, 100, 0)
    assert run(two_accounts, "balance", "eve") == refused("unknown_account")


def test_opening_a_used_name_is_refused_and_keeps_balance(bank):
    run(bank, "deposit", amount=100)
    assert run(bank, "open") == refused("exists")
    assert run(bank, "balance") == balance(100)


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
@pytest.mark.parametrize("amount", [0, -1, 1.5, 5.0, True, "5", None, [1]])
def test_bad_amount(bank, do, amount):
    assert run(bank, do, amount=amount) == refused("bad_amount")
    assert run(bank, "balance") == balance(0)


@pytest.mark.parametrize("do", ["deposit", "withdraw", "balance"])
def test_unknown_account(bank, do):
    assert run(bank, do, "bob", amount=5) == refused("unknown_account")
    assert run(bank, "balance", "bob") == refused("unknown_account")


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
def test_bad_amount_comes_before_unknown_account(bank, do):
    assert run(bank, do, "bob", amount=0) == refused("bad_amount")


@pytest.mark.parametrize("do", ["shut", "", "Open", None, 1, ["open"], {}])
def test_unknown_command(bank, do):
    answer = run(bank, do, "bob", amount=0)
    assert answer == refused("unknown_command")


def history(bank, account="ann"):
    answer = run(bank, "history", account)
    assert answer.keys() == {"ok", "entries"}
    return answer["entries"]


def entry(number, kind, amount, balance, day=1):
    return {"number": number, "kind": kind,
            "amount": amount, "balance": balance, "day": day}


def test_new_account_has_empty_history(bank):
    assert history(bank) == []


def test_history_lists_changes_oldest_first(bank):
    run(bank, "deposit", amount=500)
    run(bank, "withdraw", amount=200)
    assert history(bank) == [
        entry(1, "deposit", 500, 500),
        entry(2, "withdraw", -200, 300),
    ]


@pytest.mark.parametrize("source, target", [("ann", "bob"), ("bob", "ann")])
def test_transfer_records_source_first(bank, source, target):
    run(bank, "open", "bob")
    run(bank, "deposit", source, amount=100)
    transfer(bank, source, target, 40)
    assert history(bank, source) == [
        entry(1, "deposit", 100, 100),
        entry(2, "transfer", -40, 60),
    ]
    assert history(bank, target) == [entry(3, "transfer", 40, 40)]


@pytest.mark.parametrize("command", [
    {"do": "deposit", "account": "ann", "amount": 0},
    {"do": "withdraw", "account": "ann", "amount": 101},
    {"do": "transfer", "from": "ann", "to": "eve", "amount": 1},
    {"do": "transfer", "from": "ann", "to": "ann", "amount": 1},
    {"do": "transfer", "from": "ann", "to": "bob", "amount": 101},
    {"do": "open", "account": "ann"},
])
def test_refused_command_leaves_history_and_numbers(two_accounts, command):
    assert two_accounts.execute(command)["ok"] is False
    assert history(two_accounts) == [entry(1, "deposit", 100, 100)]
    assert history(two_accounts, "bob") == []
    run(two_accounts, "deposit", "bob", amount=5)
    assert history(two_accounts, "bob") == [entry(2, "deposit", 5, 5)]


def test_fee_of_zero_cents_is_not_recorded(bank):
    run(bank, "deposit", amount=5)
    run(bank, "withdraw", amount=1)
    run(bank, "deposit", amount=1)
    assert history(bank)[-1] == entry(3, "deposit", 1, 5)
    assert history(bank, "bank") == []


def test_history_of_unknown_account_is_refused(bank):
    assert run(bank, "history", "bob") == refused("unknown_account")


def test_changing_an_answer_does_not_change_history(bank):
    run(bank, "deposit", amount=5)
    history(bank)[0]["amount"] = 999
    assert history(bank) == [entry(1, "deposit", 5, 5)]


OK = {"ok": True}


@pytest.fixture
def both_funded(two_accounts):
    run(two_accounts, "deposit", "bob", amount=50)
    return two_accounts


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
def test_freezing_twice_is_accepted(bank, do):
    assert run(bank, do) == OK
    assert run(bank, do) == OK


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
def test_freezing_unknown_account_is_refused(bank, do):
    assert run(bank, do, "bob") == refused("unknown_account")


@pytest.mark.parametrize("command", [
    {"do": "deposit", "account": "ann", "amount": 1},
    {"do": "withdraw", "account": "ann", "amount": 1},
    {"do": "withdraw", "account": "ann", "amount": 101},
    {"do": "transfer", "from": "ann", "to": "bob", "amount": 1},
    {"do": "transfer", "from": "bob", "to": "ann", "amount": 1},
    {"do": "transfer", "from": "bob", "to": "ann", "amount": 51},
    {"do": "transfer", "from": "ann", "to": "bob", "amount": 101},
])
def test_frozen_balance_cannot_change(both_funded, command):
    run(both_funded, "freeze")
    assert both_funded.execute(command) == refused("frozen")
    assert_balances(both_funded, 100, 50)
    assert history(both_funded) == [entry(1, "deposit", 100, 100)]
    assert history(both_funded, "bob") == [entry(2, "deposit", 50, 50)]
    run(both_funded, "deposit", "bob", amount=5)
    assert history(both_funded, "bob")[-1] == entry(3, "deposit", 5, 55)


@pytest.mark.parametrize("command, code", [
    ({"do": "deposit", "account": "ann", "amount": 0}, "bad_amount"),
    ({"do": "transfer", "from": "ann", "to": "eve", "amount": 1},
     "unknown_account"),
    ({"do": "transfer", "from": "ann", "to": "ann", "amount": 1},
     "same_account"),
    ({"do": "open", "account": "ann"}, "exists"),
])
def test_earlier_errors_come_before_frozen(bank, command, code):
    run(bank, "freeze")
    assert bank.execute(command) == refused(code)


def test_unfreeze_allows_changes_again(bank):
    run(bank, "freeze")
    run(bank, "freeze")
    run(bank, "unfreeze")
    assert run(bank, "deposit", amount=5) == balance(5)


def test_other_accounts_are_not_frozen(both_funded):
    run(both_funded, "open", "cat")
    run(both_funded, "freeze")
    assert transfer(both_funded, "bob", "cat", 10) == OK


def test_fee_of_zero_cents_is_no_change_to_a_frozen_bank(bank):
    run(bank, "deposit", amount=5)
    run(bank, "freeze", "bank")
    assert run(bank, "withdraw", amount=5) == balance(0)


def set_limit(bank, limit, account="ann"):
    return run(bank, "set_limit", account, limit=limit)


def test_limit_lets_withdrawal_go_down_to_minus_limit(bank):
    assert set_limit(bank, 300) == OK
    assert run(bank, "withdraw", amount=300) == balance(-300)
    assert run(bank, "withdraw", amount=1) == refused("insufficient")
    assert run(bank, "balance") == balance(-300)
    assert history(bank) == [entry(1, "withdraw", -300, -300)]


def test_limit_applies_to_transfer_source(two_accounts):
    set_limit(two_accounts, 50)
    assert transfer(two_accounts, "ann", "bob", 151) == refused("insufficient")
    assert transfer(two_accounts, "ann", "bob", 150) == OK
    assert_balances(two_accounts, -50, 150)


def test_limit_belongs_to_one_account(two_accounts):
    set_limit(two_accounts, 50)
    assert run(two_accounts, "withdraw", "bob", amount=1) == refused(
        "insufficient")


def test_deposit_into_overdrawn_account_may_stay_negative(bank):
    set_limit(bank, 300)
    run(bank, "withdraw", amount=300)
    assert run(bank, "deposit", amount=100) == balance(-200)


@pytest.mark.parametrize("limit", [200, 500])
def test_limit_can_change_if_balance_stays_within(bank, limit):
    set_limit(bank, 300)
    run(bank, "withdraw", amount=200)
    assert set_limit(bank, limit) == OK
    assert run(bank, "withdraw", amount=limit - 200 + 1) == refused(
        "insufficient")


@pytest.mark.parametrize("limit", [0, 199])
def test_too_low_limit_is_refused_and_keeps_old_one(bank, limit):
    set_limit(bank, 300)
    run(bank, "withdraw", amount=200)
    assert set_limit(bank, limit) == refused("insufficient")
    assert run(bank, "withdraw", amount=100) == balance(-300)


@pytest.mark.parametrize("limit", [-1, 1.5, 300.0, True, "5", None, [1]])
def test_bad_limit_comes_first(bank, limit):
    assert set_limit(bank, limit) == refused("bad_amount")
    assert set_limit(bank, limit, "bob") == refused("bad_amount")
    assert run(bank, "withdraw", amount=1) == refused("insufficient")


def test_limit_of_unknown_account_is_refused(bank):
    assert set_limit(bank, 0, "bob") == refused("unknown_account")


def test_limit_can_be_set_on_frozen_account(bank):
    set_limit(bank, 300)
    run(bank, "withdraw", amount=100)
    run(bank, "freeze")
    assert set_limit(bank, 99) == refused("insufficient")
    assert set_limit(bank, 100) == OK
    assert run(bank, "withdraw", amount=1) == refused("frozen")


def test_set_limit_writes_no_entry_and_takes_no_number(bank):
    set_limit(bank, 300)
    assert history(bank) == []
    run(bank, "deposit", amount=5)
    assert history(bank) == [entry(1, "deposit", 5, 5)]


def audit(bank):
    answer = bank.execute({"do": "audit"})
    assert answer.keys() == {"ok", "commands"}
    return answer["commands"]


def test_audit_of_new_bank_is_empty():
    assert audit(Bank()) == []


def test_audit_lists_accepted_changing_commands_oldest_first(bank):
    run(bank, "open", "bob")
    run(bank, "deposit", amount=100)
    run(bank, "withdraw", amount=10)
    transfer(bank, "ann", "bob", 10)
    set_limit(bank, 5)
    run(bank, "freeze")
    run(bank, "freeze")
    run(bank, "unfreeze")
    assert audit(bank) == [
        "open", "open", "deposit", "withdraw", "transfer",
        "set_limit", "freeze", "freeze", "unfreeze",
    ]


@pytest.mark.parametrize("do", ["balance", "history", "audit"])
def test_audit_leaves_out_reading_commands(bank, do):
    assert run(bank, do)["ok"] is True
    assert audit(bank) == ["open"]


@pytest.mark.parametrize("command", [
    {"do": "open", "account": "ann"},
    {"do": "deposit", "account": "ann", "amount": 0},
    {"do": "withdraw", "account": "ann", "amount": 1},
    {"do": "freeze", "account": "eve"},
    {"do": "shut"},
    {"do": ["open"]},
])
def test_audit_leaves_out_refused_commands(bank, command):
    assert bank.execute(command)["ok"] is False
    assert audit(bank) == ["open"]


def test_changing_an_answer_does_not_change_audit(bank):
    audit(bank).append("deposit")
    assert audit(bank) == ["open"]


def set_fee(bank, kind, amount):
    return bank.execute({"do": "set_fee", "kind": kind, "amount": amount})


@pytest.fixture
def with_fees(two_accounts):
    assert set_fee(two_accounts, "withdraw", 25) == OK
    assert set_fee(two_accounts, "transfer", 10) == OK
    return two_accounts


def test_bank_exists_from_the_start():
    bank = Bank()
    assert run(bank, "balance", "bank") == balance(0)
    assert history(bank, "bank") == []
    assert run(bank, "open", "bank") == refused("exists")
    assert audit(bank) == []


def test_withdrawal_pays_fee_recorded_after_it(with_fees):
    assert run(with_fees, "withdraw", amount=50) == balance(25)
    assert history(with_fees)[1:] == [
        entry(2, "withdraw", -50, 50),
        entry(3, "fee", -25, 25),
    ]
    assert history(with_fees, "bank") == [entry(4, "fee", 25, 25)]


def test_transfer_pays_fee_recorded_after_both_entries(with_fees):
    assert transfer(with_fees, "ann", "bob", 50) == OK
    assert history(with_fees)[1:] == [
        entry(2, "transfer", -50, 50),
        entry(4, "fee", -10, 40),
    ]
    assert history(with_fees, "bob") == [entry(3, "transfer", 50, 50)]
    assert history(with_fees, "bank") == [entry(5, "fee", 10, 10)]


def test_transfer_to_bank_pays_fee_too(with_fees):
    assert transfer(with_fees, "ann", "bank", 50) == OK
    assert run(with_fees, "balance") == balance(40)
    assert history(with_fees, "bank") == [
        entry(3, "transfer", 50, 50),
        entry(5, "fee", 10, 60),
    ]


@pytest.mark.parametrize("command", [
    {"do": "withdraw", "account": "ann", "amount": 76},
    {"do": "transfer", "from": "ann", "to": "bob", "amount": 91},
])
def test_money_must_cover_amount_and_fee(with_fees, command):
    assert with_fees.execute(command) == refused("insufficient")
    assert_balances(with_fees, 100, 0)
    assert history(with_fees, "bank") == []


def test_limit_covers_fee(with_fees):
    set_limit(with_fees, 25)
    assert run(with_fees, "withdraw", amount=101) == refused("insufficient")
    assert run(with_fees, "withdraw", amount=100) == balance(-25)


@pytest.mark.parametrize("target", ["ann", "bob"])
def test_money_leaving_bank_has_no_fee_and_no_floor(with_fees, target):
    assert run(with_fees, "withdraw", "bank", amount=500) == balance(-500)
    assert transfer(with_fees, "bank", target, 500) == OK
    assert run(with_fees, "balance", "bank") == balance(-1000)
    assert [e["kind"] for e in history(with_fees, "bank")] == [
        "withdraw", "transfer"]


def test_limit_of_overdrawn_bank_can_be_set(bank):
    run(bank, "withdraw", "bank", amount=5)
    assert set_limit(bank, 0, "bank") == OK
    assert run(bank, "withdraw", "bank", amount=5) == balance(-10)


@pytest.mark.parametrize("command", [
    {"do": "withdraw", "account": "ann", "amount": 1},
    {"do": "withdraw", "account": "ann", "amount": 500},
    {"do": "transfer", "from": "ann", "to": "bob", "amount": 1},
])
def test_frozen_bank_cannot_receive_fees(with_fees, command):
    run(with_fees, "freeze", "bank")
    assert with_fees.execute(command) == refused("frozen")
    assert_balances(with_fees, 100, 0)


def test_fee_can_be_changed_back_to_zero(with_fees):
    assert set_fee(with_fees, "withdraw", 0) == OK
    assert run(with_fees, "withdraw", amount=100) == balance(0)


@pytest.mark.parametrize("amount", [-1, 1.5, 25.0, True, "5", None])
def test_bad_fee_keeps_the_old_one(with_fees, amount):
    assert set_fee(with_fees, "withdraw", amount) == refused("bad_amount")
    assert run(with_fees, "withdraw", amount=50) == balance(25)


def test_set_fee_is_listed_by_audit(bank):
    set_fee(bank, "withdraw", 0)
    assert audit(bank) == ["open", "set_fee"]


def accounts(bank):
    answer = bank.execute({"do": "accounts"})
    assert answer.keys() == {"ok", "accounts"} and answer["ok"]
    return answer["accounts"]


def total(bank):
    return bank.execute({"do": "total"})


def item(account, cents):
    return {"account": account, "balance": cents}


def test_new_bank_lists_only_bank_with_total_zero():
    assert accounts(Bank()) == [item("bank", 0)]
    assert total(Bank()) == {"ok": True, "total": 0}


def test_accounts_and_total_include_bank_and_frozen(with_fees):
    run(with_fees, "withdraw", amount=50)
    run(with_fees, "freeze")
    assert accounts(with_fees) == [
        item("ann", 25), item("bank", 25), item("bob", 0)]
    assert total(with_fees) == {"ok": True, "total": 50}


def test_total_counts_negative_balances(bank):
    set_limit(bank, 100)
    run(bank, "withdraw", amount=30)
    run(bank, "open", "bob")
    run(bank, "deposit", "bob", amount=10)
    assert total(bank) == {"ok": True, "total": -20}


def test_accounts_are_sorted_without_regard_to_case_then_plainly():
    bank = Bank()
    for name in ["bob", "ann", "Cid", "Bank", "Ann", "aNn"]:
        run(bank, "open", name)
    assert [each["account"] for each in accounts(bank)] == [
        "Ann", "aNn", "ann", "Bank", "bank", "bob", "Cid"]


@pytest.mark.parametrize("do", ["accounts", "total"])
def test_lists_of_accounts_are_not_audited_or_recorded(with_fees, do):
    before = audit(with_fees), history(with_fees)
    assert with_fees.execute({"do": do})["ok"]
    assert (audit(with_fees), history(with_fees)) == before


def close(bank, account="ann"):
    return run(bank, "close", account)


@pytest.fixture
def closed(two_accounts):
    """ann has a history and is closed; bob is open."""
    transfer(two_accounts, "ann", "bob", 100)
    assert close(two_accounts) == OK
    return two_accounts


def test_closed_account_answers_balance_and_history(closed):
    assert run(closed, "balance") == balance(0)
    assert history(closed) == [
        entry(1, "deposit", 100, 100),
        entry(2, "transfer", -100, 0),
    ]


@pytest.mark.parametrize("command, code", [
    ({"do": "deposit", "account": "ann", "amount": 1}, "closed"),
    ({"do": "withdraw", "account": "ann", "amount": 1}, "closed"),
    ({"do": "transfer", "from": "ann", "to": "bob", "amount": 1}, "closed"),
    ({"do": "transfer", "from": "bob", "to": "ann", "amount": 1}, "closed"),
    ({"do": "freeze", "account": "ann"}, "closed"),
    ({"do": "unfreeze", "account": "ann"}, "closed"),
    ({"do": "set_limit", "account": "ann", "limit": 5}, "closed"),
    ({"do": "close", "account": "ann"}, "closed"),
    ({"do": "open", "account": "ann"}, "exists"),
    ({"do": "deposit", "account": "ann", "amount": 0}, "bad_amount"),
    ({"do": "set_limit", "account": "ann", "limit": -1}, "bad_amount"),
    ({"do": "transfer", "from": "ann", "to": "eve", "amount": 1},
     "unknown_account"),
    ({"do": "transfer", "from": "ann", "to": "ann", "amount": 1},
     "same_account"),
])
def test_commands_on_closed_account_are_refused(closed, command, code):
    before = audit(closed), history(closed), history(closed, "bob")
    assert closed.execute(command) == refused(code)
    assert (audit(closed), history(closed), history(closed, "bob")) == before
    assert_balances(closed, 0, 100)


def test_closed_comes_before_frozen_and_insufficient(two_accounts):
    run(two_accounts, "freeze")
    close(two_accounts, "bob")
    assert transfer(two_accounts, "ann", "bob", 500) == refused("closed")
    assert transfer(two_accounts, "bob", "ann", 500) == refused("closed")


@pytest.mark.parametrize("amount", [5, -5])
def test_only_empty_account_can_be_closed(bank, amount):
    set_limit(bank, 5)
    run(bank, "deposit" if amount > 0 else "withdraw", amount=abs(amount))
    run(bank, "freeze")
    assert close(bank) == refused("not_empty")
    assert accounts(bank) == [item("ann", amount), item("bank", 0)]
    assert audit(bank)[-1] == "freeze"


def test_frozen_empty_account_can_be_closed(bank):
    run(bank, "freeze")
    assert close(bank) == OK


@pytest.mark.parametrize("amount", [0, 5])
def test_bank_cannot_be_closed(bank, amount):
    if amount:
        run(bank, "deposit", "bank", amount=amount)
    run(bank, "freeze", "bank")
    assert close(bank, "bank") == refused("reserved")


def test_closing_unknown_account_is_refused(bank):
    assert close(bank, "eve") == refused("unknown_account")


def test_closed_account_is_in_no_list(closed):
    assert accounts(closed) == [item("bank", 0), item("bob", 100)]
    assert total(closed) == {"ok": True, "total": 100}


def test_closing_is_audited_but_not_recorded(bank):
    assert close(bank) == OK
    assert audit(bank) == ["open", "close"]
    assert history(bank) == []


def hold(bank, amount, account="ann"):
    return run(bank, "hold", account, amount=amount)


def end_hold(bank, do, number=1):
    return bank.execute({"do": do, "hold": number})


def available(bank, account="ann"):
    answer = run(bank, "available", account)
    assert answer.keys() == {"ok", "available"} and answer["ok"]
    return answer["available"]


@pytest.fixture
def held(two_accounts):
    """ann has 100, of which 60 are in hold 1."""
    assert hold(two_accounts, 60) == {"ok": True, "hold": 1}
    return two_accounts


def test_hold_reduces_available_but_not_balance(held):
    assert available(held) == 40
    assert_balances(held, 100, 0)
    assert history(held) == [entry(1, "deposit", 100, 100)]


def test_holds_are_numbered_over_all_accounts(held):
    assert hold(held, 41) == refused("insufficient")
    set_limit(held, 5, "bob")
    assert hold(held, 5, "bob") == {"ok": True, "hold": 2}
    end_hold(held, "release", 2)
    assert hold(held, 40) == {"ok": True, "hold": 3}
    assert available(held) == 0


@pytest.mark.parametrize("command", [
    {"do": "withdraw", "account": "ann", "amount": 41},
    {"do": "transfer", "from": "ann", "to": "bob", "amount": 41},
    {"do": "hold", "account": "ann", "amount": 41},
])
def test_held_money_cannot_be_used(held, command):
    assert held.execute(command) == refused("insufficient")
    assert available(held) == 40


def test_held_money_cannot_pay_a_fee(held):
    set_fee(held, "withdraw", 1)
    assert run(held, "withdraw", amount=40) == refused("insufficient")
    assert run(held, "withdraw", amount=39) == balance(60)


def test_limit_must_cover_holds(held):
    set_limit(held, 50)
    assert run(held, "withdraw", amount=90) == balance(10)
    assert set_limit(held, 49) == refused("insufficient")
    assert set_limit(held, 50) == OK
    assert available(held) == 0


def test_release_frees_the_money(held):
    assert end_hold(held, "release") == OK
    assert available(held) == 100


def test_capture_takes_held_money_without_fee(held):
    set_fee(held, "withdraw", 5)
    set_fee(held, "transfer", 5)
    run(held, "withdraw", amount=35)
    assert end_hold(held, "capture") == OK
    assert run(held, "balance") == balance(0)
    assert history(held)[-1] == entry(5, "capture", -60, 0)
    assert available(held) == 0


@pytest.mark.parametrize("do", ["release", "capture"])
@pytest.mark.parametrize("number", [0, 2, True, 1.0, "1", None, [1]])
def test_unknown_hold(held, do, number):
    assert end_hold(held, do, number) == refused("unknown_hold")
    assert available(held) == 40


@pytest.mark.parametrize("first", ["release", "capture"])
@pytest.mark.parametrize("then", ["release", "capture"])
def test_ended_hold_is_unknown(held, first, then):
    end_hold(held, first)
    assert end_hold(held, then) == refused("unknown_hold")


def test_freeze_stops_capture_only(held):
    run(held, "freeze")
    assert end_hold(held, "capture") == refused("frozen")
    assert available(held) == 40
    assert hold(held, 40) == {"ok": True, "hold": 2}
    assert end_hold(held, "release", 2) == OK
    run(held, "unfreeze")
    assert end_hold(held, "capture") == OK


def test_account_with_hold_cannot_be_closed(bank):
    set_limit(bank, 10)
    hold(bank, 10)
    assert close(bank) == refused("not_empty")
    end_hold(bank, "release")
    assert close(bank) == OK


@pytest.mark.parametrize("command, code", [
    ({"do": "hold", "account": "eve", "amount": 0}, "bad_amount"),
    ({"do": "hold", "account": "eve", "amount": 1}, "unknown_account"),
    ({"do": "available", "account": "eve"}, "unknown_account"),
    ({"do": "hold", "account": "ann", "amount": 1}, "closed"),
    ({"do": "available", "account": "ann"}, "closed"),
])
def test_refused_hold_and_available(closed, command, code):
    assert closed.execute(command) == refused(code)


def test_bank_can_hold_any_amount(bank):
    assert hold(bank, 500, "bank") == {"ok": True, "hold": 1}
    assert available(bank, "bank") == -500
    assert run(bank, "withdraw", "bank", amount=5) == balance(-5)
    assert end_hold(bank, "capture") == OK
    assert run(bank, "balance", "bank") == balance(-505)


def test_holds_are_audited_but_available_is_not(bank):
    run(bank, "deposit", amount=2)
    hold(bank, 1)
    hold(bank, 1)
    available(bank)
    end_hold(bank, "release", 1)
    end_hold(bank, "capture", 2)
    assert audit(bank)[2:] == ["hold", "hold", "release", "capture"]


def test_available_counts_the_limit_also_of_bank(bank):
    set_limit(bank, 30)
    set_limit(bank, 20, "bank")
    assert available(bank) == 30
    assert available(bank, "bank") == 20


def undo(bank):
    return bank.execute({"do": "undo"})


def observe(bank):
    """Everything the reading commands show."""
    reads = [{"do": "audit"}, {"do": "accounts"}, {"do": "total"},
             {"do": "payments"}]
    reads += [{"do": do, "account": account}
              for do in ("balance", "history", "available")
              for account in ("ann", "bob", "cat", "bank")]
    return [bank.execute(command) for command in reads]


# Every command that changes the state, each building on those before it.
CHANGES = [
    {"do": "open", "account": "ann"},
    {"do": "open", "account": "bob"},
    {"do": "set_fee", "kind": "withdraw", "amount": 2},
    {"do": "set_fee", "kind": "transfer", "amount": 3},
    {"do": "deposit", "account": "ann", "amount": 100},
    {"do": "withdraw", "account": "ann", "amount": 10},
    {"do": "transfer", "from": "ann", "to": "bob", "amount": 20},
    {"do": "set_limit", "account": "bob", "limit": 50},
    {"do": "hold", "account": "ann", "amount": 15},
    {"do": "hold", "account": "bob", "amount": 5},
    {"do": "release", "hold": 2},
    {"do": "capture", "hold": 1},
    {"do": "freeze", "account": "ann"},
    {"do": "freeze", "account": "ann"},
    {"do": "unfreeze", "account": "ann"},
    {"do": "open", "account": "cat"},
    {"do": "close", "account": "cat"},
    {"do": "interest", "rate": 1000},
    {"do": "schedule", "from": "ann", "to": "bob", "amount": 1, "day": 2},
    {"do": "schedule", "from": "bob", "to": "ann", "amount": 999, "day": 2},
    {"do": "schedule", "from": "bob", "to": "ann", "amount": 1, "day": 3},
    {"do": "cancel_payment", "payment": 3},
    {"do": "next_day"},
]

# Their answers show the fees, holds, freezes and numbers that follow.
PROBES = [
    {"do": "open", "account": "cat"},
    {"do": "deposit", "account": "ann", "amount": 1},
    {"do": "withdraw", "account": "ann", "amount": 1},
    {"do": "transfer", "from": "bob", "to": "ann", "amount": 1},
    {"do": "hold", "account": "ann", "amount": 1},
    {"do": "release", "hold": 1},
    {"do": "release", "hold": 2},
    {"do": "schedule", "from": "ann", "to": "bob", "amount": 1, "day": 9},
    {"do": "cancel_payment", "payment": 1},
    {"do": "next_day"},
]


def after(commands):
    bank = Bank()
    for command in commands:
        assert bank.execute(command)["ok"], command
    return bank


def probe(bank):
    answers = [bank.execute(command) for command in PROBES]
    return answers + observe(bank)


@pytest.mark.parametrize("kept", range(len(CHANGES)))
def test_undo_is_as_if_the_commands_were_never_given(kept):
    bank = after(CHANGES)
    for _ in CHANGES[kept:]:
        assert undo(bank) == {"ok": True}
    assert observe(bank) == observe(after(CHANGES[:kept]))
    assert probe(bank) == probe(after(CHANGES[:kept]))


def test_nothing_to_undo_at_the_start():
    bank = Bank()
    assert undo(bank) == refused("nothing_to_undo")
    bank.execute({"do": "open", "account": "ann"})
    assert undo(bank) == {"ok": True}
    assert undo(bank) == refused("nothing_to_undo")


def test_undo_passes_over_reading_and_refused_commands(bank):
    run(bank, "deposit", amount=5)
    run(bank, "balance")
    run(bank, "withdraw", amount=6)
    assert undo(bank) == {"ok": True}
    assert run(bank, "balance") == balance(0)
    assert bank.execute({"do": "audit"}) == {"ok": True, "commands": ["open"]}


def test_undo_takes_back_a_change_of_a_frozen_account(bank):
    run(bank, "deposit", amount=5)
    run(bank, "freeze")
    undo(bank)
    undo(bank)
    assert run(bank, "balance") == balance(0)


def test_undo_is_not_disturbed_by_a_reused_command():
    bank = Bank()
    command = {"do": "open", "account": "ann"}
    bank.execute(command)
    command["account"] = "bob"
    bank.execute(command)
    undo(bank)
    assert run(bank, "balance") == balance(0)
    assert run(bank, "balance", "bob") == refused("unknown_account")


def batch(bank, *commands):
    return bank.execute({"do": "batch", "commands": list(commands)})


def deposit_of(amount, account="ann"):
    return {"do": "deposit", "account": account, "amount": amount}


def refused_at(code, position):
    return {**refused(code), "at": position}


def test_batch_runs_in_order_and_answers_each_result(bank):
    assert batch(
        bank,
        {"do": "open", "account": "bob"},
        deposit_of(10),
        {"do": "transfer", "from": "ann", "to": "bob", "amount": 4},
        {"do": "audit"},
    ) == {"ok": True, "results": [
        {"ok": True}, balance(10), {"ok": True},
        {"ok": True, "commands": ["open"]},
    ]}
    assert history(bank) == [
        entry(1, "deposit", 10, 10), entry(2, "transfer", -4, 6)]
    assert audit(bank) == ["open", "batch"]


@pytest.mark.parametrize("command, code", [
    ({"do": "withdraw", "account": "ann", "amount": 200}, "insufficient"),
    (deposit_of(0), "bad_amount"),
    (deposit_of(1, "eve"), "unknown_account"),
    ({"do": "nothing"}, "unknown_command"),
])
def test_refused_batch_changes_nothing(with_fees, command, code):
    before = observe(with_fees)
    answer = batch(
        with_fees,
        {"do": "open", "account": "cat"},
        {"do": "set_fee", "kind": "withdraw", "amount": 9},
        {"do": "hold", "account": "ann", "amount": 1},
        {"do": "withdraw", "account": "ann", "amount": 1},
        command,
    )
    assert answer == refused_at(code, 4)
    assert observe(with_fees) == before
    assert probe(with_fees) == probe(after_with_fees())


def after_with_fees():
    """A bank in the state of the with_fees fixture."""
    return after([
        {"do": "open", "account": "ann"},
        {"do": "open", "account": "bob"},
        deposit_of(100),
        {"do": "set_fee", "kind": "withdraw", "amount": 25},
        {"do": "set_fee", "kind": "transfer", "amount": 10},
    ])


def test_batch_stops_at_the_first_refused_command(bank):
    assert batch(bank, deposit_of(0), deposit_of(1, "eve")) == refused_at(
        "bad_amount", 0)


def test_money_from_a_later_command_does_not_count(bank):
    withdrawal = {"do": "withdraw", "account": "ann", "amount": 1}
    assert batch(bank, withdrawal, deposit_of(5)) == refused_at(
        "insufficient", 0)


@pytest.mark.parametrize("inner", [
    {"do": "undo"}, {"do": "batch", "commands": []}])
def test_batch_with_batch_or_undo_is_refused_as_a_whole(inner):
    bank = Bank()
    assert batch(bank, deposit_of(0), inner) == refused("bad_command")
    assert audit(bank) == []


def test_one_undo_takes_back_a_whole_batch(bank):
    batch(bank, deposit_of(5), deposit_of(6))
    assert undo(bank) == {"ok": True}
    assert history(bank) == []
    assert audit(bank) == ["open"]


@pytest.mark.parametrize("commands", [[], [{"do": "total"}]])
def test_batch_without_changes_is_listed(bank, commands):
    assert batch(bank, *commands)["ok"]
    assert audit(bank) == ["open", "batch"]


def test_undo_is_not_disturbed_by_a_reused_batch(bank):
    command = deposit_of(5)
    batch(bank, command)
    command["amount"] = 9
    run(bank, "deposit", amount=1)
    undo(bank)
    assert run(bank, "balance") == balance(5)


def interest(bank, rate):
    return bank.execute({"do": "interest", "rate": rate})


def paid(cents):
    return {"ok": True, "paid": cents}


def fund(bank, account, cents):
    run(bank, "open", account)
    if cents:
        run(bank, "deposit", account, amount=cents)


def test_interest_is_paid_out_of_bank_in_list_order(bank):
    fund(bank, "carl", 1000)
    fund(bank, "Bob", 2000)
    run(bank, "deposit", amount=10000)
    assert interest(bank, 150) == paid(195)
    assert history(bank, "bank") == [entry(4, "interest", -195, -195)]
    assert history(bank, "ann") == [
        entry(3, "deposit", 10000, 10000), entry(5, "interest", 150, 10150)]
    assert history(bank, "Bob")[-1] == entry(6, "interest", 30, 2030)
    assert history(bank, "carl")[-1] == entry(7, "interest", 15, 1015)


@pytest.mark.parametrize("cents, rate, share", [
    (50, 100, 0), (150, 100, 2), (250, 100, 2), (350, 100, 4),
    (49, 100, 0), (51, 100, 1), (251, 100, 3), (1, 20000, 2),
    (10**20 + 50, 100, 10**18),
])
def test_interest_rounds_half_to_even(bank, cents, rate, share):
    run(bank, "deposit", amount=cents)
    assert interest(bank, rate) == paid(share)
    assert run(bank, "balance") == balance(cents + share)


def test_each_share_is_rounded_alone(bank):
    run(bank, "deposit", amount=50)
    fund(bank, "bob", 50)
    assert interest(bank, 100) == paid(0)
    assert history(bank, "bank") == []
    assert audit(bank)[-1] == "interest"


def test_interest_skips_empty_negative_frozen_and_bank(bank):
    fund(bank, "empty", 0)
    fund(bank, "debtor", 0)
    set_limit(bank, 100, "debtor")
    run(bank, "withdraw", "debtor", amount=100)
    fund(bank, "iced", 1000)
    run(bank, "freeze", "iced")
    run(bank, "deposit", "bank", amount=1000)
    assert interest(bank, 1000) == paid(0)
    assert run(bank, "balance", "bank") == balance(1000)
    assert run(bank, "balance", "iced") == balance(1000)
    assert run(bank, "balance", "debtor") == balance(-100)


def test_interest_counts_held_money(bank):
    run(bank, "deposit", amount=1000)
    hold(bank, 1000)
    assert interest(bank, 1000) == paid(100)
    assert available(bank) == 100


@pytest.mark.parametrize("rate", [0, -1, 1.5, 150.0, True, "150", None, [1]])
def test_bad_rate(bank, rate):
    run(bank, "freeze", "bank")
    run(bank, "deposit", amount=1000)
    assert interest(bank, rate) == refused("bad_amount")


def test_frozen_bank_cannot_pay_interest(bank):
    run(bank, "deposit", amount=1000)
    run(bank, "freeze", "bank")
    assert interest(bank, 100) == refused("frozen")
    assert run(bank, "balance") == balance(1000)
    assert audit(bank)[-1] == "freeze"
    assert interest(bank, 1) == paid(0)


def test_interest_in_a_batch_can_be_undone(bank):
    run(bank, "deposit", amount=1000)
    command = {"do": "interest", "rate": 100}
    assert batch(bank, command, command) == {
        "ok": True, "results": [paid(10), paid(10)]}
    undo(bank)
    assert run(bank, "balance") == balance(1000)
    assert history(bank, "bank") == []


def next_day(bank):
    return bank.execute({"do": "next_day"})


def day_answer(day, *failed):
    return {"ok": True, "day": day, "failed": [
        {"payment": number, "error": code} for number, code in failed]}


def daily_limit(bank, amount, account="ann"):
    return run(bank, "set_daily_limit", account, amount=amount)


def over():
    return refused("over_daily_limit")


def test_days_count_up_from_the_first(bank):
    assert next_day(bank) == day_answer(2)
    assert next_day(bank) == day_answer(3)


def test_entries_carry_the_day_they_were_written(bank):
    run(bank, "deposit", amount=5)
    next_day(bank)
    run(bank, "deposit", amount=5)
    assert history(bank) == [entry(1, "deposit", 5, 5),
                             entry(2, "deposit", 5, 10, day=2)]


def test_daily_limit_covers_all_money_leaving_in_a_day(two_accounts):
    assert daily_limit(two_accounts, 60) == {"ok": True}
    run(two_accounts, "withdraw", amount=20)
    transfer(two_accounts, "ann", "bob", 20)
    hold(two_accounts, 30)
    assert end_hold(two_accounts, "capture") == over()
    assert run(two_accounts, "withdraw", amount=21) == over()
    assert run(two_accounts, "withdraw", amount=20) == balance(40)
    next_day(two_accounts)
    assert end_hold(two_accounts, "capture") == {"ok": True}
    assert run(two_accounts, "withdraw", amount=31) == over()


def test_money_that_left_before_the_limit_was_set_counts(two_accounts):
    run(two_accounts, "withdraw", amount=50)
    assert daily_limit(two_accounts, 10) == {"ok": True}
    assert run(two_accounts, "withdraw", amount=1) == over()
    assert run(two_accounts, "deposit", amount=5) == balance(55)
    assert daily_limit(two_accounts, 51) == {"ok": True}
    assert run(two_accounts, "withdraw", amount=1) == balance(54)


def test_fees_do_not_count_towards_the_daily_limit(with_fees):
    daily_limit(with_fees, 50)
    assert run(with_fees, "withdraw", amount=50) == balance(25)


def test_no_limit_after_null(two_accounts):
    daily_limit(two_accounts, 0)
    assert run(two_accounts, "withdraw", amount=1) == over()
    assert daily_limit(two_accounts, None) == {"ok": True}
    assert run(two_accounts, "withdraw", amount=100) == balance(0)


def test_over_daily_limit_comes_between_frozen_and_insufficient(bank):
    daily_limit(bank, 0)
    assert run(bank, "withdraw", amount=1) == over()
    run(bank, "freeze")
    assert run(bank, "withdraw", amount=1) == refused("frozen")


@pytest.mark.parametrize("amount", [-1, 1.0, True, "5"])
def test_bad_daily_limit(bank, amount):
    assert daily_limit(bank, amount, "eve") == refused("bad_amount")


def test_refused_daily_limits(two_accounts):
    assert daily_limit(two_accounts, None, "eve") == refused("unknown_account")
    assert daily_limit(two_accounts, 5, "bank") == refused("reserved")
    close(two_accounts, "bob")
    assert daily_limit(two_accounts, 5, "bob") == refused("closed")


def test_bank_has_no_daily_limit(bank):
    daily_limit(bank, 5, "bank")
    assert run(bank, "withdraw", "bank", amount=100) == balance(-100)


def test_batch_counts_together_and_refused_one_counts_nothing(two_accounts):
    daily_limit(two_accounts, 50)
    withdraw = {"do": "withdraw", "account": "ann", "amount": 30}
    assert batch(two_accounts, withdraw, withdraw) == {**over(), "at": 1}
    assert run(two_accounts, "withdraw", amount=50) == balance(50)


def test_undo_takes_back_day_limit_and_what_left(two_accounts):
    daily_limit(two_accounts, 50)
    run(two_accounts, "withdraw", amount=50)
    next_day(two_accounts)
    undo(two_accounts)
    assert run(two_accounts, "withdraw", amount=1) == over()
    undo(two_accounts)
    assert run(two_accounts, "withdraw", amount=50) == balance(50)
    undo(two_accounts)
    undo(two_accounts)
    assert run(two_accounts, "withdraw", amount=100) == balance(0)


def test_days_and_daily_limits_are_audited(bank):
    next_day(bank)
    daily_limit(bank, 5)
    assert audit(bank)[-2:] == ["next_day", "set_daily_limit"]


def schedule(bank, day, amount=10, source="ann", target="bob"):
    return bank.execute({"do": "schedule", "from": source, "to": target,
                         "amount": amount, "day": day})


def cancel(bank, number):
    return bank.execute({"do": "cancel_payment", "payment": number})


def payments(bank):
    answer = bank.execute({"do": "payments"})
    assert answer["ok"]
    return answer["payments"]


def planned(number, day, amount=10, source="ann", target="bob"):
    return {"payment": number, "from": source, "to": target,
            "amount": amount, "day": day}


def numbered(number):
    return {"ok": True, "payment": number}


def test_payments_are_numbered_and_listed_by_day_then_number(two_accounts):
    assert schedule(two_accounts, 3) == numbered(1)
    assert schedule(two_accounts, 2) == numbered(2)
    assert schedule(two_accounts, 3) == numbered(3)
    assert payments(two_accounts) == [
        planned(2, 2), planned(1, 3), planned(3, 3)]
    assert_balances(two_accounts, 100, 0)


@pytest.mark.parametrize("day", [0, 1, 2.0, True, "3", None])
def test_day_must_be_later_than_today(two_accounts, day):
    assert schedule(two_accounts, day) == refused("bad_day")
    assert schedule(two_accounts, 2) == numbered(1)


@pytest.mark.parametrize("day, amount, source, target, code", [
    (1, 0, "eve", "eve", "bad_amount"),
    (1, 5, "eve", "eve", "bad_day"),
    (2, 5, "ann", "eve", "unknown_account"),
    (2, 5, "eve", "bob", "unknown_account"),
    (2, 5, "ann", "ann", "same_account"),
    (2, 5, "ann", "cat", "closed"),
    (2, 5, "cat", "ann", "closed"),
])
def test_refused_schedule(two_accounts, day, amount, source, target, code):
    run(two_accounts, "open", "cat")
    close(two_accounts, "cat")
    assert schedule(
        two_accounts, day, amount, source, target) == refused(code)
    assert payments(two_accounts) == []


def test_frozen_and_money_do_not_matter_when_scheduling(two_accounts):
    run(two_accounts, "freeze")
    daily_limit(two_accounts, 0)
    assert schedule(two_accounts, 2, amount=1000) == numbered(1)


def test_cancelled_payment_does_not_run(two_accounts):
    schedule(two_accounts, 2)
    assert cancel(two_accounts, 1) == {"ok": True}
    assert cancel(two_accounts, 1) == refused("unknown_payment")
    assert schedule(two_accounts, 2) == numbered(2)
    cancel(two_accounts, 2)
    assert next_day(two_accounts) == day_answer(2)
    assert_balances(two_accounts, 100, 0)


@pytest.mark.parametrize("number", [0, 2, True, 1.0, "1", [1]])
def test_unknown_payment(two_accounts, number):
    schedule(two_accounts, 2)
    assert cancel(two_accounts, number) == refused("unknown_payment")


def test_payment_runs_on_its_day_like_a_transfer(with_fees):
    schedule(with_fees, 3, amount=20)
    assert next_day(with_fees) == day_answer(2)
    assert_balances(with_fees, 100, 0)
    assert next_day(with_fees) == day_answer(3)
    assert_balances(with_fees, 70, 20)
    assert history(with_fees)[1:] == [
        entry(2, "transfer", -20, 80, day=3),
        entry(4, "fee", -10, 70, day=3)]
    assert payments(with_fees) == []
    assert cancel(with_fees, 1) == refused("unknown_payment")
    assert audit(with_fees)[-3:] == ["schedule", "next_day", "next_day"]


def test_payments_run_by_number_and_refused_ones_are_dropped(two_accounts):
    schedule(two_accounts, 2, amount=60)
    schedule(two_accounts, 2, amount=60)
    schedule(two_accounts, 2, amount=40)
    assert next_day(two_accounts) == day_answer(2, (2, "insufficient"))
    assert_balances(two_accounts, 0, 100)
    assert payments(two_accounts) == []
    run(two_accounts, "deposit", amount=100)
    assert next_day(two_accounts) == day_answer(3)
    assert_balances(two_accounts, 100, 100)


def test_each_refusal_of_a_payment_is_reported(two_accounts):
    for name in ("cat", "dan", "eve"):
        run(two_accounts, "open", name)
        run(two_accounts, "deposit", name, amount=50)
    schedule(two_accounts, 2, source="cat")
    schedule(two_accounts, 2, source="dan")
    schedule(two_accounts, 2, target="eve")
    run(two_accounts, "freeze", "cat")
    daily_limit(two_accounts, 5, "dan")
    run(two_accounts, "withdraw", "eve", amount=50)
    close(two_accounts, "eve")
    assert next_day(two_accounts) == day_answer(
        2, (1, "frozen"), (2, "over_daily_limit"), (3, "closed"))


def test_payment_counts_towards_the_limit_of_its_day(two_accounts):
    daily_limit(two_accounts, 30)
    run(two_accounts, "withdraw", amount=30)
    schedule(two_accounts, 2, amount=20)
    assert next_day(two_accounts) == day_answer(2)
    assert run(two_accounts, "withdraw", amount=11) == over()


def test_undo_takes_back_next_day_with_its_payments(two_accounts):
    schedule(two_accounts, 2)
    next_day(two_accounts)
    assert undo(two_accounts) == {"ok": True}
    assert_balances(two_accounts, 100, 0)
    assert payments(two_accounts) == [planned(1, 2)]
    assert undo(two_accounts) == {"ok": True}
    assert schedule(two_accounts, 2) == numbered(1)


def test_payments_in_a_batch(two_accounts):
    plan = {"do": "schedule", "from": "ann", "to": "bob", "amount": 10,
            "day": 2}
    assert batch(two_accounts, plan, {"do": "next_day"}, plan) == {
        **refused("bad_day"), "at": 2}
    assert payments(two_accounts) == []
    assert batch(two_accounts, plan, {"do": "next_day"}) == {
        "ok": True, "results": [numbered(1), day_answer(2)]}
    assert_balances(two_accounts, 90, 10)
