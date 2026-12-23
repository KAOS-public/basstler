import pytest

from bank import Bank
from commands import HANDLERS, answer
from errors import Refused


def ok(**fields):
    return {"ok": True, **fields}


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def run():
    bank = Bank()
    return lambda do, **fields: answer(bank, {"do": do, **fields})


@pytest.fixture
def ann(run):
    run("open", account="ann")
    return run


def test_open_starts_at_zero(run):
    assert run("open", account="ann") == ok()
    assert run("balance", account="ann") == ok(balance=0)


def test_name_in_use(ann):
    assert ann("open", account="ann") == refused("exists")
    assert ann("open", account="  ann ") == refused("exists")


def test_deposit_and_withdraw(ann):
    assert ann("deposit", account="ann", amount=500) == ok(balance=500)
    assert ann("withdraw", account="ann", amount=200) == ok(balance=300, left=300)
    assert ann("withdraw", account="ann", amount=300) == ok(balance=0, left=0)


def test_cannot_go_below_zero(ann):
    ann("deposit", account="ann", amount=5)
    assert ann("withdraw", account="ann", amount=6) == refused("insufficient")
    assert ann("balance", account="ann") == ok(balance=5)


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
@pytest.mark.parametrize("amount", [0, -1, 1.5, 2.0, True, False, "5", None])
def test_bad_amount(ann, do, amount):
    assert ann(do, account="ann", amount=amount) == refused("bad_amount")


@pytest.mark.parametrize("do", ["deposit", "withdraw", "balance"])
@pytest.mark.parametrize("name", ["bob", "", "   ", "x" * 13, " ann "])
def test_unknown_account_whatever_the_name(ann, do, name):
    assert ann(do, account=name, amount=1) == refused("unknown_account")


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
def test_bad_amount_comes_before_unknown_account(run, do):
    assert run(do, account="bob", amount=0) == refused("bad_amount")


def test_blanks_around_a_new_name_are_dropped(run):
    assert run("open", account="  ann\t") == ok()
    assert run("balance", account="ann") == ok(balance=0)


@pytest.mark.parametrize("name", ["a", "x" * 12, "  " + "x" * 12 + "  ", "a b"])
def test_good_names(run, name):
    assert run("open", account=name) == ok()


@pytest.mark.parametrize("name", ["", "   ", "x" * 13])
def test_bad_names(run, name):
    assert run("open", account=name) == refused("bad_name")


@pytest.mark.parametrize("do", ["nothing", "", None, 3, [], {}])
def test_unknown_command(run, do):
    assert run(do) == refused("unknown_command")


def test_unknown_command_comes_first(run):
    assert run("nothing", account="", amount=0) == refused("unknown_command")


@pytest.fixture
def pair(ann):
    ann("open", account="bob")
    ann("deposit", account="ann", amount=500)
    return ann


def balances(run):
    return [run("balance", account=name)["balance"] for name in ("ann", "bob")]


def transfer(run, source, target, amount):
    return run("transfer", amount=amount, to=target, **{"from": source})


def test_transfer_moves_money(pair):
    assert transfer(pair, "ann", "bob", 100) == ok(left=400)
    assert balances(pair) == [400, 100]
    assert transfer(pair, "ann", "bob", 400) == ok(left=0)
    assert balances(pair) == [0, 500]


def test_transfer_cannot_go_below_zero(pair):
    assert transfer(pair, "ann", "bob", 501) == refused("insufficient")
    assert balances(pair) == [500, 0]


@pytest.mark.parametrize("amount", [0, -1, 1.5, True, "5", None])
def test_transfer_bad_amount_comes_first(pair, amount):
    assert transfer(pair, "eve", "eve", amount) == refused("bad_amount")
    assert balances(pair) == [500, 0]


@pytest.mark.parametrize(
    "source, target",
    [("eve", "bob"), ("ann", "eve"), ("eve", "eve"), ("ann", " bob ")],
)
def test_transfer_unknown_account(pair, source, target):
    assert transfer(pair, source, target, 900) == refused("unknown_account")
    assert balances(pair) == [500, 0]


@pytest.mark.parametrize("amount", [1, 900])
def test_transfer_to_the_same_account(pair, amount):
    assert transfer(pair, "ann", "ann", amount) == refused("same_account")
    assert balances(pair) == [500, 0]


def entry(number, kind, amount, balance, day=1):
    fields = {"number": number, "kind": kind, "amount": amount, "balance": balance}
    return {**fields, "day": day}


def history(run, name, **fields):
    return run("history", account=name, **fields)


def test_new_account_has_no_history(ann):
    assert history(ann, "ann") == ok(entries=[])


