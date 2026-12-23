import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from accounts import Accounts  # noqa: E402
from checks import Refused  # noqa: E402
from commands import CHANGERS, HANDLERS, READERS, answer  # noqa: E402
from shares import divide  # noqa: E402

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def new_run():
    """Return a way to send commands to accounts of its own."""
    accounts = Accounts()

    def send(do, **fields):
        return answer(accounts, {"do": do, **fields})

    return send


@pytest.fixture
def run():
    return new_run()


def ok(**fields):
    return {"ok": True, **fields}


def refused(code):
    return {"ok": False, "error": code}


def test_open_starts_at_zero(run):
    assert run("open", account="ann") == ok()
    assert run("balance", account="ann") == ok(balance=0)


def test_open_twice_is_refused_and_keeps_the_money(run):
    run("open", account="ann")
    run("deposit", account="ann", amount=5)
    assert run("open", account="ann") == refused("exists")
    assert run("balance", account="ann") == ok(balance=5)


def test_deposit_and_withdraw(run):
    run("open", account="ann")
    assert run("deposit", account="ann", amount=500) == ok(balance=500)
    assert run("withdraw", account="ann", amount=200) == ok(balance=300, left=300)
    assert run("withdraw", account="ann", amount=300) == ok(balance=0, left=0)


def test_overdraft_is_refused_and_changes_nothing(run):
    run("open", account="ann")
    run("deposit", account="ann", amount=10)
    assert run("withdraw", account="ann", amount=11) == refused("insufficient")
    assert run("balance", account="ann") == ok(balance=10)


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
@pytest.mark.parametrize("value", [0, -1, 1.5, 2.0, True, "5", None, [1]])
def test_bad_amounts(run, do, value):
    run("open", account="ann")
    assert run(do, account="ann", amount=value) == refused("bad_amount")
    assert run("balance", account="ann") == ok(balance=0)


@pytest.mark.parametrize("do", ["deposit", "withdraw", "balance"])
@pytest.mark.parametrize("name", ["bob", "", "   ", "a" * 13])
def test_lookup_of_missing_account(run, do, name):
    assert run(do, account=name, amount=1) == refused("unknown_account")


def test_blanks_are_dropped_when_a_name_is_given(run):
    assert run("open", account="  ann ") == ok()
    assert run("balance", account="ann") == ok(balance=0)
    assert run("open", account="ann") == refused("exists")


def test_lookup_takes_the_name_as_written(run):
    run("open", account="ann")
    assert run("balance", account=" ann ") == refused("unknown_account")


@pytest.mark.parametrize("name", ["a", "a" * 12, "  " + "a" * 12 + "  "])
def test_name_lengths_accepted(run, name):
    assert run("open", account=name) == ok()


@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_bad_names(run, name):
    assert run("open", account=name) == refused("bad_name")


@pytest.mark.parametrize("do", ["nope", "", None, 5, ["open"], {}])
def test_unknown_command(run, do):
    assert run(do, account="", amount=0) == refused("unknown_command")


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
def test_bad_amount_comes_before_unknown_account(run, do):
    assert run(do, account="bob", amount=0) == refused("bad_amount")


@pytest.fixture
def bank(run):
    """Ann holds 500, Bob holds nothing."""
    run("open", account="ann")
    run("open", account="bob")
    run("deposit", account="ann", amount=500)
    return run


def transfer(run, source, target, amount):
    # "from" is a Python keyword, so the fields cannot be written as arguments.
    return run("transfer", **{"from": source, "to": target, "amount": amount})


def assert_balances(run, ann, bob):
    assert run("balance", account="ann") == ok(balance=ann)
    assert run("balance", account="bob") == ok(balance=bob)


def test_transfer_moves_money_and_tells_what_the_sender_has_left(bank):
    assert transfer(bank, "ann", "bob", 100) == ok(left=400)
    assert_balances(bank, 400, 100)
    assert transfer(bank, "ann", "bob", 400) == ok(left=0)
    assert_balances(bank, 0, 500)


@pytest.mark.parametrize(
    "source, target, amount, code",
    [
        ("ann", "bob", 501, "insufficient"),
        ("ann", "bob", 0, "bad_amount"),
        ("eve", "eve", 0, "bad_amount"),
        ("eve", "bob", 1, "unknown_account"),
        ("ann", "eve", 1, "unknown_account"),
        ("ann", "eve", 501, "unknown_account"),
        ("eve", "eve", 1, "unknown_account"),
        ("ann", " ann ", 1, "unknown_account"),
        ("ann", "ann", 1, "same_account"),
        ("ann", "ann", 501, "same_account"),
    ],
)
def test_refused_transfer_changes_nothing(bank, source, target, amount, code):
    assert transfer(bank, source, target, amount) == refused(code)
    assert_balances(bank, 500, 0)


def test_program_answers_each_line_before_the_next_is_sent():
    exchanges = [
        ({"do": "open", "account": "ann"}, ok()),
        ({"do": "deposit", "account": "ann", "amount": 7}, ok(balance=7)),
        ({"do": "nope"}, refused("unknown_command")),
    ]
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as program:
        for command, expected in exchanges:
            program.stdin.write(json.dumps(command) + "\n")
            program.stdin.flush()
            assert json.loads(program.stdout.readline()) == expected
        program.stdin.close()
        assert program.stdout.read() == ""
    assert program.returncode == 0


def entry(number, kind, amount, balance, day=1):
    return {
        "number": number,
        "kind": kind,
        "amount": amount,
        "balance": balance,
        "day": day,
    }


def history(run, account, **fields):
    return run("history", account=account, **fields)


def test_history_of_a_new_account_is_empty(bank):
    assert history(bank, "bob") == ok(entries=[])
    assert history(bank, "bob", first=1) == ok(entries=[])


def test_history_records_every_change_oldest_first(bank):
    bank("withdraw", account="ann", amount=200)
    transfer(bank, "ann", "bob", 100)
    bank("deposit", account="bob", amount=1)
    assert history(bank, "ann") == ok(
        entries=[
            entry(1, "deposit", 500, 500),
            entry(2, "withdraw", -200, 300),
            entry(3, "transfer", -100, 200),
        ]
    )
    assert history(bank, "bob") == ok(
        entries=[entry(4, "transfer", 100, 100), entry(5, "deposit", 1, 101)]
    )


def assert_nothing_was_recorded(bank):
    """Only Ann's first deposit is recorded, and no number has been used up."""
    assert history(bank, "ann") == ok(entries=[entry(1, "deposit", 500, 500)])
    assert history(bank, "bob") == ok(entries=[])
    bank("deposit", account="bob", amount=2)
    assert history(bank, "bob") == ok(entries=[entry(2, "deposit", 2, 2)])


UNRECORDED_REFUSALS = [
    ("open", {"account": "ann"}),
    ("deposit", {"account": "ann", "amount": 0}),
    ("deposit", {"account": "eve", "amount": 1}),
    ("withdraw", {"account": "ann", "amount": 501}),
    ("transfer", {"from": "ann", "to": "eve", "amount": 1}),
    ("transfer", {"from": "ann", "to": "ann", "amount": 1}),
    ("transfer", {"from": "bob", "to": "ann", "amount": 1}),
]


@pytest.mark.parametrize("do, fields", UNRECORDED_REFUSALS)
def test_refused_command_records_nothing_and_uses_no_number(bank, do, fields):
    assert bank(do, **fields)["ok"] is False
    assert_nothing_was_recorded(bank)


def test_change_of_zero_cents_is_not_recorded():
    accounts = Accounts()
    accounts.open("ann")
    accounts.deposit("ann", 0, "later")
    accounts.withdraw("ann", 0, "later")
    assert accounts.history("ann") == []
    accounts.deposit("ann", 3, "later")
    assert accounts.history("ann") == [entry(1, "later", 3, 3)]


@pytest.mark.parametrize("first, length", [(1, 1), (2, 2), (3, 2), (10**30, 2)])
def test_first_keeps_only_the_first_entries(bank, first, length):
    bank("deposit", account="ann", amount=1)
    every = [entry(1, "deposit", 500, 500), entry(2, "deposit", 1, 501)]
    assert history(bank, "ann", first=first) == ok(entries=every[:length])
    assert history(bank, "ann") == ok(entries=every)


@pytest.mark.parametrize("first", [0, -1, 1.5, 1.0, True, "1", None, [1]])
@pytest.mark.parametrize("name", ["ann", "eve"])
def test_bad_first(bank, name, first):
    assert history(bank, name, first=first) == refused("bad_amount")


@pytest.mark.parametrize("name", ["eve", " ann ", ""])
def test_history_of_missing_account(bank, name):
    assert history(bank, name) == refused("unknown_account")


def test_first_means_nothing_to_an_answer_without_a_list(bank):
    assert bank("balance", account="ann", first=0) == ok(balance=500)


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
def test_freezing_and_unfreezing_may_be_repeated(bank, do):
    assert bank(do, account="ann") == ok()
    assert bank(do, account="ann") == ok()


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
@pytest.mark.parametrize("name", ["eve", " ann ", ""])
def test_freezing_a_missing_account(bank, do, name):
    assert bank(do, account=name) == refused("unknown_account")


TAKINGS_FROM_A_FROZEN_ACCOUNT = [
    ("withdraw", {"account": "ann", "amount": 1}),
    ("withdraw", {"account": "ann", "amount": 501}),
    ("transfer", {"from": "ann", "to": "bob", "amount": 1}),
    ("transfer", {"from": "ann", "to": "bob", "amount": 501}),
]


@pytest.mark.parametrize("do, fields", TAKINGS_FROM_A_FROZEN_ACCOUNT)
def test_no_money_leaves_a_frozen_account(bank, do, fields):
    bank("freeze", account="ann")
    assert bank(do, **fields) == refused("frozen")
    assert_balances(bank, 500, 0)
    assert_nothing_was_recorded(bank)


def test_money_reaches_a_frozen_account(bank):
    bank("freeze", account="bob")
    assert bank("deposit", account="bob", amount=1) == ok(balance=1)
    assert transfer(bank, "ann", "bob", 100) == ok(left=400)
    assert transfer(bank, "bank", "bob", 2) == ok(left=None)
    assert_balances(bank, 400, 103)


