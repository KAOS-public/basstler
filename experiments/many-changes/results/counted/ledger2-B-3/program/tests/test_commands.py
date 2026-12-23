import pytest

from bank import Bank
from commands import execute
from errors import Refused


@pytest.fixture
def bank():
    bank = Bank()
    execute(bank, {"do": "open", "account": "ann"})
    return bank


def send(bank, do, account="ann", **rest):
    return execute(bank, {"do": do, "account": account, **rest})


def refused(code):
    return {"ok": False, "error": code}


def accepted(balance):
    return {"ok": True, "balance": balance}


def test_open_starts_at_zero(bank):
    assert send(bank, "open", "bob") == {"ok": True}
    assert send(bank, "balance", "bob") == accepted(0)


def test_open_taken_name_keeps_the_money(bank):
    send(bank, "deposit", amount=5)
    assert send(bank, "open", " ann ") == refused("exists")
    assert send(bank, "balance") == accepted(5)


def test_deposit_and_withdraw(bank):
    assert send(bank, "deposit", amount=500) == accepted(500)
    assert send(bank, "withdraw", amount=200) == {**accepted(300), "left": 300}
    assert send(bank, "withdraw", amount=301) == refused("insufficient")
    assert send(bank, "withdraw", amount=300) == {**accepted(0), "left": 0}


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
@pytest.mark.parametrize("value", [0, -1, 1.5, 5.0, True, False, "5", None, [1]])
def test_bad_amount(bank, do, value):
    assert send(bank, do, amount=value) == refused("bad_amount")
    assert send(bank, do, "nobody", amount=value) == refused("bad_amount")
    assert send(bank, "balance") == accepted(0)


@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_open_bad_name(bank, name):
    assert send(bank, "open", name) == refused("bad_name")
    assert send(bank, "balance", name) == refused("unknown_account")


def test_open_trims_and_allows_twelve_characters(bank):
    assert send(bank, "open", "  " + "a" * 12 + " \t") == {"ok": True}
    assert send(bank, "balance", "a" * 12) == accepted(0)


@pytest.mark.parametrize("name", [" ann ", "Ann", "", "a" * 13])
@pytest.mark.parametrize(
    "do, extra",
    [("balance", {}), ("deposit", {"amount": 1}), ("withdraw", {"amount": 1}),
     ("freeze", {}), ("unfreeze", {})],
)
def test_lookup_takes_the_name_as_it_is(bank, do, extra, name):
    assert send(bank, do, name, **extra) == refused("unknown_account")


@pytest.mark.parametrize(
    "request_",
    [{"do": "shut"}, {"do": "Open"}, {"do": ["open"]}, {}, [], None, 5,
     {"do": "x", "account": "", "amount": 0}],
)
def test_unknown_command(bank, request_):
    assert execute(bank, request_) == refused("unknown_command")


def transfer(bank, source="ann", target="bob", amount=1):
    request = {"do": "transfer", "from": source, "to": target, "amount": amount}
    return execute(bank, request)


@pytest.fixture
def two(bank):
    send(bank, "open", "bob")
    send(bank, "deposit", amount=500)
    return bank


def balances(bank):
    return [send(bank, "balance", name)["balance"] for name in ("ann", "bob")]


def test_transfer_moves_money_and_answers_what_is_left(two):
    assert transfer(two, amount=100) == {"ok": True, "left": 400}
    assert balances(two) == [400, 100]
    assert transfer(two, amount=400) == {"ok": True, "left": 0}
    assert balances(two) == [0, 500]


@pytest.mark.parametrize(
    "source, target, amount, code",
    [
        ("ann", "bob", 501, "insufficient"),
        ("ann", "ann", 1, "same_account"),
        ("ann", "ann", 501, "same_account"),
        ("ann", "ann", 0, "bad_amount"),
        ("nobody", "bob", 0, "bad_amount"),
        ("nobody", "nobody", 1, "unknown_account"),
        ("nobody", "bob", 1, "unknown_account"),
        ("ann", "nobody", 501, "unknown_account"),
        (" ann ", "bob", 1, "unknown_account"),
        ("ann", " bob ", 1, "unknown_account"),
        ("ann", "", 1, "unknown_account"),
        ("a" * 13, "bob", 1, "unknown_account"),
    ],
)
def test_refused_transfer(two, source, target, amount, code):
    assert transfer(two, source, target, amount) == refused(code)
    assert balances(two) == [500, 0]


def entry(number, kind, amount, balance):
    return {"number": number, "kind": kind, "amount": amount, "balance": balance,
            "day": 1}