def test_history_of_deposits_and_withdrawals(ann):
    ann("deposit", account="ann", amount=500)
    ann("withdraw", account="ann", amount=200)
    assert history(ann, "ann") == ok(
        entries=[entry(1, "deposit", 500, 500), entry(2, "withdraw", -200, 300)]
    )


def test_transfer_is_recorded_for_source_then_target(pair):
    transfer(pair, "ann", "bob", 100)
    assert history(pair, "ann") == ok(
        entries=[entry(1, "deposit", 500, 500), entry(2, "transfer", -100, 400)]
    )
    assert history(pair, "bob") == ok(entries=[entry(3, "transfer", 100, 100)])


def test_refused_commands_leave_no_entry_and_use_no_number(pair):
    pair("withdraw", account="ann", amount=501)
    transfer(pair, "ann", "bob", 501)
    transfer(pair, "ann", "ann", 1)
    transfer(pair, "ann", "eve", 1)
    pair("deposit", account="bob", amount=7)
    assert history(pair, "bob") == ok(entries=[entry(2, "deposit", 7, 7)])
    assert history(pair, "ann") == ok(entries=[entry(1, "deposit", 500, 500)])


def test_change_of_zero_cents_is_not_recorded():
    bank = Bank()
    bank.open("ann")
    bank.deposit("ann", 0)
    bank.withdraw("ann", 0)
    assert bank.history("ann") == []


@pytest.mark.parametrize("first, count", [(1, 1), (2, 2), (3, 3), (10**30, 3)])
def test_first_keeps_the_oldest_entries(ann, first, count):
    for amount in (1, 2, 3):
        ann("deposit", account="ann", amount=amount)
    everything = history(ann, "ann")["entries"]
    assert history(ann, "ann", first=first) == ok(entries=everything[:count])
    assert history(ann, "ann") == ok(entries=everything)


@pytest.mark.parametrize("first", [0, -1, 1.5, True, "1", None])
@pytest.mark.parametrize("name", ["ann", "eve"])
def test_bad_first(ann, name, first):
    assert history(ann, name, first=first) == refused("bad_amount")


@pytest.mark.parametrize("name", ["eve", " ann "])
def test_history_of_unknown_account(ann, name):
    assert history(ann, name) == refused("unknown_account")


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
def test_freezing_and_unfreezing_may_be_repeated(ann, do):
    assert ann(do, account="ann") == ok()
    assert ann(do, account="ann") == ok()


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
@pytest.mark.parametrize("name", ["eve", " ann "])
def test_freezing_an_unknown_account(ann, do, name):
    assert ann(do, account=name) == refused("unknown_account")


@pytest.fixture
def frozen(pair):
    pair("deposit", account="bob", amount=50)
    pair("freeze", account="ann")
    return pair


@pytest.mark.parametrize(
    "do, fields",
    [
        ("withdraw", {"account": "ann", "amount": 1}),
        ("withdraw", {"account": "ann", "amount": 900}),
        ("transfer", {"from": "ann", "to": "bob", "amount": 1}),
        ("transfer", {"from": "ann", "to": "bob", "amount": 900}),
    ],
)
def test_no_money_leaves_a_frozen_account(frozen, do, fields):
    before = [history(frozen, name) for name in ("ann", "bob")]
    assert frozen(do, **fields) == refused("frozen")
    assert balances(frozen) == [500, 50]
    assert [history(frozen, name) for name in ("ann", "bob")] == before


@pytest.mark.parametrize(
    "do, fields, code",
    [
        ("deposit", {"account": "ann", "amount": 0}, "bad_amount"),
        ("transfer", {"from": "ann", "to": "eve", "amount": 1}, "unknown_account"),
        ("transfer", {"from": "ann", "to": "ann", "amount": 1}, "same_account"),
        ("open", {"account": "ann"}, "exists"),
    ],
)
def test_errors_that_come_before_frozen(frozen, do, fields, code):
    assert frozen(do, **fields) == refused(code)


def test_everything_else_stays_possible(frozen):
    assert frozen("balance", account="ann") == ok(balance=500)
    assert history(frozen, "ann") == ok(entries=[entry(1, "deposit", 500, 500)])
    assert frozen("deposit", account="bob", amount=1) == ok(balance=51)


def test_money_reaches_a_frozen_account(frozen):
    assert frozen("deposit", account="ann", amount=1) == ok(balance=501)
    assert transfer(frozen, "bob", "ann", 50) == ok(left=0)
    assert balances(frozen) == [551, 0]


def test_unfreeze_allows_changes_again(frozen):
    frozen("freeze", account="ann")
    frozen("unfreeze", account="ann")
    assert frozen("withdraw", account="ann", amount=1) == ok(balance=499, left=499)


def test_no_way_of_taking_money_from_a_frozen_account_gets_through():
    bank = Bank()
    bank.open("ann")
    bank.freeze("ann")
    with pytest.raises(Refused) as refusal:
        bank._change("ann", -1)
    assert refusal.value.code == "frozen"
    assert bank.balance("ann") == 0