def test_frozen_target_does_not_hide_that_the_source_is_short(bank):
    bank("freeze", account="ann")
    assert transfer(bank, "bob", "ann", 1) == refused("insufficient")


def test_no_money_leaves_a_frozen_bank(bank):
    bank("freeze", account="bank")
    assert bank("withdraw", account="bank", amount=1) == refused("frozen")
    assert transfer(bank, "bank", "ann", 1) == refused("frozen")
    assert bank("deposit", account="bank", amount=1) == ok(balance=1)


@pytest.mark.parametrize(
    "do, fields, code",
    [
        ("deposit", {"account": "ann", "amount": 0}, "bad_amount"),
        ("transfer", {"from": "ann", "to": "eve", "amount": 1}, "unknown_account"),
        ("transfer", {"from": "ann", "to": "ann", "amount": 1}, "same_account"),
        ("open", {"account": "ann"}, "exists"),
    ],
)
def test_earlier_errors_come_before_frozen(bank, do, fields, code):
    bank("freeze", account="ann")
    assert bank(do, **fields) == refused(code)


def test_frozen_account_can_still_be_read(bank):
    bank("freeze", account="ann")
    assert bank("balance", account="ann") == ok(balance=500)
    assert history(bank, "ann", first=1) == ok(
        entries=[entry(1, "deposit", 500, 500)]
    )


def test_unfreeze_allows_changes_again(bank):
    bank("freeze", account="ann")
    bank("freeze", account="ann")
    bank("unfreeze", account="ann")
    assert transfer(bank, "ann", "bob", 100) == ok(left=400)


def test_every_taking_from_a_frozen_account_is_refused():
    # Commands added later reach the balances through these methods.
    accounts = Accounts()
    accounts.open("ann")
    accounts.freeze("ann")
    accounts._change("ann", 1, "later")
    with pytest.raises(Refused, match="frozen"):
        accounts._change("ann", -1, "later")
    assert accounts.balance("ann") == 1


def set_limit(run, limit, account="ann"):
    return run("set_limit", account=account, limit=limit)


def test_set_limit_answers_with_the_limit_valid_until_then(bank):
    assert set_limit(bank, 300) == ok(before=0)
    assert set_limit(bank, 50) == ok(before=300)
    assert set_limit(bank, 0) == ok(before=50)
    assert set_limit(bank, 0) == ok(before=0)


def test_withdraw_down_to_the_limit(bank):
    set_limit(bank, 300)
    assert bank("withdraw", account="ann", amount=600) == ok(balance=-100, left=200)
    assert bank("withdraw", account="ann", amount=201) == refused("insufficient")
    assert bank("withdraw", account="ann", amount=200) == ok(balance=-300, left=0)
    assert history(bank, "ann") == ok(
        entries=[
            entry(1, "deposit", 500, 500),
            entry(2, "withdraw", -600, -100),
            entry(3, "withdraw", -200, -300),
        ]
    )


def test_transfer_down_to_the_limit(bank):
    set_limit(bank, 300, account="bob")
    assert transfer(bank, "bob", "ann", 301) == refused("insufficient")
    assert transfer(bank, "bob", "ann", 100) == ok(left=200)
    assert_balances(bank, 600, -100)


def test_limit_belongs_to_one_account(bank):
    set_limit(bank, 300)
    assert bank("withdraw", account="bob", amount=1) == refused("insufficient")


@pytest.mark.parametrize("limit", [99, 0])
def test_limit_too_low_for_the_balance_is_refused(bank, limit):
    set_limit(bank, 100, account="bob")
    bank("withdraw", account="bob", amount=100)
    assert set_limit(bank, limit, account="bob") == refused("insufficient")
    assert set_limit(bank, 100, account="bob") == ok(before=100)


@pytest.mark.parametrize("value", [-1, 1.5, 0.0, True, False, "5", None, [1]])
@pytest.mark.parametrize("name", ["ann", "eve"])
def test_bad_limit(bank, value, name):
    assert set_limit(bank, value, account=name) == refused("bad_amount")
    assert set_limit(bank, 0) == ok(before=0)


@pytest.mark.parametrize("name", ["eve", " ann ", ""])
def test_limit_of_missing_account(bank, name):
    assert set_limit(bank, 1, account=name) == refused("unknown_account")


def test_limit_of_a_frozen_account_can_be_set(bank):
    bank("freeze", account="ann")
    assert set_limit(bank, 300) == ok(before=0)
    assert bank("withdraw", account="ann", amount=1) == refused("frozen")


# Every "set_..." command needs a line here.
SET_COMMANDS = {
    "set_limit": {"account": "ann", "limit": 1},
    "set_fee": {"kind": "withdraw", "rate": 1},
    "set_daily_limit": {"account": "ann", "amount": 1},
    "set_minimum": {"account": "ann", "amount": 1},
    "set_owner": {"account": "ann", "owner": "Ann Lee"},
}


def test_every_set_command_answers_with_before(bank):
    assert set(SET_COMMANDS) == {do for do in HANDLERS if do.startswith("set_")}
    for do, fields in SET_COMMANDS.items():
        assert "before" in bank(do, **fields)


def audit(*names):
    return ok(commands=list(names))


def test_audit_of_nothing_is_empty(run):
    assert run("audit") == audit()


def test_audit_lists_every_changing_command_oldest_first(bank):
    bank("withdraw", account="ann", amount=1)
    transfer(bank, "ann", "bob", 1)
    bank("freeze", account="ann")
    bank("freeze", account="ann")
    bank("unfreeze", account="ann")
    bank("set_limit", account="ann", limit=0)
    assert bank("audit") == audit(
        "open",
        "open",
        "deposit",
        "withdraw",
        "transfer",
        "freeze",
        "freeze",
        "unfreeze",
        "set_limit",
    )


UNAUDITED_REFUSALS = [
    ("open", {"account": "ann"}),
    ("deposit", {"account": "ann", "amount": 0}),
    ("withdraw", {"account": "ann", "amount": 501}),
    ("transfer", {"from": "ann", "to": "ann", "amount": 1}),
    ("freeze", {"account": "eve"}),
    ("set_limit", {"account": "ann", "limit": -1}),
    ("nope", {}),
]


@pytest.mark.parametrize("do, fields", UNAUDITED_REFUSALS)
def test_audit_leaves_out_refused_commands(bank, do, fields):
    assert bank(do, **fields)["ok"] is False
    assert bank("audit") == audit("open", "open", "deposit")


# Every command that only reads needs a line here.
READ_COMMANDS = {
    "payments": {},
    "balance": {"account": "ann"},
    "history": {"account": "ann"},
    "audit": {},
    "accounts": {},
    "total": {},
    "summary": {"day": 1},
    "holds": {"account": "ann"},
    "available": {"account": "ann"},
}


def test_audit_leaves_out_commands_that_only_read(bank):
    assert set(READ_COMMANDS) == set(READERS)
    for do, fields in READ_COMMANDS.items():
        assert bank(do, **fields)["ok"] is True
    assert bank("audit") == audit("open", "open", "deposit")


@pytest.mark.parametrize("first, length", [(1, 1), (2, 2), (10**30, 3)])
def test_first_keeps_only_the_first_audited_commands(bank, first, length):
    every = ["open", "open", "deposit"]
    assert bank("audit", first=first) == ok(commands=every[:length])


@pytest.mark.parametrize("first", [0, -1, 1.5, True, "1", None])
def test_audit_with_bad_first(bank, first):
    assert bank("audit", first=first) == refused("bad_amount")


def set_fee(run, kind, rate):
    return run("set_fee", kind=kind, rate=rate)


@pytest.fixture
def fees(bank):
    """Like bank, with a fee of 1% on withdrawals and 2% on transfers."""
    set_fee(bank, "withdraw", 100)
    set_fee(bank, "transfer", 200)
    return bank


def test_bank_exists_from_the_start(run):
    assert run("balance", account="bank") == ok(balance=0)
    assert history(run, "bank") == ok(entries=[])
    assert run("audit") == audit()
    assert run("open", account=" bank ") == refused("exists")


def test_bank_goes_below_zero_without_limit(bank):
    huge = 10**30
    answered = bank("withdraw", account="bank", amount=huge)
    assert answered == ok(balance=-huge, left=None)
    assert transfer(bank, "bank", "ann", 5) == ok(left=None)
    assert bank("balance", account="bank") == ok(balance=-huge - 5)


def test_limit_of_bank_never_applies(bank):
    bank("withdraw", account="bank", amount=10)
    assert set_limit(bank, 0, account="bank") == ok(before=0)
    assert bank("withdraw", account="bank", amount=1) == ok(balance=-11, left=None)


@pytest.mark.parametrize("kind", ["withdraw", "transfer"])
def test_set_fee_answers_with_the_rate_valid_until_then(bank, kind):
    assert set_fee(bank, kind, 50) == ok(before=0)
    assert set_fee(bank, kind, 20_000) == ok(before=50)
    assert set_fee(bank, kind, 0) == ok(before=20_000)
    assert bank("audit", first=10)["commands"][-3:] == ["set_fee"] * 3


@pytest.mark.parametrize("value", [-1, 1.5, 0.0, True, "5", None, [1]])
def test_bad_rate(bank, value):
    assert set_fee(bank, "withdraw", value) == refused("bad_amount")
    assert set_fee(bank, "withdraw", 0) == ok(before=0)


@pytest.mark.parametrize("kind", ["deposit", "fee", "", None, 5, ["withdraw"]])
def test_bad_fee_kind(bank, kind):
    assert set_fee(bank, kind, 1) == refused("bad_kind")


def test_withdraw_takes_the_fee_and_records_it_last(fees):
    assert fees("withdraw", account="ann", amount=200) == ok(balance=298, left=298)
    assert history(fees, "ann") == ok(
        entries=[
            entry(1, "deposit", 500, 500),
            entry(2, "withdraw", -200, 300),
            entry(3, "fee", -2, 298),
        ]
    )
    assert history(fees, "bank") == ok(entries=[entry(4, "fee", 2, 2)])