def entries(bank, name="ann", **rest):
    answer = send(bank, "history", name, **rest)
    assert answer["ok"] is True
    return answer["entries"]


def test_history_of_a_new_account_is_empty(bank):
    assert send(bank, "history") == {"ok": True, "entries": []}


def test_history_records_every_change_numbered_over_all_accounts(two):
    send(two, "withdraw", amount=100)
    transfer(two, amount=50)
    send(two, "deposit", "bob", amount=7)
    assert entries(two) == [
        entry(1, "deposit", 500, 500),
        entry(2, "withdraw", -100, 400),
        entry(3, "transfer", -50, 350),
    ]
    assert entries(two, "bob") == [
        entry(4, "transfer", 50, 50),
        entry(5, "deposit", 7, 57),
    ]


def test_refused_commands_record_nothing_and_use_no_number(two):
    send(two, "withdraw", amount=501)
    send(two, "deposit", amount=0)
    transfer(two, amount=501)
    transfer(two, target="ann")
    transfer(two, target="nobody")
    send(two, "deposit", "bob", amount=1)
    assert entries(two) == [entry(1, "deposit", 500, 500)]
    assert entries(two, "bob") == [entry(2, "deposit", 1, 1)]


def test_change_of_zero_is_not_recorded(bank):
    bank.deposit("ann", 0, kind="deposit")
    send(bank, "deposit", amount=1)
    assert entries(bank) == [entry(1, "deposit", 1, 1)]


@pytest.mark.parametrize("first, count", [(1, 1), (2, 2), (3, 3), (10**30, 3)])
def test_history_first_keeps_the_oldest(bank, first, count):
    for _ in range(3):
        send(bank, "deposit", amount=1)
    assert entries(bank, first=first) == entries(bank)[:count]
    assert len(entries(bank)) == 3


@pytest.mark.parametrize("value", [0, -1, 1.0, True, "1", None, [1]])
def test_history_bad_first(bank, value):
    assert send(bank, "history", first=value) == refused("bad_amount")
    assert send(bank, "history", "nobody", first=value) == refused("bad_amount")


@pytest.mark.parametrize("name", ["nobody", " ann ", "", "a" * 13])
def test_history_unknown_account(bank, name):
    assert send(bank, "history", name) == refused("unknown_account")


def test_first_is_ignored_where_there_is_no_list(bank):
    assert send(bank, "balance", first=0) == accepted(0)
    assert send(bank, "deposit", amount=1, first=0) == accepted(1)


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
def test_freeze_and_unfreeze_may_be_repeated(bank, do):
    assert send(bank, do) == {"ok": True}
    assert send(bank, do) == {"ok": True}


def test_one_unfreeze_undoes_repeated_freezes(bank):
    send(bank, "freeze")
    send(bank, "freeze")
    send(bank, "unfreeze")
    assert send(bank, "deposit", amount=1) == accepted(1)


@pytest.mark.parametrize("amount", [1, 501])
def test_nothing_is_taken_out_of_a_frozen_account(two, amount):
    send(two, "freeze")
    assert send(two, "withdraw", amount=amount) == refused("frozen")
    assert transfer(two, amount=amount) == refused("frozen")
    assert balances(two) == [500, 0]
    assert entries(two) == [entry(1, "deposit", 500, 500)]
    send(two, "unfreeze")
    assert transfer(two) == {"ok": True, "left": 499}


def test_money_reaches_a_frozen_account(two):
    send(two, "freeze")
    send(two, "freeze", "bob")
    assert send(two, "deposit", amount=1) == accepted(501)
    send(two, "unfreeze")
    assert transfer(two, amount=2) == {"ok": True, "left": 499}
    assert balances(two) == [499, 2]


def test_undo_takes_back_money_that_reached_a_frozen_account(two):
    send(two, "freeze")
    send(two, "deposit", amount=1)
    assert execute(two, {"do": "undo"}) == {"ok": True}
    assert balances(two) == [500, 0]
    assert send(two, "withdraw", amount=1) == refused("frozen")


def test_earlier_errors_come_before_frozen(two):
    send(two, "freeze")
    assert send(two, "deposit", amount=0) == refused("bad_amount")
    assert send(two, "open") == refused("exists")
    assert transfer(two, target="ann") == refused("same_account")
    assert transfer(two, target="nobody") == refused("unknown_account")


def test_everything_else_works_on_a_frozen_account(two):
    send(two, "freeze")
    assert send(two, "balance") == accepted(500)
    assert entries(two) == [entry(1, "deposit", 500, 500)]
    assert send(two, "deposit", "bob", amount=1) == accepted(1)