def set_limit(run, limit, name="ann"):
    return run("set_limit", account=name, limit=limit)


def test_set_limit_answers_with_the_limit_valid_until_then(ann):
    assert set_limit(ann, 300) == ok(before=0)
    assert set_limit(ann, 50) == ok(before=300)
    assert set_limit(ann, 0) == ok(before=50)
    assert set_limit(ann, 0) == ok(before=0)


def test_withdraw_down_to_the_limit(ann):
    set_limit(ann, 300)
    assert ann("withdraw", account="ann", amount=100) == ok(balance=-100, left=200)
    assert ann("withdraw", account="ann", amount=201) == refused("insufficient")
    assert ann("withdraw", account="ann", amount=200) == ok(balance=-300, left=0)
    assert ann("deposit", account="ann", amount=1) == ok(balance=-299)


def test_transfer_down_to_the_limit(pair):
    set_limit(pair, 300)
    assert transfer(pair, "ann", "bob", 801) == refused("insufficient")
    assert transfer(pair, "ann", "bob", 800) == ok(left=0)
    assert balances(pair) == [-300, 800]


def test_limit_belongs_to_one_account(pair):
    set_limit(pair, 300)
    assert pair("withdraw", account="bob", amount=1) == refused("insufficient")


@pytest.mark.parametrize("limit", [99, 0])
def test_limit_too_low_for_the_balance(ann, limit):
    set_limit(ann, 300)
    ann("withdraw", account="ann", amount=100)
    assert set_limit(ann, limit) == refused("insufficient")
    # The refused command has changed nothing.
    assert set_limit(ann, 100) == ok(before=300)


@pytest.mark.parametrize("limit", [-1, 1.5, 0.0, True, False, "5", None])
@pytest.mark.parametrize("name", ["ann", "eve"])
def test_bad_limit(ann, limit, name):
    assert set_limit(ann, limit, name) == refused("bad_amount")


@pytest.mark.parametrize("name", ["eve", " ann "])
def test_limit_of_unknown_account(ann, name):
    assert set_limit(ann, 1, name) == refused("unknown_account")


def test_frozen_account_may_be_given_a_limit(frozen):
    assert set_limit(frozen, 10) == ok(before=0)
    assert frozen("withdraw", account="ann", amount=1) == refused("frozen")


def test_setting_a_limit_is_not_recorded(ann):
    set_limit(ann, 10)
    assert history(ann, "ann") == ok(entries=[])


# A new `set_` command needs its fields here.
SETTINGS = {
    "set_limit": {"account": "ann", "limit": 1},
    "set_fee": {"kind": "withdraw", "rate": 1},
    "set_owner": {"account": "ann", "owner": "Ann Lee"},
    "set_daily_limit": {"account": "ann", "amount": 1},
    "set_minimum": {"account": "ann", "amount": 0},
}


@pytest.mark.parametrize("do", [do for do in HANDLERS if do.startswith("set_")])
def test_every_setting_answers_with_before(ann, do):
    assert "before" in ann(do, **SETTINGS[do])


def audit(run, **fields):
    return run("audit", **fields)


def test_audit_starts_empty(run):
    assert audit(run) == ok(commands=[])


def test_audit_lists_every_changing_command_oldest_first(pair):
    transfer(pair, "ann", "bob", 100)
    pair("withdraw", account="ann", amount=1)
    set_limit(pair, 5)
    pair("freeze", account="ann")
    pair("freeze", account="ann")
    pair("unfreeze", account="ann")
    assert audit(pair) == ok(
        commands=[
            "open",
            "open",
            "deposit",
            "transfer",
            "withdraw",
            "set_limit",
            "freeze",
            "freeze",
            "unfreeze",
        ]
    )


def test_audit_leaves_out_reading_commands(ann):
    ann("balance", account="ann")
    history(ann, "ann")
    audit(ann)
    assert audit(ann) == ok(commands=["open"])


def test_audit_leaves_out_refused_commands(ann):
    ann("open", account="ann")
    ann("withdraw", account="ann", amount=1)
    ann("deposit", account="ann", amount=0)
    ann("nothing")
    assert audit(ann) == ok(commands=["open"])


@pytest.mark.parametrize("first, count", [(1, 1), (2, 2), (10**30, 3)])
def test_first_keeps_the_oldest_commands(pair, first, count):
    everything = ["open", "open", "deposit"]
    assert audit(pair, first=first) == ok(commands=everything[:count])
    assert audit(pair) == ok(commands=everything)


@pytest.mark.parametrize("first", [0, -1, 1.5, True, "1", None])
def test_audit_bad_first(run, first):
    assert audit(run, first=first) == refused("bad_amount")