def test_transfer_takes_the_fee_from_the_sender(fees):
    assert transfer(fees, "ann", "bob", 100) == ok(left=398)
    assert_balances(fees, 398, 100)
    assert history(fees, "bob") == ok(entries=[entry(3, "transfer", 100, 100)])
    assert history(fees, "ann")["entries"][1:] == [
        entry(2, "transfer", -100, 400),
        entry(4, "fee", -2, 398),
    ]
    assert history(fees, "bank") == ok(entries=[entry(5, "fee", 2, 2)])


def test_transfer_to_bank_records_the_transfer_before_the_fee(fees):
    transfer(fees, "ann", "bank", 100)
    assert history(fees, "bank") == ok(
        entries=[entry(3, "transfer", 100, 100), entry(5, "fee", 2, 102)]
    )


@pytest.mark.parametrize("amount, fee", [(1, 0), (199, 0), (200, 1), (399, 1)])
def test_fee_is_rounded_down_to_whole_cents(bank, amount, fee):
    set_fee(bank, "withdraw", 50)
    bank("withdraw", account="ann", amount=amount)
    assert bank("balance", account="bank") == ok(balance=fee)


@pytest.mark.parametrize("do", ["withdraw", "transfer"])
def test_money_leaving_bank_costs_no_fee(fees, do):
    fields = {"account": "bank", "from": "bank", "to": "ann", "amount": 1000}
    assert fees(do, **fields)["ok"] is True
    assert fees("balance", account="bank") == ok(balance=-1000)


def test_amount_and_fee_together_must_be_covered(fees):
    assert fees("withdraw", account="ann", amount=500) == refused("insufficient")
    assert transfer(fees, "ann", "bob", 492) == refused("insufficient")
    assert_balances(fees, 500, 0)
    assert history(fees, "bank") == ok(entries=[])
    assert transfer(fees, "ann", "bob", 491) == ok(left=0)


def test_fee_may_use_the_credit_limit(fees):
    set_limit(fees, 5)
    assert fees("withdraw", account="ann", amount=500) == ok(balance=-5, left=0)


FEES_FOR_A_FROZEN_BANK = [
    ("withdraw", {"account": "ann", "amount": 100}, 1),
    ("transfer", {"from": "ann", "to": "bob", "amount": 100}, 2),
]


@pytest.mark.parametrize("do, fields, fee", FEES_FOR_A_FROZEN_BANK)
def test_frozen_bank_receives_fees(fees, do, fields, fee):
    fees("freeze", account="bank")
    assert fees(do, **fields)["ok"] is True
    assert fees("balance", account="bank") == ok(balance=fee)


def listed(*pairs):
    return ok(accounts=[{"account": name, "balance": cents} for name, cents in pairs])


def test_accounts_lists_every_account_with_its_balance(bank):
    assert bank("accounts") == listed(("bank", 0), ("ann", 500), ("bob", 0))


def test_accounts_at_the_start_holds_only_bank(run):
    assert run("accounts") == listed(("bank", 0))
    assert run("total") == ok(total=0)


def test_accounts_are_sorted_without_regard_to_case(run):
    for name in ["bob", "ann", "Cid", "Ann", "ANN", "Bea"]:
        run("open", account=name)
    names = [row["account"] for row in run("accounts")["accounts"]]
    assert names == ["bank", "ANN", "Ann", "ann", "Bea", "bob", "Cid"]


@pytest.mark.parametrize("first, length", [(1, 1), (2, 2), (10**30, 3)])
def test_first_keeps_only_the_first_accounts_in_list_order(bank, first, length):
    every = [("bank", 0), ("ann", 500), ("bob", 0)]
    assert bank("accounts", first=first) == listed(*every[:length])


@pytest.mark.parametrize("first", [0, -1, 1.5, True, "1", None])
def test_accounts_with_bad_first(bank, first):
    assert bank("accounts", first=first) == refused("bad_amount")


def test_only_the_bank_itself_stands_first(run):
    for name in ["Bank", "ann"]:
        run("open", account=name)
    assert run("accounts") == listed(("bank", 0), ("ann", 0), ("Bank", 0))


def test_total_is_the_sum_of_all_balances_with_bank(fees):
    assert fees("total") == ok(total=500)
    fees("withdraw", account="ann", amount=200)
    assert fees("total") == ok(total=300)
    fees("withdraw", account="bank", amount=1000)
    assert fees("total") == ok(total=-700)


def test_first_means_nothing_to_the_total(bank):
    assert bank("total", first=0) == ok(total=500)


@pytest.fixture
def closed(bank):
    """Like bank, but Bob's account is closed."""
    bank("close", account="bob")
    return bank


def test_close_an_empty_account(bank):
    assert bank("close", account="bob") == ok()
    assert bank("audit", first=10)["commands"][-1] == "close"


@pytest.mark.parametrize("balance", [1, -1])
def test_only_an_empty_account_can_be_closed(bank, balance):
    set_limit(bank, 1, account="bob")
    if balance > 0:
        bank("deposit", account="bob", amount=balance)
    else:
        bank("withdraw", account="bob", amount=-balance)
    assert bank("close", account="bob") == refused("not_empty")
    assert bank("audit", first=10)["commands"][-1] != "close"
    assert bank("balance", account="bob") == ok(balance=balance)


@pytest.mark.parametrize("name", ["eve", " bob ", ""])
def test_close_a_missing_account(bank, name):
    assert bank("close", account=name) == refused("unknown_account")


def test_bank_cannot_be_closed(bank):
    assert bank("close", account="bank") == refused("reserved")
    bank("withdraw", account="bank", amount=1)
    bank("freeze", account="bank")
    assert bank("close", account="bank") == refused("reserved")


def test_frozen_empty_account_can_be_closed(bank):
    bank("freeze", account="bob")
    assert bank("close", account="bob") == ok()