def test_no_taking_out_can_get_past_the_freeze(bank):
    send(bank, "freeze")
    with pytest.raises(Refused):
        bank._change("ann", -1, kind="later")
    assert bank._change("ann", 0, kind="later") == 0
    assert bank._change("ann", 1, kind="later") == 1


def set_limit(bank, limit, name="ann"):
    return send(bank, "set_limit", name, limit=limit)


def before(value):
    return {"ok": True, "before": value}


def test_set_limit_answers_the_limit_valid_until_then(bank):
    assert set_limit(bank, 300) == before(0)
    assert set_limit(bank, 300) == before(300)
    assert set_limit(bank, 0) == before(300)
    assert set_limit(bank, 10**30) == before(0)


def test_withdraw_down_to_the_limit(bank):
    set_limit(bank, 300)
    assert send(bank, "withdraw", amount=100) == {**accepted(-100), "left": 200}
    assert send(bank, "withdraw", amount=201) == refused("insufficient")
    assert send(bank, "withdraw", amount=200) == {**accepted(-300), "left": 0}
    assert send(bank, "deposit", amount=1) == accepted(-299)
    assert entries(bank)[0] == entry(1, "withdraw", -100, -100)


def test_transfer_down_to_the_limit_of_the_source(two):
    set_limit(two, 300)
    set_limit(two, 1000, "bob")
    assert transfer(two, amount=801) == refused("insufficient")
    assert transfer(two, amount=800) == {"ok": True, "left": 0}
    assert balances(two) == [-300, 800]


def test_limit_too_low_for_the_balance_changes_nothing(bank):
    set_limit(bank, 300)
    send(bank, "withdraw", amount=200)
    assert set_limit(bank, 199) == refused("insufficient")
    assert set_limit(bank, 0) == refused("insufficient")
    assert set_limit(bank, 200) == before(300)
    assert send(bank, "balance") == accepted(-200)


@pytest.mark.parametrize("value", [-1, 1.5, 5.0, True, False, "5", None, [1]])
def test_bad_limit(bank, value):
    assert set_limit(bank, value) == refused("bad_amount")
    assert set_limit(bank, value, "nobody") == refused("bad_amount")
    assert set_limit(bank, 0) == before(0)


@pytest.mark.parametrize("name", ["nobody", " ann ", "", "a" * 13])
def test_set_limit_unknown_account(bank, name):
    assert set_limit(bank, 1, name) == refused("unknown_account")


def test_set_limit_works_on_a_frozen_account(bank):
    set_limit(bank, 5)
    send(bank, "withdraw", amount=5)
    send(bank, "freeze")
    assert set_limit(bank, 4) == refused("insufficient")
    assert set_limit(bank, 9) == before(5)
    assert send(bank, "withdraw", amount=1) == refused("frozen")


def audit(bank, **rest):
    return execute(bank, {"do": "audit", **rest})


def listed(*names):
    return {"ok": True, "commands": list(names)}


def test_audit_of_a_new_bank_is_empty():
    assert audit(Bank()) == listed()


def test_audit_lists_accepted_changing_commands_oldest_first(two):
    send(two, "withdraw", amount=1)
    transfer(two)
    send(two, "freeze")
    send(two, "freeze")
    send(two, "unfreeze")
    set_limit(two, 0)
    assert audit(two) == listed(
        "open", "open", "deposit", "withdraw", "transfer",
        "freeze", "freeze", "unfreeze", "set_limit",
    )


def test_audit_leaves_out_reading_and_refused_commands(bank):
    send(bank, "balance")
    send(bank, "history")
    audit(bank)
    send(bank, "open")
    send(bank, "withdraw", amount=1)
    send(bank, "deposit", amount=0)
    execute(bank, {"do": "shut"})
    assert audit(bank) == listed("open")


def test_audit_first_keeps_the_oldest(bank):
    send(bank, "deposit", amount=1)
    assert audit(bank, first=1) == listed("open")
    assert audit(bank, first=10**30) == listed("open", "deposit")
    assert audit(bank) == listed("open", "deposit")


@pytest.mark.parametrize("value", [0, -1, 1.0, True, "1", None])
def test_audit_bad_first(bank, value):
    assert audit(bank, first=value) == refused("bad_amount")


def set_fee(bank, rate, kind="withdraw"):
    return execute(bank, {"do": "set_fee", "kind": kind, "rate": rate})