# Every command that names an account, other than "open", needs a line here
# or in READS_OF_A_CLOSED_ACCOUNT.
REFUSED_FOR_A_CLOSED_ACCOUNT = [
    ("close", {"account": "bob"}),
    ("rename", {"account": "bob", "name": "rob"}),
    ("deposit", {"account": "bob", "amount": 1}),
    ("withdraw", {"account": "bob", "amount": 1}),
    ("transfer", {"from": "bob", "to": "ann", "amount": 1}),
    ("transfer", {"from": "ann", "to": "bob", "amount": 1}),
    ("transfer", {"from": "ann", "to": "bob", "amount": 501}),
    ("split", {"from": "bob", "to": [{"account": "ann", "weight": 1}], "amount": 1}),
    ("split", {"from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 1}),
    ("freeze", {"account": "bob"}),
    ("unfreeze", {"account": "bob"}),
    ("set_limit", {"account": "bob", "limit": 1}),
    ("hold", {"account": "bob", "amount": 1}),
    ("holds", {"account": "bob"}),
    ("available", {"account": "bob"}),
    ("set_daily_limit", {"account": "bob", "amount": 1}),
    ("set_owner", {"account": "bob", "owner": "Cy"}),
    ("set_minimum", {"account": "bob", "amount": 1}),
    ("schedule", {"from": "bob", "to": "ann", "amount": 1, "day": 2}),
    ("schedule", {"from": "ann", "to": "bob", "amount": 1, "day": 2}),
]
READS_OF_A_CLOSED_ACCOUNT = {"balance", "history"}
NAMING_NO_ACCOUNT = {
    "summary",
    "undo",
    "open",
    "set_fee",
    "next_day",
    "audit",
    "accounts",
    "total",
    "release",
    "capture",
    "interest",
    "batch",
    "cancel_payment",
    "payments",
}


def test_every_command_is_judged_for_closed_accounts():
    refusing = {do for do, _ in REFUSED_FOR_A_CLOSED_ACCOUNT}
    assert set(HANDLERS) == refusing | READS_OF_A_CLOSED_ACCOUNT | NAMING_NO_ACCOUNT


@pytest.mark.parametrize("do, fields", REFUSED_FOR_A_CLOSED_ACCOUNT)
def test_closed_account_is_refused(closed, do, fields):
    assert closed(do, **fields) == refused("closed")
    assert_balances(closed, 500, 0)
    assert history(closed, "ann") == ok(entries=[entry(1, "deposit", 500, 500)])
    assert closed("audit", first=10)["commands"][-1] == "close"


@pytest.mark.parametrize("do, fields", REFUSED_FOR_A_CLOSED_ACCOUNT)
def test_closed_comes_before_frozen(bank, do, fields):
    bank("freeze", account="ann")
    bank("freeze", account="bob")
    bank("close", account="bob")
    assert bank(do, **fields) == refused("closed")


EARLIER_THAN_CLOSED = [
    ("open", {"account": "bob"}, "exists"),
    ("deposit", {"account": "bob", "amount": 0}, "bad_amount"),
    ("transfer", {"from": "bob", "to": "eve", "amount": 1}, "unknown_account"),
    ("transfer", {"from": "eve", "to": "bob", "amount": 1}, "unknown_account"),
    ("transfer", {"from": "bob", "to": "bob", "amount": 1}, "same_account"),
]


@pytest.mark.parametrize("do, fields, code", EARLIER_THAN_CLOSED)
def test_earlier_errors_come_before_closed(closed, do, fields, code):
    assert closed(do, **fields) == refused(code)


def test_closed_account_still_answers_balance_and_history(bank):
    transfer(bank, "ann", "bob", 5)
    transfer(bank, "bob", "ann", 5)
    bank("close", account="bob")
    assert bank("balance", account="bob") == ok(balance=0)
    assert history(bank, "bob") == ok(
        entries=[entry(3, "transfer", 5, 5), entry(4, "transfer", -5, 0)]
    )


def test_closed_account_is_in_no_list_of_accounts(closed):
    assert closed("accounts") == listed(("bank", 0), ("ann", 500))
    assert closed("accounts", first=2) == listed(("bank", 0), ("ann", 500))
    assert closed("total") == ok(total=500)


def test_closed_account_cannot_be_changed_from_inside():
    # A backstop for commands added later.
    accounts = Accounts()
    accounts.open("ann")
    accounts.close("ann")
    with pytest.raises(Refused, match="closed"):
        accounts._change("ann", 1, "later")


def hold(run, amount, account="ann"):
    return run("hold", account=account, amount=amount)


def available(run, account="ann"):
    return run("available", account=account)


def holds(*pairs):
    return ok(holds=[{"hold": number, "amount": cents} for number, cents in pairs])


@pytest.fixture
def held(bank):
    """Like bank, with hold 1 over 100 of Ann's money."""
    hold(bank, 100)
    return bank


def test_holds_are_numbered_over_all_accounts(bank):
    bank("deposit", account="bob", amount=5)
    assert hold(bank, 100) == ok(hold=1)
    assert hold(bank, 5, account="bob") == ok(hold=2)
    assert hold(bank, 1) == ok(hold=3)
    assert bank("holds", account="ann") == holds((3, 1), (1, 100))
    assert bank("holds", account="ann", first=1) == holds((3, 1))
    assert bank("holds", account="bob") == holds((2, 5))


def test_hold_leaves_balance_history_and_total_alone(held):
    assert_balances(held, 500, 0)
    assert history(held, "ann") == ok(entries=[entry(1, "deposit", 500, 500)])
    assert held("total") == ok(total=500)
    assert available(held) == ok(available=400)


def test_refused_hold_uses_no_number(bank):
    assert hold(bank, 501) == refused("insufficient")
    assert hold(bank, 0) == refused("bad_amount")
    assert hold(bank, 1, account="eve") == refused("unknown_account")
    assert hold(bank, 500) == ok(hold=1)
    assert hold(bank, 1) == refused("insufficient")


def test_available_counts_the_credit_limit(held):
    set_limit(held, 50)
    assert available(held) == ok(available=450)
    assert hold(held, 450) == ok(hold=2)
    assert available(held) == ok(available=0)


@pytest.mark.parametrize("do", ["withdraw", "transfer"])
def test_held_money_cannot_leave(held, do):
    fields = {"account": "ann", "from": "ann", "to": "bob"}
    assert held(do, amount=401, **fields) == refused("insufficient")
    assert held(do, amount=400, **fields)["left"] == 0


def test_fee_cannot_use_held_money(fees):
    hold(fees, 100)
    assert fees("withdraw", account="ann", amount=400) == refused("insufficient")
    assert transfer(fees, "ann", "bob", 394) == refused("insufficient")
    assert transfer(fees, "ann", "bob", 393) == ok(left=0)


def test_limit_must_cover_the_holds(bank):
    set_limit(bank, 100)
    hold(bank, 560)
    assert set_limit(bank, 59) == refused("insufficient")
    assert set_limit(bank, 60) == ok(before=100)


def test_release_makes_the_money_usable_again(held):
    assert held("release", hold=1) == ok()
    assert available(held) == ok(available=500)
    assert held("holds", account="ann") == holds()
    assert hold(held, 1) == ok(hold=2)


def test_capture_takes_the_money_without_a_fee(fees):
    hold(fees, 500)
    assert fees("capture", hold=1) == ok()
    assert_balances(fees, 0, 0)
    assert history(fees, "ann")["entries"][1:] == [entry(2, "capture", -500, 0)]
    assert history(fees, "bank") == ok(entries=[])
    assert fees("holds", account="ann") == holds()
    assert available(fees) == ok(available=0)


@pytest.mark.parametrize("do", ["release", "capture"])
@pytest.mark.parametrize("number", [0, 2, -1, True, 1.0, "1", None, [1], {}])
def test_unknown_hold(held, do, number):
    assert held(do, hold=number) == refused("unknown_hold")
    assert held("holds", account="ann") == holds((1, 100))


@pytest.mark.parametrize("end", ["release", "capture"])
@pytest.mark.parametrize("do", ["release", "capture"])
def test_ended_hold_is_unknown(held, end, do):
    held(end, hold=1)
    assert held(do, hold=1) == refused("unknown_hold")


def test_frozen_account_allows_hold_and_release_but_no_capture(held):
    held("freeze", account="ann")
    assert hold(held, 1) == ok(hold=2)
    assert held("release", hold=2) == ok()
    assert held("capture", hold=1) == refused("frozen")
    assert held("holds", account="ann") == holds((1, 100))
    assert_balances(held, 500, 0)


def test_account_with_a_hold_cannot_be_closed(bank):
    set_limit(bank, 10, account="bob")
    hold(bank, 10, account="bob")
    assert bank("close", account="bob") == refused("not_empty")
    bank("release", hold=1)
    assert bank("close", account="bob") == ok()


def test_holds_on_bank_have_no_bound(bank):
    assert hold(bank, 10**30, account="bank") == ok(hold=1)
    assert available(bank, account="bank") == ok(available=None)
    assert bank("capture", hold=1) == ok()
    assert bank("balance", account="bank") == ok(balance=-(10**30))


def test_hold_commands_are_audited(held):
    held("release", hold=1)
    hold(held, 1)
    held("capture", hold=2)
    held("capture", hold=2)
    assert held("audit", first=20)["commands"][3:] == [
        "hold",
        "release",
        "hold",
        "capture",
    ]


def undo(run):
    return run("undo")


# Every command that does more than read needs a line here. Each is accepted
# after the commands of the "busy" fixture.
CHANGING_COMMANDS = {
    "open": {"account": "cy"},
    "close": {"account": "dee"},
    "rename": {"account": "ann", "name": "anna"},
    "deposit": {"account": "ann", "amount": 1},
    "withdraw": {"account": "ann", "amount": 100},
    "transfer": {"from": "ann", "to": "dee", "amount": 100},
    "split": {
        "from": "ann",
        "to": [{"account": "bob", "weight": 2}, {"account": "dee", "weight": 1}],
        "amount": 100,
    },
    "freeze": {"account": "ann"},
    "unfreeze": {"account": "bob"},
    "set_limit": {"account": "ann", "limit": 7},
    "set_fee": {"kind": "withdraw", "rate": 5},
    "hold": {"account": "ann", "amount": 1},
    "release": {"hold": 1},
    "capture": {"hold": 1},
    "interest": {"rate": 150},
    "set_daily_limit": {"account": "ann", "amount": 7},
    "set_owner": {"account": "ann", "owner": "Ann Lee"},
    "next_day": {},
    "set_minimum": {"account": "ann", "amount": 7},
    "schedule": {"from": "ann", "to": "dee", "amount": 1, "day": 3},
    "cancel_payment": {"payment": 1},
    "batch": {
        "commands": [
            {"do": "open", "account": "cy"},
            {"do": "deposit", "account": "ann", "amount": 1},
            {"do": "capture", "hold": 1},
            {"do": "hold", "account": "ann", "amount": 1},
            {"do": "set_fee", "kind": "withdraw", "rate": 5},
        ]
    },
}


@pytest.fixture
def busy(bank):
    bank("open", account="dee")
    bank("set_fee", kind="withdraw", rate=1000)
    bank("set_fee", kind="transfer", rate=1000)
    bank("freeze", account="bob")
    bank("unfreeze", account="bob")
    bank("freeze", account="bob")
    hold(bank, 50)
    schedule(bank, "ann", "dee", 10, day=2)
    return bank


def everything(run):
    """Return the answers to all reading of all accounts."""
    seen = [run("audit"), run("accounts"), run("total"), run("payments")]
    for name in ["ann", "bob", "bank", "cy", "dee"]:
        for do in ["balance", "history", "holds", "available"]:
            seen.append(run(do, account=name))
    return seen


def next_numbers_and_settings(run):
    """Change things to show what the reading commands leave hidden."""
    return [
        run("set_fee", kind="withdraw", rate=0),
        run("set_fee", kind="transfer", rate=0),
        run("set_limit", account="ann", limit=0),
        run("set_daily_limit", account="ann", amount=None),
        run("set_minimum", account="ann", amount=0),
        run("next_day"),
        run("deposit", account="bob", amount=1),
        run("deposit", account="dee", amount=1),
        hold(run, 1),
        schedule(run, "ann", "dee", 1, day=9),
        run("payments"),
        run("history", account="dee"),
        run("history", account="bob"),
    ]


def test_every_changing_command_has_an_undo_case():
    assert set(CHANGING_COMMANDS) == set(CHANGERS)


@pytest.mark.parametrize("do", CHANGING_COMMANDS)
def test_undo_restores_everything(busy, do):
    before = everything(busy)
    assert busy(do, **CHANGING_COMMANDS[do])["ok"] is True
    assert undo(busy) == ok()
    assert everything(busy) == before


@pytest.mark.parametrize("do", CHANGING_COMMANDS)
def test_undone_command_leaves_no_hidden_trace(do):
    def fresh():
        send = new_run()
        for name in ["ann", "bob", "dee"]:
            send("open", account=name)
        send("deposit", account="ann", amount=500)
        send("set_fee", kind="withdraw", rate=1000)
        send("freeze", account="bob")
        hold(send, 50)
        schedule(send, "ann", "dee", 10, day=2)
        return send

    untouched, undone = fresh(), fresh()
    assert undone(do, **CHANGING_COMMANDS[do])["ok"] is True
    undo(undone)
    for run in (untouched, undone):
        run("unfreeze", account="bob")
    assert next_numbers_and_settings(undone) == next_numbers_and_settings(
        untouched
    )


def test_undo_goes_back_to_the_very_start(busy, run):
    while busy("audit") != audit():
        assert undo(busy) == ok()
    assert undo(busy) == refused("nothing_to_undo")
    assert busy("accounts") == listed(("bank", 0))
    assert busy("open", account="ann") == ok()
    assert busy("deposit", account="ann", amount=5) == ok(balance=5)
    assert history(busy, "ann") == ok(entries=[entry(1, "deposit", 5, 5)])
    assert hold(busy, 1) == ok(hold=1)


def test_nothing_to_undo_at_the_start(run):
    assert undo(run) == refused("nothing_to_undo")
    run("accounts")
    run("open", account="")
    assert undo(run) == refused("nothing_to_undo")


def test_undo_skips_reading_and_refused_commands(bank):
    bank("balance", account="ann")
    bank("withdraw", account="ann", amount=10**6)
    assert undo(bank) == ok()
    assert bank("balance", account="ann") == ok(balance=0)
    assert bank("audit") == audit("open", "open")


def test_undo_is_not_undone(bank):
    undo(bank)
    undo(bank)
    assert bank("audit") == audit("open")
    assert bank("balance", account="bob") == refused("unknown_account")


def batch(run, *commands):
    return run("batch", commands=list(commands))


def command(do, **fields):
    return {"do": do, **fields}


def refused_at(code, position):
    return {"ok": False, "error": code, "at": position}


def test_batch_runs_in_order_and_answers_with_the_results(bank):
    answered = batch(
        bank,
        command("deposit", account="bob", amount=5),
        command("transfer", **{"from": "bob", "to": "ann", "amount": 5}),
        command("balance", account="ann"),
    )
    assert answered == ok(results=[ok(balance=5), ok(left=0), ok(balance=505)])
    assert history(bank, "bob") == ok(
        entries=[entry(2, "deposit", 5, 5), entry(3, "transfer", -5, 0)]
    )
    assert bank("audit") == audit("open", "open", "deposit", "batch")


@pytest.mark.parametrize("do", sorted(set(CHANGING_COMMANDS) - {"batch"}))
def test_refused_batch_changes_nothing(busy, do):
    before = everything(busy)
    changing = command(do, **CHANGING_COMMANDS[do])
    answered = batch(busy, changing, command("nope"))
    assert answered == refused_at("unknown_command", 1)
    assert everything(busy) == before


def test_refused_batch_uses_no_numbers(bank):
    answered = batch(
        bank,
        command("deposit", account="bob", amount=1),
        command("hold", account="ann", amount=1),
        command("withdraw", account="ann", amount=500),
    )
    assert answered == refused_at("insufficient", 2)
    assert hold(bank, 1) == ok(hold=1)
    assert_nothing_was_recorded(bank)


def test_refused_batch_tells_the_first_refusal(bank):
    answered = batch(
        bank,
        command("deposit", account="eve", amount=1),
        command("deposit", account="ann", amount=0),
    )
    assert answered == refused_at("unknown_account", 0)
    assert bank("audit") == audit("open", "open", "deposit")


@pytest.mark.parametrize("do", ["batch", "undo"])
def test_batch_with_a_forbidden_command_is_refused_as_a_whole(bank, do):
    answered = batch(
        bank,
        command("deposit", account="ann", amount=0),
        command(do, commands=[]),
    )
    assert answered == refused("bad_command")
    assert_nothing_was_recorded(bank)


@pytest.mark.parametrize("do", [None, 5, ["undo"], {}])
def test_batch_with_an_unknown_command(bank, do):
    assert batch(bank, command(do)) == refused_at("unknown_command", 0)


def test_one_undo_takes_back_the_whole_batch(bank):
    deposit = command("deposit", account="bob", amount=1)
    batch(bank, deposit, deposit)
    assert undo(bank) == ok()
    assert_balances(bank, 500, 0)
    assert bank("audit") == audit("open", "open", "deposit")


@pytest.mark.parametrize(
    "commands, results",
    [([], []), ([{"do": "total"}], [ok(total=500)])],
)
def test_batch_that_changes_nothing_is_still_one_command(bank, commands, results):
    assert batch(bank, *commands) == ok(results=results)
    assert bank("audit", first=10)["commands"][-1] == "batch"


def test_changing_a_batch_afterwards_does_not_change_what_happened(bank):
    deposit = command("deposit", account="bob", amount=1)
    batch(bank, deposit)
    deposit["amount"] = 100
    bank("deposit", account="ann", amount=1)
    undo(bank)
    assert_balances(bank, 500, 1)


def interest(run, rate):
    return run("interest", rate=rate)


def test_interest_is_paid_out_of_bank_in_name_order(bank):
    bank("open", account="Cy")
    bank("deposit", account="Cy", amount=1000)
    bank("deposit", account="bob", amount=200)
    assert interest(bank, 150) == ok(paid=25)
    assert history(bank, "bank") == ok(entries=[entry(4, "interest", -25, -25)])
    assert history(bank, "ann")["entries"][-1] == entry(5, "interest", 7, 507)
    assert history(bank, "bob")["entries"][-1] == entry(6, "interest", 3, 203)
    assert history(bank, "Cy")["entries"][-1] == entry(7, "interest", 15, 1015)
    assert bank("total") == ok(total=1700)
    assert bank("audit", first=10)["commands"][-1] == "interest"


def test_interest_skips_bank_and_balances_not_above_zero(bank):
    set_limit(bank, 100, account="bob")
    bank("withdraw", account="bob", amount=100)
    bank("open", account="cy")
    bank("deposit", account="bank", amount=10_000)
    assert interest(bank, 10_000) == ok(paid=500)
    assert_balances(bank, 1000, -100)
    assert bank("balance", account="cy") == ok(balance=0)
    assert bank("balance", account="bank") == ok(balance=9500)


def test_interest_is_paid_to_frozen_accounts(bank):
    bank("deposit", account="bob", amount=100)
    bank("freeze", account="ann")
    assert interest(bank, 100) == ok(paid=6)
    assert_balances(bank, 505, 101)


def test_interest_counts_money_on_hold(held):
    assert interest(held, 100) == ok(paid=5)


def test_interest_below_one_cent_records_nothing(bank):
    assert interest(bank, 1) == ok(paid=0)
    assert history(bank, "bank") == ok(entries=[])
    assert history(bank, "ann") == ok(entries=[entry(1, "deposit", 500, 500)])


def test_frozen_bank_refuses_interest_and_nothing_changes(bank):
    bank("freeze", account="bank")
    assert interest(bank, 100) == refused("frozen")
    assert_balances(bank, 500, 0)
    assert history(bank, "bank") == ok(entries=[])
    assert interest(bank, 1) == ok(paid=0)


@pytest.mark.parametrize("value", [0, -1, 1.5, True, "150", None])
def test_bad_interest_rate(bank, value):
    assert interest(bank, value) == refused("bad_amount")
    assert_nothing_was_recorded(bank)


def next_day(run):
    return run("next_day")


def set_daily_limit(run, amount, account="ann"):
    return run("set_daily_limit", account=account, amount=amount)


def withdraw(run, amount, account="ann"):
    return run("withdraw", account=account, amount=amount)


def test_days_are_counted_from_one(run):
    assert next_day(run) == ok(day=2, failed=[])
    assert next_day(run) == ok(day=3, failed=[])
    assert run("audit") == audit("next_day", "next_day")


def test_history_tells_the_day_of_each_entry(bank):
    next_day(bank)
    withdraw(bank, 1)
    assert history(bank, "ann") == ok(
        entries=[
            entry(1, "deposit", 500, 500),
            entry(2, "withdraw", -1, 499, day=2),
        ]
    )


def test_set_daily_limit_answers_with_the_limit_valid_until_then(bank):
    assert set_daily_limit(bank, 100) == ok(before=None)
    assert set_daily_limit(bank, 0) == ok(before=100)
    assert set_daily_limit(bank, None) == ok(before=0)
    assert set_daily_limit(bank, None) == ok(before=None)


@pytest.mark.parametrize("value", [-1, 1.5, 0.0, True, False, "5", [1]])
@pytest.mark.parametrize("name", ["ann", "eve", "bank"])
def test_bad_daily_limit(bank, value, name):
    assert set_daily_limit(bank, value, account=name) == refused("bad_amount")
    assert set_daily_limit(bank, None) == ok(before=None)


@pytest.mark.parametrize("value", [0, 5, None])
def test_bank_has_no_daily_limit(bank, value):
    assert set_daily_limit(bank, value, account="bank") == refused("reserved")


def test_daily_limit_of_missing_account(bank):
    assert set_daily_limit(bank, 1, account="eve") == refused("unknown_account")


def test_daily_limit_adds_up_and_starts_again_the_next_day(bank):
    set_daily_limit(bank, 100)
    assert withdraw(bank, 60) == ok(balance=440, left=40)
    assert transfer(bank, "ann", "bob", 41) == refused("over_daily_limit")
    assert transfer(bank, "ann", "bob", 40) == ok(left=0)
    assert withdraw(bank, 1) == refused("over_daily_limit")
    next_day(bank)
    assert withdraw(bank, 100) == ok(balance=300, left=0)


def test_money_that_left_before_the_limit_was_set_counts(bank):
    withdraw(bank, 60)
    set_daily_limit(bank, 50)
    assert available(bank) == ok(available=0)
    assert withdraw(bank, 1) == refused("over_daily_limit")
    set_daily_limit(bank, 61)
    assert withdraw(bank, 1) == ok(balance=439, left=0)


def test_money_coming_in_does_not_raise_what_may_leave(bank):
    set_daily_limit(bank, 10)
    withdraw(bank, 10)
    bank("deposit", account="ann", amount=10)
    assert withdraw(bank, 1) == refused("over_daily_limit")


def test_fees_do_not_count_towards_the_daily_limit(fees):
    set_daily_limit(fees, 200)
    assert withdraw(fees, 100) == ok(balance=399, left=100)
    assert withdraw(fees, 100) == ok(balance=298, left=0)


def test_over_daily_limit_comes_before_insufficient(bank):
    set_daily_limit(bank, 10)
    assert withdraw(bank, 501) == refused("over_daily_limit")
    assert transfer(bank, "ann", "bob", 501) == refused("over_daily_limit")


def test_frozen_comes_before_over_daily_limit(held):
    set_daily_limit(held, 0)
    held("freeze", account="ann")
    assert withdraw(held, 1) == refused("frozen")
    assert held("capture", hold=1) == refused("frozen")


def test_capture_is_held_to_the_daily_limit(bank):
    hold(bank, 50)
    set_daily_limit(bank, 49)
    assert bank("capture", hold=1) == refused("over_daily_limit")
    assert bank("holds", account="ann") == holds((1, 50))
    assert history(bank, "ann") == ok(entries=[entry(1, "deposit", 500, 500)])
    set_daily_limit(bank, 50)
    assert bank("capture", hold=1) == ok()
    assert withdraw(bank, 1) == refused("over_daily_limit")


def test_holding_money_is_not_money_leaving(bank):
    set_daily_limit(bank, 0)
    assert hold(bank, 500) == ok(hold=1)
    assert hold(bank, 1) == refused("insufficient")


def test_available_is_the_lower_of_money_and_daily_rest(bank):
    set_daily_limit(bank, 800)
    assert available(bank) == ok(available=500)
    set_daily_limit(bank, 80)
    assert available(bank) == ok(available=80)


def test_refused_batch_takes_back_the_day_and_what_has_left(bank):
    set_daily_limit(bank, 10)
    withdraw(bank, 10)
    reply = batch(bank, command("next_day"), command("nope"))
    assert reply == refused_at("unknown_command", 1)
    assert withdraw(bank, 1) == refused("over_daily_limit")
    assert next_day(bank) == ok(day=2, failed=[])


def test_every_later_way_out_is_held_to_the_daily_limit():
    accounts = Accounts()
    accounts.open("ann")
    accounts.deposit("ann", 5, "deposit")
    accounts.set_daily_limit("ann", 1)
    with pytest.raises(Refused, match="over_daily_limit"):
        accounts._change("ann", -2, "later")
    assert accounts.balance("ann") == 5


def schedule(run, source, target, amount, day):
    fields = {"from": source, "to": target, "amount": amount, "day": day}
    return run("schedule", **fields)


def cancel(run, number):
    return run("cancel_payment", payment=number)


def payment(number, source, target, amount, day):
    fields = {"payment": number, "from": source, "to": target}
    return {**fields, "amount": amount, "day": day}


def failed(number, code):
    return {"payment": number, "error": code}


def test_payments_are_numbered_and_listed_highest_first(bank):
    assert schedule(bank, "ann", "bob", 100, day=3) == ok(payment=1)
    assert schedule(bank, "bob", "ann", 7, day=2) == ok(payment=2)
    second = payment(2, "bob", "ann", 7, 2)
    first = payment(1, "ann", "bob", 100, 3)
    assert bank("payments") == ok(payments=[second, first])
    assert bank("payments", first=1) == ok(payments=[second])
    assert_balances(bank, 500, 0)


def test_payment_runs_on_its_day_like_a_transfer(fees):
    schedule(fees, "ann", "bob", 100, day=3)
    assert next_day(fees) == ok(day=2, failed=[])
    assert_balances(fees, 500, 0)
    assert next_day(fees) == ok(day=3, failed=[])
    assert_balances(fees, 398, 100)
    assert history(fees, "ann")["entries"][1:] == [
        entry(2, "transfer", -100, 400, day=3),
        entry(4, "fee", -2, 398, day=3),
    ]
    assert fees("payments") == ok(payments=[])
    assert fees("audit", first=20)["commands"][-3:] == [
        "schedule",
        "next_day",
        "next_day",
    ]


def test_payments_are_tried_by_number_and_refused_ones_dropped(bank):
    schedule(bank, "bob", "ann", 1, day=2)
    schedule(bank, "ann", "bob", 500, day=2)
    schedule(bank, "ann", "bob", 1, day=2)
    assert next_day(bank) == ok(
        day=2, failed=[failed(1, "insufficient"), failed(3, "insufficient")]
    )
    assert_balances(bank, 0, 500)
    assert bank("payments") == ok(payments=[])
    assert next_day(bank) == ok(day=3, failed=[])


def test_payment_has_the_daily_limit_of_its_own_day(bank):
    set_daily_limit(bank, 100)
    withdraw(bank, 100)
    schedule(bank, "ann", "bob", 100, day=2)
    schedule(bank, "ann", "bob", 1, day=2)
    assert next_day(bank) == ok(day=2, failed=[failed(2, "over_daily_limit")])
    assert_balances(bank, 300, 100)


def test_frozen_and_money_are_judged_only_on_the_day(bank):
    bank("freeze", account="ann")
    assert schedule(bank, "bob", "ann", 10**6, day=2) == ok(payment=1)
    assert schedule(bank, "ann", "bob", 1, day=2) == ok(payment=2)
    assert next_day(bank) == ok(
        day=2, failed=[failed(1, "insufficient"), failed(2, "frozen")]
    )


def test_payment_reaches_a_frozen_account(bank):
    bank("freeze", account="bob")
    schedule(bank, "ann", "bob", 1, day=2)
    assert next_day(bank) == ok(day=2, failed=[])
    assert_balances(bank, 499, 1)


@pytest.mark.parametrize("day", [1, 0, -1, 2.0, True, "2", None, [2]])
def test_bad_day(bank, day):
    assert schedule(bank, "ann", "bob", 1, day=day) == refused("bad_day")
    assert schedule(bank, "eve", "eve", 1, day=day) == refused("bad_day")
    assert schedule(bank, "eve", "eve", 0, day=day) == refused("bad_amount")
    assert schedule(bank, "ann", "bob", 1, day=2) == ok(payment=1)


@pytest.mark.parametrize(
    "source, target, code",
    [("eve", "bob", "unknown_account"), ("ann", "ann", "same_account")],
)
def test_schedule_judges_the_accounts(bank, source, target, code):
    assert schedule(bank, source, target, 1, day=2) == refused(code)


def test_cancelled_payment_does_not_run(bank):
    schedule(bank, "ann", "bob", 1, day=2)
    assert cancel(bank, 1) == ok()
    assert cancel(bank, 1) == refused("unknown_payment")
    assert bank("payments") == ok(payments=[])
    assert next_day(bank) == ok(day=2, failed=[])
    assert_balances(bank, 500, 0)


@pytest.mark.parametrize("number", [0, 2, True, 1.0, "1", None, [1]])
def test_unknown_payment(bank, number):
    schedule(bank, "ann", "bob", 1, day=2)
    assert cancel(bank, number) == refused("unknown_payment")


def test_payment_whose_day_has_come_is_unknown(bank):
    schedule(bank, "ann", "bob", 1, day=2)
    next_day(bank)
    assert cancel(bank, 1) == refused("unknown_payment")


@pytest.mark.parametrize("source, target", [("ann", "bob"), ("bob", "ann")])
def test_closing_an_account_ends_its_payments(bank, source, target):
    schedule(bank, source, target, 1, day=2)
    assert bank("close", account="bob") == ok()
    assert bank("payments") == ok(payments=[])
    assert cancel(bank, 1) == refused("unknown_payment")
    assert next_day(bank) == ok(day=2, failed=[])
    assert_balances(bank, 500, 0)


def test_refused_batch_takes_back_the_payments_it_ran(bank):
    schedule(bank, "ann", "bob", 1, day=2)
    reply = batch(bank, command("next_day"), command("nope"))
    assert reply == refused_at("unknown_command", 1)
    assert_balances(bank, 500, 0)
    assert bank("payments") == ok(payments=[payment(1, "ann", "bob", 1, 2)])


def test_rename_keeps_everything_of_the_account(fees):
    fees("set_limit", account="ann", limit=50)
    fees("set_daily_limit", account="ann", amount=300)
    fees("withdraw", account="ann", amount=100)
    fees("hold", account="ann", amount=30)
    fees("hold", account="bob", amount=1)
    before = {
        do: fees(do, account="ann")
        for do in ("balance", "history", "holds", "available")
    }
    assert fees("rename", account="ann", name=" anna ") == ok()
    for do, reply in before.items():
        assert fees(do, account="anna") == reply
    assert fees("withdraw", account="anna", amount=201) == refused(
        "over_daily_limit"
    )
    assert fees("set_daily_limit", account="anna", amount=None) == ok(before=300)
    assert fees("set_limit", account="anna", limit=0) == ok(before=50)


def test_rename_reaches_holds_payments_and_lists(bank):
    bank("hold", account="ann", amount=30)
    schedule(bank, "ann", "bob", 10, 2)
    schedule(bank, "bob", "ann", 5, 3)
    bank("rename", account="ann", name="zed")
    listed = bank("payments")["payments"]
    assert [(p["payment"], p["from"], p["to"]) for p in listed] == [
        (2, "bob", "zed"),
        (1, "zed", "bob"),
    ]
    names = [entry["account"] for entry in bank("accounts")["accounts"]]
    assert names == ["bank", "bob", "zed"]
    assert bank("capture", hold=1) == ok()
    assert bank("next_day") == ok(day=2, failed=[])
    assert bank("balance", account="zed") == ok(balance=460)


def test_renamed_account_stays_frozen(bank):
    bank("freeze", account="ann")
    bank("rename", account="ann", name="anna")
    assert bank("withdraw", account="anna", amount=1) == refused("frozen")
    bank("open", account="ann")
    bank("deposit", account="ann", amount=1)
    assert bank("withdraw", account="ann", amount=1) == ok(balance=0, left=0)


def test_old_name_is_as_if_never_used(bank):
    bank("set_limit", account="ann", limit=50)
    bank("set_daily_limit", account="ann", amount=100)
    bank("withdraw", account="ann", amount=100)
    bank("hold", account="ann", amount=30)
    schedule(bank, "ann", "bob", 10, 2)
    bank("rename", account="ann", name="anna")
    assert bank("balance", account="ann") == refused("unknown_account")
    assert bank("open", account="ann") == ok()
    assert bank("balance", account="ann") == ok(balance=0)
    assert bank("history", account="ann") == ok(entries=[])
    assert bank("holds", account="ann") == ok(holds=[])
    assert bank("available", account="ann") == ok(available=0)
    assert bank("set_limit", account="ann", limit=0) == ok(before=0)
    assert bank("set_daily_limit", account="ann", amount=None) == ok(before=None)
    assert bank("close", account="ann") == ok()
    assert len(bank("payments")["payments"]) == 1


@pytest.mark.parametrize(
    "account, name, code",
    [
        ("ann", "bob", "exists"),
        ("ann", "ann", "exists"),
        ("ann", " ann ", "exists"),
        ("ann", "bank", "exists"),
        ("ann", "  ", "bad_name"),
        ("ann", "a" * 13, "bad_name"),
        ("bank", "vault", "reserved"),
        ("bank", "bank", "reserved"),
        ("eve", "bob", "unknown_account"),
    ],
)
def test_refused_rename(bank, account, name, code):
    assert bank("rename", account=account, name=name) == refused(code)
    assert_balances(bank, 500, 0)


def test_closed_account_keeps_its_name(bank):
    bank("close", account="bob")
    assert bank("rename", account="bob", name="rob") == refused("closed")
    assert bank("rename", account="ann", name="bob") == refused("exists")


def test_rename_can_be_undone_and_taken_back_by_a_batch(bank):
    rename = {"do": "rename", "account": "ann", "name": "anna"}
    assert bank("batch", commands=[rename, rename])["ok"] is False
    assert bank("balance", account="ann") == ok(balance=500)
    bank("batch", commands=[rename])
    assert bank("balance", account="anna") == ok(balance=500)
    bank("undo")
    assert bank("balance", account="ann") == ok(balance=500)
    assert bank("balance", account="anna") == refused("unknown_account")


OWNER = "Ann Lee"


def set_owner(run, owner, account="ann", **fields):
    return run("set_owner", account=account, owner=owner, **fields)


@pytest.fixture
def owned(bank):
    """Like bank, with Ann's account owned, hold 1 and payment 1 from it."""
    hold(bank, 100)
    schedule(bank, "ann", "bob", 10, day=2)
    set_owner(bank, OWNER)
    return bank


# Commands that need the owner of "ann". Each is accepted from the owner.
OWNER_COMMANDS = [
    command("withdraw", account="ann", amount=1),
    command("transfer", **{"from": "ann", "to": "bob", "amount": 1}),
    command(
        "split",
        **{"from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 1},
    ),
    command("freeze", account="ann"),
    command("unfreeze", account="ann"),
    command("set_limit", account="ann", limit=1),
    command("set_daily_limit", account="ann", amount=1),
    command("set_owner", account="ann", owner="Cy"),
    command("set_owner", account="ann", owner=None),
    command("set_minimum", account="ann", amount=1),
    command("rename", account="ann", name="anna"),
    command("hold", account="ann", amount=1),
    command("release", hold=1),
    command("capture", hold=1),
    command("schedule", **{"from": "ann", "to": "bob", "amount": 1, "day": 3}),
    command("cancel_payment", payment=1),
]
# "close" needs an empty account and has tests of its own.
FREE_COMMANDS = {"open", "deposit", "set_fee", "interest", "next_day", "batch"}


def test_every_changing_command_is_judged_for_owners():
    judged = {fields["do"] for fields in OWNER_COMMANDS}
    assert judged | FREE_COMMANDS | {"close"} == set(CHANGERS)


@pytest.mark.parametrize("fields", OWNER_COMMANDS)
@pytest.mark.parametrize("by", [{}, {"by": None}, {"by": "Cy"}, {"by": " Ann Lee "}])
def test_only_the_owner_may(owned, fields, by):
    before = everything(owned)
    assert owned(**fields, **by) == refused("not_allowed")
    assert everything(owned) == before
    assert owned(**fields, by=OWNER)["ok"] is True


def test_set_owner_answers_with_the_owner_before(bank):
    assert set_owner(bank, " Ann Lee ") == ok(before=None)
    assert set_owner(bank, "Cy", by=OWNER) == ok(before=OWNER)
    assert set_owner(bank, None, by="Cy") == ok(before="Cy")
    assert bank("withdraw", account="ann", amount=1)["ok"] is True


@pytest.mark.parametrize("name", ["", "  ", "a" * 13])
def test_bad_owner(owned, name):
    assert set_owner(owned, name) == refused("bad_name")


def test_money_in_and_reading_need_no_permission(owned):
    assert owned("deposit", account="ann", amount=1) == ok(balance=501)
    assert transfer(owned, "bob", "ann", 1) == refused("insufficient")
    for do in ["balance", "history", "holds", "available"]:
        assert owned(do, account="ann", by="Cy")["ok"] is True


@pytest.mark.parametrize(
    "fields, code",
    [
        (command("withdraw", account="ann", amount=0), "bad_amount"),
        (command("withdraw", account="ann", amount=999), "not_allowed"),
        (command("hold", account="ann", amount=999), "not_allowed"),
        (command("close", account="ann"), "not_allowed"),
        (command("rename", account="ann", name="bob"), "not_allowed"),
        (command("set_limit", account="ann", limit=-1), "bad_amount"),
        (command("transfer", **{"from": "ann", "to": "eve", "amount": 1}),
         "unknown_account"),
        (command("schedule", **{"from": "ann", "to": "bob", "amount": 1, "day": 1}),
         "bad_day"),
    ],
)
def test_where_not_allowed_stands_among_the_errors(owned, fields, code):
    assert owned(**fields) == refused(code)


def test_closed_comes_before_not_allowed(owned):
    owned("open", account="cy")
    owned("close", account="cy")
    assert transfer(owned, "ann", "cy", 1) == refused("closed")


@pytest.mark.parametrize("do", ["withdraw", "capture"])
def test_not_allowed_comes_before_frozen(owned, do):
    owned("freeze", account="ann", by=OWNER)
    assert owned(do, account="ann", amount=1, hold=1) == refused("not_allowed")


def test_closing_needs_the_owner(bank):
    set_owner(bank, "Bo", account="bob")
    assert bank("close", account="bob") == refused("not_allowed")
    assert bank("close", account="bob", by="Bo") == ok()


def test_closing_a_target_needs_the_owners_of_payments_to_it(bank):
    schedule(bank, "ann", "bob", 10, day=2)
    set_owner(bank, OWNER)
    assert bank("close", account="bob") == refused("not_allowed")
    assert bank("close", account="bob", by=OWNER) == ok()
    assert bank("payments") == ok(payments=[])


def test_owner_stays_with_a_renamed_account(owned):
    owned("rename", account="ann", name="anna", by=OWNER)
    assert owned("freeze", account="anna") == refused("not_allowed")
    assert owned("open", account="ann") == ok()
    assert owned("freeze", account="ann") == ok()


def test_planned_payments_and_interest_need_no_permission(owned):
    set_owner(owned, "Boss", account="bank")
    schedule_fields = {"from": "bank", "to": "bob", "amount": 1, "day": 2}
    assert owned("schedule", **schedule_fields) == refused("not_allowed")
    assert owned("schedule", **schedule_fields, by="Boss") == ok(payment=2)
    assert owned("interest", rate=100) == ok(paid=5)
    assert owned("next_day") == ok(day=2, failed=[])
    assert_balances(owned, 495, 11)
    assert owned("withdraw", account="bank", amount=1) == refused("not_allowed")


def test_each_command_in_a_batch_has_its_own_by(owned):
    mine = command("withdraw", account="ann", amount=1, by=OWNER)
    bare = command("withdraw", account="ann", amount=1)
    assert owned("batch", commands=[mine, bare], by=OWNER) == refused_at(
        "not_allowed", 1
    )
    assert owned("balance", account="ann") == ok(balance=500)
    assert owned("batch", commands=[command("next_day"), mine])["ok"] is True
    assert owned("balance", account="ann") == ok(balance=489)


def test_undo_needs_no_permission_and_keeps_who_gave_what(owned):
    owned("withdraw", account="ann", amount=1, by=OWNER)
    owned("withdraw", account="ann", amount=2, by=OWNER)
    assert undo(owned) == ok()
    assert owned("balance", account="ann") == ok(balance=499)


def test_every_later_way_out_needs_the_owner():
    accounts = Accounts()
    accounts.open("ann")
    accounts.deposit("ann", 5, "deposit")
    accounts.set_owner("ann", OWNER)
    with pytest.raises(Refused, match="not_allowed"):
        accounts._change("ann", -2, "later")
    assert accounts.balance("ann") == 5


def set_minimum(run, amount, account="ann", **fields):
    return run("set_minimum", account=account, amount=amount, **fields)


@pytest.fixture
def saver(run):
    """Accounts where ann has 500, may go 100 below zero and must keep 200."""
    run("open", account="ann")
    run("open", account="bob")
    run("deposit", account="ann", amount=500)
    run("set_limit", account="ann", limit=100)
    set_minimum(run, 200)
    return run


def test_set_minimum_answers_the_one_before(saver):
    assert set_minimum(saver, 300) == ok(before=200)
    assert set_minimum(saver, 0) == ok(before=300)
    assert set_minimum(saver, 0) == ok(before=0)


@pytest.mark.parametrize("value", [-1, 1.5, True, "5", None])
def test_bad_minimum(saver, value):
    assert set_minimum(saver, value) == refused("bad_amount")
    assert set_minimum(saver, 0) == ok(before=200)


def test_minimum_of_bank_and_missing_or_closed_accounts(saver):
    assert set_minimum(saver, 0, account="bank") == refused("reserved")
    assert set_minimum(saver, 0, account="eve") == refused("unknown_account")
    saver("close", account="bob")
    assert set_minimum(saver, 0, account="bob") == refused("closed")


def test_minimum_needs_the_owner(saver):
    saver("set_owner", account="ann", owner="Al")
    assert set_minimum(saver, 900) == refused("not_allowed")
    assert set_minimum(saver, 0, by="Al") == ok(before=200)


@pytest.mark.parametrize("do", ["withdraw", "hold"])
def test_only_what_is_above_the_minimum_can_be_used(saver, do):
    assert saver("available", account="ann") == ok(available=300)
    assert saver(do, account="ann", amount=301) == refused("insufficient")
    assert saver(do, account="ann", amount=300)["ok"] is True
    assert saver("available", account="ann") == ok(available=0)


def test_transfer_and_its_fee_keep_the_minimum(saver):
    saver("set_fee", kind="transfer", rate=1000)
    fields = {"from": "ann", "to": "bob"}
    assert saver("transfer", **fields, amount=300) == refused("insufficient")
    assert saver("transfer", **fields, amount=272) == ok(left=1)


def test_planned_payment_keeps_the_minimum(saver):
    saver("schedule", **{"from": "ann", "to": "bob", "amount": 301, "day": 2})
    assert saver("next_day") == ok(
        day=2, failed=[{"payment": 1, "error": "insufficient"}]
    )


def test_credit_counts_again_without_a_minimum(saver):
    set_minimum(saver, 0)
    assert saver("available", account="ann") == ok(available=600)


@pytest.mark.parametrize("value", [501, 1000])
def test_minimum_the_account_does_not_have(saver, value):
    assert set_minimum(saver, value) == refused("insufficient")
    assert set_minimum(saver, 500) == ok(before=200)


def test_money_on_hold_does_not_count_for_the_minimum(saver):
    set_minimum(saver, 0)
    saver("hold", account="ann", amount=100)
    assert set_minimum(saver, 401) == refused("insufficient")
    assert set_minimum(saver, 400) == ok(before=0)
    assert saver("capture", hold=1) == ok()
    assert saver("balance", account="ann") == ok(balance=400)


def test_account_below_zero_can_only_have_no_minimum(saver):
    set_minimum(saver, 0)
    saver("withdraw", account="ann", amount=550)
    assert set_minimum(saver, 1) == refused("insufficient")
    assert set_minimum(saver, 0) == ok(before=0)


def test_account_with_a_minimum_cannot_be_closed(saver):
    saver("withdraw", account="ann", amount=300)
    assert saver("close", account="ann") == refused("not_empty")


def test_minimum_stays_with_a_renamed_account(saver):
    saver("rename", account="ann", name="anna")
    assert saver("available", account="anna") == ok(available=300)
    saver("open", account="ann")
    assert set_minimum(saver, 0) == ok(before=0)


def test_undo_takes_back_a_minimum(saver):
    set_minimum(saver, 400)
    saver("undo")
    assert saver("available", account="ann") == ok(available=300)


def split(run, amount, *receivers, source="ann", **fields):
    to = [{"account": name, "weight": weight} for name, weight in receivers]
    return run("split", **{"from": source}, to=to, amount=amount, **fields)


@pytest.fixture
def group(bank):
    """Like bank, with an empty account for Cid as well."""
    bank("open", account="cid")
    return bank


def balances(run, *names):
    return [run("balance", account=name)["balance"] for name in names]


@pytest.mark.parametrize(
    "amount, weights, shares",
    [
        (100, [2, 1], [67, 33]),
        (100, [1, 2], [33, 67]),
        (100, [1, 1, 1], [34, 33, 33]),
        (101, [1, 1, 1], [34, 34, 33]),
        (10, [1, 4, 2], [1, 6, 3]),
        (1, [1, 1], [1, 0]),
        (1, [1, 2], [0, 1]),
        (90, [1, 2], [30, 60]),
        (7, [5], [7]),
        (10**20 + 1, [1, 1], [5 * 10**19 + 1, 5 * 10**19]),
    ],
)
def test_shares(amount, weights, shares):
    assert divide(amount, weights) == shares


def test_split_moves_the_shares_and_answers_with_them(group):
    assert split(group, 100, ("cid", 1), ("bob", 2)) == ok(shares=[33, 67])
    assert balances(group, "ann", "bob", "cid") == [400, 67, 33]


def test_split_records_the_receivers_in_their_order(group):
    split(group, 100, ("cid", 1), ("bob", 2))
    assert history(group, "ann")["entries"][1:] == [entry(2, "split", -100, 400)]
    assert history(group, "cid") == ok(entries=[entry(3, "split", 33, 33)])
    assert history(group, "bob") == ok(entries=[entry(4, "split", 67, 67)])


def test_share_of_nothing_is_not_recorded(group):
    assert split(group, 1, ("bob", 1), ("cid", 1)) == ok(shares=[1, 0])
    assert history(group, "cid") == ok(entries=[])


def test_split_costs_the_fee_of_one_transfer(group):
    set_fee(group, "transfer", 150)
    # 1.5% of 100 is 1; of each share of 50 it would be 0.
    assert split(group, 100, ("bob", 1), ("cid", 1)) == ok(shares=[50, 50])
    assert balances(group, "ann", "bob", "cid", "bank") == [399, 50, 50, 1]
    assert history(group, "ann")["entries"][-1] == entry(5, "fee", -1, 399)


def test_split_from_bank_costs_nothing(group):
    set_fee(group, "transfer", 1000)
    split(group, 100, ("bob", 1), source="bank")
    assert balances(group, "bank", "bob") == [-100, 100]


@pytest.mark.parametrize("weight", [0, -1, 1.5, 1.0, True, "1", None, [1]])
def test_bad_weight(group, weight):
    reply = split(group, 10, ("bob", 1), ("eve", weight))
    assert reply == refused("bad_amount")
    assert balances(group, "ann", "bob") == [500, 0]


@pytest.mark.parametrize("amount", [0, -1, 1.5, True, "5", None])
def test_split_of_a_bad_amount(group, amount):
    assert split(group, amount, ("bob", 1)) == refused("bad_amount")


def test_split_over_nobody_is_refused(group):
    assert split(group, 10) == refused("bad_command")
    assert balances(group, "ann") == [500]


@pytest.mark.parametrize(
    "receivers",
    [[("bob", 1), ("bob", 1)], [("ann", 1)], [("bob", 1), ("ann", 1)]],
)
def test_split_naming_an_account_twice(group, receivers):
    assert split(group, 10, *receivers) == refused("same_account")
    assert balances(group, "ann", "bob") == [500, 0]


def test_unknown_account_comes_before_same_account(group):
    reply = split(group, 10, ("bob", 1), ("bob", 1), ("eve", 1))
    assert reply == refused("unknown_account")


@pytest.mark.parametrize(
    "setting, fields, code",
    [
        ("freeze", {}, "frozen"),
        ("set_daily_limit", {"amount": 99}, "over_daily_limit"),
        ("set_minimum", {"amount": 401}, "insufficient"),
    ],
)
def test_split_is_judged_for_the_whole_amount(group, setting, fields, code):
    group(setting, account="ann", **fields)
    assert split(group, 100, ("bob", 1), ("cid", 1)) == refused(code)
    assert balances(group, "ann", "bob", "cid") == [500, 0, 0]


def test_split_fee_must_be_covered(group):
    set_fee(group, "transfer", 100)
    assert split(group, 500, ("bob", 1)) == refused("insufficient")


def test_split_reaches_a_frozen_account(group):
    group("freeze", account="bob")
    assert split(group, 10, ("bob", 1)) == ok(shares=[10])


def test_split_in_a_refused_batch_is_taken_back(group):
    fields = {"from": "ann", "to": [{"account": "bob", "weight": 1}]}
    inner = command("split", **fields, amount=10)
    assert batch(group, inner, command("nope")) == refused_at(
        "unknown_command", 1
    )
    assert balances(group, "ann", "bob") == [500, 0]


def day_row(account, start=0, money_in=0, out=0, fees=0, end=0):
    figures = {"start": start, "in": money_in, "out": out, "fees": fees}
    return {"account": account, **figures, "end": end}


def summary(run, day, **fields):
    return run("summary", day=day, **fields)


def rows(run, day):
    return {row["account"]: row for row in summary(run, day)["accounts"]}


def test_summary_lists_every_account_in_list_order(group):
    assert summary(group, 1) == ok(
        accounts=[
            day_row("bank"),
            day_row("ann", money_in=500, end=500),
            day_row("bob"),
            day_row("cid"),
        ]
    )


def test_summary_tells_money_in_out_and_fees_apart(fees):
    fees("withdraw", account="ann", amount=100)
    fees("transfer", **{"from": "ann", "to": "bob", "amount": 100})
    assert rows(fees, 1) == {
        "bank": day_row("bank", money_in=3, end=3),
        "ann": day_row("ann", money_in=500, out=200, fees=3, end=297),
        "bob": day_row("bob", money_in=100, end=100),
    }


def test_summary_of_each_day_starts_where_the_one_before_ended(bank):
    bank("next_day")
    bank("next_day")
    bank("withdraw", account="ann", amount=30)
    bank("next_day")
    assert rows(bank, 1)["ann"] == day_row("ann", money_in=500, end=500)
    assert rows(bank, 2)["ann"] == day_row("ann", start=500, end=500)
    assert rows(bank, 3)["ann"] == day_row("ann", start=500, out=30, end=470)
    assert rows(bank, 4)["ann"] == day_row("ann", start=470, end=470)


def test_summary_counts_planned_payments_on_their_day(bank):
    bank("schedule", **{"from": "ann", "to": "bob", "amount": 50, "day": 2})
    bank("next_day")
    assert rows(bank, 1)["bob"] == day_row("bob")
    assert rows(bank, 2)["bob"] == day_row("bob", money_in=50, end=50)


def test_summary_counts_interest_as_out_of_bank(bank):
    bank("interest", rate=100)
    assert rows(bank, 1)["bank"] == day_row("bank", out=5, end=-5)


def test_summary_follows_a_rename_and_leaves_out_closed_accounts(bank):
    bank("rename", account="ann", name="amy")
    bank("close", account="bob")
    assert summary(bank, 1) == ok(
        accounts=[day_row("bank"), day_row("amy", money_in=500, end=500)]
    )


def test_summary_forgets_what_was_undone(bank):
    bank("withdraw", account="ann", amount=30)
    bank("undo")
    assert rows(bank, 1)["ann"] == day_row("ann", money_in=500, end=500)


@pytest.mark.parametrize("day", [0, -1, 2, 1.0, True, "1", None, [1]])
def test_summary_of_a_bad_day(bank, day):
    assert summary(bank, day) == refused("bad_day")


def test_summary_takes_first(bank):
    first = summary(bank, 1, first=1)
    assert first == ok(accounts=[day_row("bank")])
    assert summary(bank, 1, first=0) == refused("bad_amount")