@pytest.mark.parametrize("kind", ["withdraw", "transfer"])
def test_set_fee_answers_the_rate_valid_until_then(bank, kind):
    assert set_fee(bank, 50, kind) == before(0)
    assert set_fee(bank, 50, kind) == before(50)
    assert set_fee(bank, 0, kind) == before(50)
    assert audit(bank) == listed("open", "set_fee", "set_fee", "set_fee")


@pytest.mark.parametrize("value", [-1, 1.5, 5.0, True, "5", None, [1]])
def test_bad_rate(bank, value):
    assert set_fee(bank, value) == refused("bad_amount")
    assert set_fee(bank, 0) == before(0)


@pytest.mark.parametrize("kind", ["deposit", "Withdraw", "", None, ["withdraw"]])
def test_fee_of_no_such_kind(bank, kind):
    assert set_fee(bank, -1, kind) == refused("unknown_command")
    assert audit(bank) == listed("open")


def test_bank_exists_from_the_start():
    bank = Bank()
    assert send(bank, "balance", "bank") == accepted(0)
    assert entries(bank, "bank") == []
    assert send(bank, "open", " bank ") == refused("exists")
    assert audit(bank) == listed()


def test_bank_never_runs_out_and_pays_no_fee(two):
    set_fee(two, 100)
    set_fee(two, 100, "transfer")
    huge = 10**30
    assert send(two, "withdraw", "bank", amount=huge) == {
        **accepted(-huge), "left": None}
    assert transfer(two, "bank", "bob", 500) == {"ok": True, "left": None}
    assert set_limit(two, 0, "bank") == before(0)
    assert send(two, "balance", "bank") == accepted(-huge - 500)
    assert [e["kind"] for e in entries(two, "bank")] == ["withdraw", "transfer"]


def test_withdraw_takes_the_fee_rounded_up(two):
    set_fee(two, 50)
    answer = send(two, "withdraw", amount=201)
    assert answer == {**accepted(297), "left": 297}
    assert entries(two)[1:] == [
        entry(2, "withdraw", -201, 299), entry(3, "fee", -2, 297)]
    assert entries(two, "bank") == [entry(4, "fee", 2, 2)]


def test_transfer_to_bank_records_the_fee_last(two):
    set_fee(two, 1000, "transfer")
    assert transfer(two, target="bank", amount=100) == {"ok": True, "left": 390}
    assert entries(two)[1:] == [
        entry(2, "transfer", -100, 400), entry(4, "fee", -10, 390)]
    assert entries(two, "bank") == [
        entry(3, "transfer", 100, 100), entry(5, "fee", 10, 110)]


@pytest.mark.parametrize("do", ["withdraw", "transfer"])
def test_amount_and_fee_must_both_be_covered(two, do):
    set_fee(two, 2500, do)
    request = {"account": "ann", "from": "ann", "to": "bob"}
    short = execute(two, {"do": do, "amount": 401, **request})
    assert short == refused("insufficient")
    assert balances(two) == [500, 0]
    assert execute(two, {"do": do, "amount": 400, **request})["left"] == 0


def test_frozen_bank_gets_fees_but_pays_nothing(two):
    send(two, "freeze", "bank")
    set_fee(two, 1)
    set_fee(two, 1, "transfer")
    assert send(two, "withdraw", amount=1)["ok"] is True
    assert transfer(two)["ok"] is True
    assert balances(two) == [496, 1]
    assert send(two, "balance", "bank") == accepted(2)
    assert send(two, "withdraw", "bank", amount=1) == refused("frozen")
    assert transfer(two, source="bank", target="ann") == refused("frozen")


def ask(bank, do, **rest):
    return execute(bank, {"do": do, **rest})


def account(name, balance):
    return {"account": name, "balance": balance}


def test_accounts_and_total_of_a_new_bank():
    bank = Bank()
    assert ask(bank, "accounts") == {"ok": True, "accounts": [account("bank", 0)]}
    assert ask(bank, "total") == {"ok": True, "total": 0}


def test_accounts_lists_every_account_with_its_balance(two):
    send(two, "freeze")
    set_limit(two, 100, "bob")
    send(two, "withdraw", "bob", amount=40)
    send(two, "withdraw", "bank", amount=7)
    assert ask(two, "accounts")["accounts"] == [
        account("bank", -7), account("ann", 500), account("bob", -40)]
    assert ask(two, "total") == {"ok": True, "total": 453}


def test_accounts_list_bank_first_then_by_name_ignoring_case():
    bank = Bank()
    for name in ["bob", "ann", "Zed", "Ann", "_x", "Émil", "émil", "Bank"]:
        send(bank, "open", name)
    names = [item["account"] for item in ask(bank, "accounts")["accounts"]]
    assert names == ["bank", "_x", "Ann", "ann", "Bank", "bob", "Zed", "Émil", "émil"]


def test_accounts_first_keeps_the_start_of_the_sorted_list(two):
    assert ask(two, "accounts", first=2)["accounts"] == [
        account("bank", 0), account("ann", 500)]
    assert len(ask(two, "accounts", first=10**30)["accounts"]) == 3


@pytest.mark.parametrize("value", [0, -1, 1.0, True, "1", None])
def test_accounts_bad_first(bank, value):
    assert ask(bank, "accounts", first=value) == refused("bad_amount")
    assert ask(bank, "total", first=value) == {"ok": True, "total": 0}


def test_accounts_and_total_are_not_audited(bank):
    ask(bank, "accounts")
    ask(bank, "total")
    assert audit(bank) == listed("open")


def close(bank, account="ann"):
    return send(bank, "close", account)


@pytest.fixture
def closed(two):
    """`ann` has a history and is closed; `bob` is open with money."""
    transfer(two, amount=500)
    assert close(two) == {"ok": True}
    send(two, "deposit", "bob", amount=10)
    return two


def test_closed_account_still_answers_balance_and_history(closed):
    assert send(closed, "balance") == accepted(0)
    assert entries(closed) == [
        entry(1, "deposit", 500, 500),
        entry(2, "transfer", -500, 0),
    ]


@pytest.mark.parametrize(
    "do, extra",
    [("deposit", {"amount": 1}), ("withdraw", {"amount": 1}), ("freeze", {}),
     ("unfreeze", {}), ("set_limit", {"limit": 5}), ("close", {})],
)
def test_other_commands_refuse_a_closed_account(closed, do, extra):
    audit = execute(closed, {"do": "audit"})
    assert send(closed, do, **extra) == refused("closed")
    assert execute(closed, {"do": "audit"}) == audit
    assert send(closed, "balance") == accepted(0)


CLOSED_TRANSFERS = [
    ("ann", "bob", 1, "closed"),
    ("bob", "ann", 1, "closed"),
    ("bob", "ann", 999, "closed"),
    ("ann", "ann", 1, "same_account"),
    ("ann", "nobody", 1, "unknown_account"),
    ("ann", "bob", 0, "bad_amount"),
]


@pytest.mark.parametrize("source, target, amount, code", CLOSED_TRANSFERS)
def test_transfer_with_a_closed_account(closed, source, target, amount, code):
    send(closed, "freeze", "bob")  # closed comes before frozen
    assert transfer(closed, source, target, amount) == refused(code)
    assert balances(closed) == [0, 510]


def test_closed_name_stays_taken(closed):
    assert send(closed, "open", " ann ") == refused("exists")


def test_closed_account_is_not_listed(closed):
    listed = [{"account": "bank", "balance": 0},
              {"account": "bob", "balance": 510}]
    assert execute(closed, {"do": "accounts"}) == {"ok": True,
                                                   "accounts": listed}
    first = execute(closed, {"do": "accounts", "first": 2})
    assert first["accounts"] == listed


@pytest.mark.parametrize("amount, limit", [(1, 0), (-1, 5)])
def test_only_an_empty_account_can_be_closed(bank, amount, limit):
    send(bank, "set_limit", limit=limit)
    send(bank, "deposit" if amount > 0 else "withdraw", amount=abs(amount))
    assert close(bank) == refused("not_empty")
    assert send(bank, "deposit", amount=5) == accepted(amount + 5)


def test_frozen_account_can_be_closed_if_empty(bank):
    send(bank, "freeze")
    assert close(bank) == {"ok": True}


@pytest.mark.parametrize("balance", [0, 5])
def test_bank_cannot_be_closed(bank, balance):
    if balance:
        send(bank, "deposit", "bank", amount=balance)
    send(bank, "freeze", "bank")
    assert close(bank, "bank") == refused("reserved")
    assert send(bank, "unfreeze", "bank") == {"ok": True}


@pytest.mark.parametrize("name", ["nobody", " ann ", " bank ", "", "a" * 13])
def test_close_unknown_account(bank, name):
    assert close(bank, name) == refused("unknown_account")


def test_close_is_audited(bank):
    close(bank)
    audit = execute(bank, {"do": "audit"})
    assert audit["commands"] == ["open", "close"]
