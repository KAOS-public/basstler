import json
import subprocess
import sys
from pathlib import Path

import pytest

from accounts import Accounts
from shares import divide

MAIN = Path(__file__).resolve().parent.parent / "main.py"


@pytest.fixture
def send():
    """Sends one command to a running program and returns its answer.

    Reading the answer while input stays open checks that the program replies
    before it gets the next command.
    """
    process = subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )

    def send_command(do, **fields):
        process.stdin.write(json.dumps({"do": do, **fields}) + "\n")
        process.stdin.flush()
        return json.loads(process.stdout.readline())

    yield send_command
    process.stdin.close()
    assert process.wait(timeout=5) == 0
    process.stdout.close()


def refused(code):
    return {"ok": False, "error": code}


def test_open_starts_at_zero(send):
    assert send("open", account="ann") == {"ok": True}
    assert send("balance", account="ann") == {"ok": True, "balance": 0}


def test_open_name_in_use(send):
    send("open", account="ann")
    send("deposit", account="ann", amount=5)
    assert send("open", account="ann") == refused("exists")
    assert send("balance", account="ann") == {"ok": True, "balance": 5}


def test_deposit_and_withdraw(send):
    send("open", account="ann")
    assert send("deposit", account="ann", amount=500) == {"ok": True, "balance": 500}
    assert send("withdraw", account="ann", amount=200) == {"ok": True, "balance": 300}
    assert send("withdraw", account="ann", amount=300) == {"ok": True, "balance": 0}


def test_cannot_go_below_zero(send):
    send("open", account="ann")
    send("deposit", account="ann", amount=100)
    assert send("withdraw", account="ann", amount=101) == refused("insufficient")
    assert send("balance", account="ann") == {"ok": True, "balance": 100}


def test_accounts_are_separate(send):
    send("open", account="ann")
    send("open", account="bob")
    send("deposit", account="ann", amount=7)
    assert send("balance", account="bob") == {"ok": True, "balance": 0}


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
@pytest.mark.parametrize("amount", [0, -1, 1.5, 5.0, True, "5", None, [1]])
def test_bad_amount(send, do, amount):
    send("open", account="ann")
    assert send(do, account="ann", amount=amount) == refused("bad_amount")
    assert send("balance", account="ann") == {"ok": True, "balance": 0}


@pytest.mark.parametrize("do", [
    "deposit", "withdraw", "balance", "history", "freeze", "unfreeze", "set_limit",
    "close", "hold", "available", "set_daily_limit",
])
def test_unknown_account(send, do):
    answer = send(do, account="ann", amount=1, limit=1)
    assert answer == refused("unknown_account")


@pytest.mark.parametrize("do", ["shut", "", 1, None, ["open"]])
def test_unknown_command(send, do):
    assert send(do, account="ann", amount=0) == refused("unknown_command")


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
def test_bad_amount_comes_before_unknown_account(send, do):
    assert send(do, account="ann", amount=0) == refused("bad_amount")


def transfer(send, sender, receiver, amount):
    return send("transfer", **{"from": sender, "to": receiver, "amount": amount})


@pytest.fixture
def ann_and_bob(send):
    send("open", account="ann")
    send("open", account="bob")
    send("deposit", account="ann", amount=100)


def balances(send):
    return [send("balance", account=name)["balance"] for name in ("ann", "bob")]


@pytest.mark.parametrize("amount, left", [(40, [60, 40]), (100, [0, 100])])
def test_transfer(send, ann_and_bob, amount, left):
    assert transfer(send, "ann", "bob", amount) == {"ok": True}
    assert balances(send) == left


@pytest.mark.parametrize(
    "sender, receiver, amount, code",
    [
        ("ann", "ann", 1, "same_account"),
        ("ann", "ann", 101, "same_account"),
        ("eve", "eve", 1, "same_account"),
        ("ann", "ann", 0, "bad_amount"),
        ("eve", "bob", 1, "unknown_account"),
        ("ann", "eve", 1, "unknown_account"),
        ("ann", "eve", 101, "unknown_account"),
        ("eve", "bob", 0, "bad_amount"),
        ("ann", "bob", 101, "insufficient"),
    ],
)
def test_refused_transfer(send, ann_and_bob, sender, receiver, amount, code):
    assert transfer(send, sender, receiver, amount) == refused(code)
    assert balances(send) == [100, 0]


def entry(number, kind, amount, balance, day=1):
    return {
        "number": number,
        "kind": kind,
        "amount": amount,
        "balance": balance,
        "day": day,
    }


def history(send, name):
    answer = send("history", account=name)
    assert answer["ok"] is True
    return answer["entries"]


def test_new_account_has_empty_history(send):
    send("open", account="ann")
    assert send("history", account="ann") == {"ok": True, "entries": []}


def test_history_of_deposit_and_withdraw(send):
    send("open", account="ann")
    send("deposit", account="ann", amount=500)
    send("withdraw", account="ann", amount=200)
    assert history(send, "ann") == [
        entry(1, "deposit", 500, 500),
        entry(2, "withdraw", -200, 300),
    ]


def test_transfer_records_sender_before_receiver(send, ann_and_bob):
    transfer(send, "ann", "bob", 40)
    transfer(send, "bob", "ann", 10)
    assert history(send, "ann") == [
        entry(1, "deposit", 100, 100),
        entry(2, "transfer", -40, 60),
        entry(5, "transfer", 10, 70),
    ]
    assert history(send, "bob") == [
        entry(3, "transfer", 40, 40),
        entry(4, "transfer", -10, 30),
    ]


def test_refused_commands_leave_no_entry_and_use_no_number(send, ann_and_bob):
    send("withdraw", account="ann", amount=101)
    send("deposit", account="ann", amount=0)
    send("open", account="ann")
    transfer(send, "ann", "eve", 1)
    transfer(send, "ann", "bob", 101)
    send("deposit", account="bob", amount=1)
    assert history(send, "ann") == [entry(1, "deposit", 100, 100)]
    assert history(send, "bob") == [entry(2, "deposit", 1, 1)]


def test_change_of_zero_is_not_recorded():
    # No command accepts an amount of zero, so this asks the accounts directly.
    accounts = Accounts()
    accounts.open("ann")
    accounts.deposit("ann", 0, "deposit")
    assert accounts.history("ann") == []


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
def test_freeze_and_unfreeze_may_be_repeated(send, do):
    send("open", account="ann")
    assert send(do, account="ann") == {"ok": True}
    assert send(do, account="ann") == {"ok": True}


@pytest.mark.parametrize(
    "do, amount", [("deposit", 1), ("withdraw", 1), ("withdraw", 101)]
)
def test_frozen_balance_cannot_change(send, ann_and_bob, do, amount):
    send("freeze", account="ann")
    assert send(do, account="ann", amount=amount) == refused("frozen")
    assert balances(send) == [100, 0]


@pytest.mark.parametrize(
    "frozen, sender, receiver, amount",
    [
        ("ann", "ann", "bob", 1),
        ("ann", "ann", "bob", 101),
        ("bob", "ann", "bob", 1),
        ("bob", "ann", "bob", 101),
        ("ann", "bob", "ann", 1),  # Bob has nothing to send.
    ],
)
def test_frozen_transfer(send, ann_and_bob, frozen, sender, receiver, amount):
    send("freeze", account=frozen)
    assert transfer(send, sender, receiver, amount) == refused("frozen")
    assert balances(send) == [100, 0]


@pytest.mark.parametrize(
    "sender, receiver, amount, code",
    [
        ("ann", "ann", 1, "same_account"),
        ("ann", "eve", 1, "unknown_account"),
        ("eve", "ann", 1, "unknown_account"),
        ("ann", "bob", 0, "bad_amount"),
    ],
)
def test_errors_before_frozen(send, ann_and_bob, sender, receiver, amount, code):
    send("freeze", account="ann")
    assert transfer(send, sender, receiver, amount) == refused(code)


@pytest.mark.parametrize("do", ["deposit", "withdraw"])
def test_bad_amount_comes_before_frozen(send, ann_and_bob, do):
    send("freeze", account="ann")
    assert send(do, account="ann", amount=0) == refused("bad_amount")


def test_everything_else_stays_possible_while_frozen(send, ann_and_bob):
    send("freeze", account="ann")
    assert send("balance", account="ann") == {"ok": True, "balance": 100}
    assert history(send, "ann") == [entry(1, "deposit", 100, 100)]
    assert send("open", account="ann") == refused("exists")
    assert send("deposit", account="bob", amount=1) == {"ok": True, "balance": 1}


def test_unfreeze_allows_changes_again(send, ann_and_bob):
    send("freeze", account="ann")
    send("freeze", account="ann")
    send("withdraw", account="ann", amount=1)
    send("unfreeze", account="ann")
    assert send("withdraw", account="ann", amount=40) == {"ok": True, "balance": 60}
    # Freezing and refused commands leave no entry and use no number.
    assert history(send, "ann") == [
        entry(1, "deposit", 100, 100),
        entry(2, "withdraw", -40, 60),
    ]


def set_limit(send, name, limit):
    return send("set_limit", account=name, limit=limit)


def test_limit_lets_balance_go_below_zero(send, ann_and_bob):
    assert set_limit(send, "ann", 300) == {"ok": True}
    assert send("withdraw", account="ann", amount=400) == {"ok": True, "balance": -300}
    assert send("withdraw", account="ann", amount=1) == refused("insufficient")
    assert send("deposit", account="ann", amount=1) == {"ok": True, "balance": -299}


def test_limit_applies_to_transfers(send, ann_and_bob):
    set_limit(send, "ann", 50)
    assert transfer(send, "ann", "bob", 151) == refused("insufficient")
    assert transfer(send, "ann", "bob", 150) == {"ok": True}
    assert balances(send) == [-50, 150]


def test_limit_belongs_to_one_account(send, ann_and_bob):
    set_limit(send, "ann", 300)
    assert send("withdraw", account="bob", amount=1) == refused("insufficient")


@pytest.mark.parametrize("limit, answer", [
    (31, {"ok": True}),
    (30, {"ok": True}),
    (29, refused("insufficient")),
    (0, refused("insufficient")),
])
def test_limit_must_cover_present_balance(send, ann_and_bob, limit, answer):
    set_limit(send, "ann", 50)
    send("withdraw", account="ann", amount=130)
    assert set_limit(send, "ann", limit) == answer


def test_refused_limit_keeps_the_old_one(send, ann_and_bob):
    set_limit(send, "ann", 50)
    send("withdraw", account="ann", amount=130)
    set_limit(send, "ann", 29)
    assert send("withdraw", account="ann", amount=20) == {"ok": True, "balance": -50}


def test_limit_of_zero_removes_the_credit(send, ann_and_bob):
    set_limit(send, "ann", 300)
    assert set_limit(send, "ann", 0) == {"ok": True}
    assert send("withdraw", account="ann", amount=101) == refused("insufficient")


@pytest.mark.parametrize("limit", [-1, 1.5, 5.0, True, "5", None, [1]])
def test_bad_limit(send, ann_and_bob, limit):
    assert set_limit(send, "ann", limit) == refused("bad_amount")
    assert set_limit(send, "eve", limit) == refused("bad_amount")
    assert send("withdraw", account="ann", amount=101) == refused("insufficient")


def test_limit_can_be_set_while_frozen_without_an_entry(send, ann_and_bob):
    send("freeze", account="ann")
    assert set_limit(send, "ann", 10) == {"ok": True}
    assert send("withdraw", account="ann", amount=101) == refused("frozen")
    send("unfreeze", account="ann")
    send("withdraw", account="ann", amount=110)
    assert history(send, "ann") == [
        entry(1, "deposit", 100, 100),
        entry(2, "withdraw", -110, -10),
    ]


def audit(send):
    answer = send("audit")
    assert answer["ok"] is True
    return answer["commands"]


def test_audit_starts_empty(send):
    assert send("audit") == {"ok": True, "commands": []}


def test_audit_lists_accepted_commands_oldest_first(send, ann_and_bob):
    transfer(send, "ann", "bob", 40)
    send("withdraw", account="ann", amount=1)
    send("freeze", account="ann")
    send("unfreeze", account="ann")
    set_limit(send, "ann", 10)
    assert audit(send) == [
        "open", "open", "deposit",
        "transfer", "withdraw", "freeze", "unfreeze", "set_limit",
    ]


def test_audit_keeps_commands_that_change_nothing(send):
    send("open", account="ann")
    send("unfreeze", account="ann")
    set_limit(send, "ann", 0)
    assert audit(send) == ["open", "unfreeze", "set_limit"]


def test_audit_leaves_out_commands_that_only_read(send):
    send("open", account="ann")
    send("balance", account="ann")
    send("history", account="ann")
    send("audit")
    assert audit(send) == ["open"]


def test_audit_leaves_out_refused_commands(send):
    send("open", account="ann")
    send("open", account="ann")
    send("deposit", account="ann", amount=0)
    send("withdraw", account="ann", amount=1)
    send("freeze", account="eve")
    send("shut", account="ann")
    assert audit(send) == ["open"]


def set_fee(send, kind, amount):
    return send("set_fee", kind=kind, amount=amount)


@pytest.fixture
def fees(send, ann_and_bob):
    assert set_fee(send, "withdraw", 25) == {"ok": True}
    assert set_fee(send, "transfer", 10) == {"ok": True}


def balance_of(send, name):
    return send("balance", account=name)["balance"]


def test_bank_exists_from_the_start(send):
    assert send("balance", account="bank") == {"ok": True, "balance": 0}
    assert history(send, "bank") == []
    assert send("open", account="bank") == refused("exists")


def test_fees_start_at_zero(send, ann_and_bob):
    send("withdraw", account="ann", amount=1)
    transfer(send, "ann", "bob", 1)
    assert balance_of(send, "ann") == 98
    assert history(send, "bank") == []


def test_withdraw_takes_the_fee(send, fees):
    answer = send("withdraw", account="ann", amount=40)
    assert answer == {"ok": True, "balance": 35}
    assert history(send, "ann")[1:] == [
        entry(2, "withdraw", -40, 60),
        entry(3, "fee", -25, 35),
    ]
    assert history(send, "bank") == [entry(4, "fee", 25, 25)]


def test_transfer_takes_the_fee_after_its_own_entries(send, fees):
    assert transfer(send, "ann", "bob", 40) == {"ok": True}
    assert balances(send) == [50, 40]
    assert history(send, "ann")[1:] == [
        entry(2, "transfer", -40, 60),
        entry(4, "fee", -10, 50),
    ]
    assert history(send, "bob") == [entry(3, "transfer", 40, 40)]
    assert history(send, "bank") == [entry(5, "fee", 10, 10)]


def test_transfer_to_the_bank_pays_the_fee_too(send, fees):
    assert transfer(send, "ann", "bank", 90) == {"ok": True}
    assert balance_of(send, "ann") == 0
    assert history(send, "bank") == [
        entry(3, "transfer", 90, 90),
        entry(5, "fee", 10, 100),
    ]


@pytest.mark.parametrize("amount, answer", [
    (75, {"ok": True, "balance": 0}),
    (76, refused("insufficient")),
])
def test_withdraw_needs_amount_and_fee(send, fees, amount, answer):
    assert send("withdraw", account="ann", amount=amount) == answer


def test_refused_for_the_fee_changes_nothing(send, fees):
    assert transfer(send, "ann", "bob", 91) == refused("insufficient")
    assert balances(send) == [100, 0]
    assert balance_of(send, "bank") == 0
    send("deposit", account="bob", amount=1)
    assert history(send, "bob") == [entry(2, "deposit", 1, 1)]


def test_limit_covers_the_fee(send, fees):
    set_limit(send, "ann", 25)
    answer = send("withdraw", account="ann", amount=100)
    assert answer == {"ok": True, "balance": -25}


def test_bank_pays_no_fee_and_has_no_lower_bound(send, fees):
    answer = send("withdraw", account="bank", amount=500)
    assert answer == {"ok": True, "balance": -500}
    assert transfer(send, "bank", "bob", 500) == {"ok": True}
    assert balance_of(send, "bank") == -1000
    assert [e["kind"] for e in history(send, "bank")] == ["withdraw", "transfer"]


@pytest.mark.parametrize("limit", [0, 5])
def test_limit_never_binds_the_bank(send, limit):
    send("withdraw", account="bank", amount=50)
    assert set_limit(send, "bank", limit) == {"ok": True}
    answer = send("withdraw", account="bank", amount=50)
    assert answer == {"ok": True, "balance": -100}


def test_frozen_bank_cannot_receive_a_fee(send, fees):
    send("freeze", account="bank")
    assert send("withdraw", account="ann", amount=1) == refused("frozen")
    assert transfer(send, "ann", "bob", 1) == refused("frozen")
    assert balances(send) == [100, 0]
    set_fee(send, "withdraw", 0)
    assert send("withdraw", account="ann", amount=1) == {"ok": True, "balance": 99}


def test_fee_can_be_removed(send, fees):
    set_fee(send, "withdraw", 0)
    answer = send("withdraw", account="ann", amount=100)
    assert answer == {"ok": True, "balance": 0}


@pytest.mark.parametrize("amount", [-1, 1.5, 5.0, True, "5", None, [1]])
def test_bad_fee(send, fees, amount):
    assert set_fee(send, "withdraw", amount) == refused("bad_amount")
    answer = send("withdraw", account="ann", amount=1)
    assert answer == {"ok": True, "balance": 74}


@pytest.mark.parametrize("kind", ["deposit", "", 1, None, ["withdraw"]])
def test_fee_of_an_unknown_kind(send, kind):
    assert set_fee(send, kind, 1) == refused("unknown_command")
    assert audit(send) == []


def test_audit_lists_set_fee(send):
    set_fee(send, "transfer", 1)
    assert audit(send) == ["set_fee"]


def listed(*pairs):
    accounts = [{"account": name, "balance": balance} for name, balance in pairs]
    return {"ok": True, "accounts": accounts}


def test_only_the_bank_is_listed_at_the_start(send):
    assert send("accounts") == listed(("bank", 0))
    assert send("total") == {"ok": True, "total": 0}


def test_accounts_lists_every_balance(send, ann_and_bob):
    set_limit(send, "bob", 30)
    send("withdraw", account="bob", amount=30)
    send("freeze", account="ann")
    assert send("accounts") == listed(("ann", 100), ("bank", 0), ("bob", -30))


@pytest.mark.parametrize("opened", [
    ["ann", "Ann", "Bob", "carl"],
    ["carl", "Bob", "Ann", "ann"],
])
def test_accounts_are_sorted_by_name_without_regard_to_case(send, opened):
    for name in opened:
        send("open", account=name)
    names = [item["account"] for item in send("accounts")["accounts"]]
    assert names == ["Ann", "ann", "bank", "Bob", "carl"]


def test_total_sums_all_balances_including_the_bank(send, fees):
    send("withdraw", account="ann", amount=40)
    assert send("total") == {"ok": True, "total": 60}
    send("withdraw", account="bank", amount=100)
    assert send("total") == {"ok": True, "total": -40}


def test_audit_leaves_out_lists_and_totals(send):
    send("accounts")
    send("total")
    assert audit(send) == []


def close(send, name):
    return send("close", account=name)


@pytest.fixture
def closed_bob(send, ann_and_bob):
    transfer(send, "ann", "bob", 40)
    send("withdraw", account="bob", amount=40)
    assert close(send, "bob") == {"ok": True}


def test_closed_account_still_answers_balance_and_history(send, closed_bob):
    assert send("balance", account="bob") == {"ok": True, "balance": 0}
    assert history(send, "bob") == [
        entry(3, "transfer", 40, 40),
        entry(4, "withdraw", -40, 0),
    ]


@pytest.mark.parametrize("do", [
    "open", "deposit", "withdraw", "freeze", "unfreeze", "set_limit", "close"
])
def test_closed_account_refuses_other_commands(send, closed_bob, do):
    assert send(do, account="bob", amount=1, limit=1) == refused("closed")
    assert send("balance", account="bob") == {"ok": True, "balance": 0}
    assert audit(send)[-1] == "close"


@pytest.mark.parametrize(
    "sender, receiver, amount, code",
    [
        ("ann", "bob", 1, "closed"),
        ("bob", "ann", 1, "closed"),
        ("eve", "bob", 1, "closed"),
        ("bob", "eve", 1, "closed"),
        ("bob", "bob", 1, "same_account"),
        ("ann", "bob", 0, "bad_amount"),
    ],
)
def test_transfer_with_closed_account(
    send, closed_bob, sender, receiver, amount, code
):
    assert transfer(send, sender, receiver, amount) == refused(code)
    assert balance_of(send, "ann") == 60


@pytest.mark.parametrize("do, fields", [
    ("deposit", {"amount": 0}),
    ("withdraw", {"amount": 0}),
    ("set_limit", {"limit": -1}),
])
def test_bad_amount_comes_before_closed(send, closed_bob, do, fields):
    assert send(do, account="bob", **fields) == refused("bad_amount")


def test_closed_comes_before_frozen(send, ann_and_bob):
    send("freeze", account="bob")
    send("freeze", account="bank")
    close(send, "bob")
    assert send("deposit", account="bob", amount=1) == refused("closed")
    assert transfer(send, "ann", "bob", 101) == refused("closed")


@pytest.mark.parametrize("amount", [1, -1])
def test_close_needs_a_zero_balance(send, amount):
    send("open", account="ann")
    set_limit(send, "ann", 1)
    do = "deposit" if amount > 0 else "withdraw"
    send(do, account="ann", amount=abs(amount))
    assert close(send, "ann") == refused("not_empty")
    assert send("balance", account="ann") == {"ok": True, "balance": amount}
    assert "close" not in audit(send)


def test_frozen_account_with_zero_balance_can_be_closed(send):
    send("open", account="ann")
    send("freeze", account="ann")
    assert close(send, "ann") == {"ok": True}


@pytest.mark.parametrize("balance", [0, 5])
def test_bank_cannot_be_closed(send, balance):
    if balance:
        send("deposit", account="bank", amount=balance)
    send("freeze", account="bank")
    assert close(send, "bank") == refused("reserved")


def test_closed_account_is_not_listed(send, closed_bob):
    assert send("accounts") == listed(("ann", 60), ("bank", 0))
    assert send("total") == {"ok": True, "total": 60}


def test_close_is_audited_and_leaves_no_entry(send):
    send("open", account="ann")
    close(send, "ann")
    assert audit(send) == ["open", "close"]
    assert history(send, "ann") == []


def hold(send, name, amount):
    return send("hold", account=name, amount=amount)


def available(send, name):
    answer = send("available", account=name)
    assert answer["ok"] is True
    return answer["available"]


def test_holds_are_numbered_over_all_accounts(send, ann_and_bob):
    send("deposit", account="bob", amount=5)
    assert hold(send, "ann", 1) == {"ok": True, "hold": 1}
    assert hold(send, "bob", 1) == {"ok": True, "hold": 2}
    send("release", hold=1)
    assert hold(send, "ann", 101) == refused("insufficient")
    assert hold(send, "ann", 1) == {"ok": True, "hold": 3}


def test_hold_keeps_balance_and_lowers_available(send, ann_and_bob):
    set_limit(send, "ann", 50)
    hold(send, "ann", 30)
    hold(send, "ann", 40)
    assert balance_of(send, "ann") == 100
    assert available(send, "ann") == 80
    assert available(send, "bob") == 0
    assert history(send, "ann") == [entry(1, "deposit", 100, 100)]


@pytest.mark.parametrize("do, fields", [
    ("withdraw", {"account": "ann", "amount": 41}),
    ("transfer", {"from": "ann", "to": "bob", "amount": 41}),
    ("hold", {"account": "ann", "amount": 41}),
    ("set_limit", {"account": "ann", "limit": 0}),
])
def test_held_money_cannot_be_used(send, ann_and_bob, do, fields):
    set_limit(send, "ann", 10)
    hold(send, "ann", 70)
    if do == "set_limit":
        send("withdraw", account="ann", amount=40)
    assert send(do, **fields) == refused("insufficient")


def test_money_beside_the_hold_can_be_used(send, ann_and_bob):
    hold(send, "ann", 60)
    assert send("withdraw", account="ann", amount=40) == {"ok": True, "balance": 60}
    assert available(send, "ann") == 0


def test_held_money_cannot_pay_a_fee(send, fees):
    hold(send, "ann", 50)
    assert send("withdraw", account="ann", amount=26) == refused("insufficient")
    assert transfer(send, "ann", "bob", 41) == refused("insufficient")


def test_account_with_holds_can_still_receive(send, ann_and_bob):
    hold(send, "ann", 100)
    assert send("deposit", account="ann", amount=1) == {"ok": True, "balance": 101}


def test_release_frees_the_money(send, ann_and_bob):
    hold(send, "ann", 100)
    assert send("release", hold=1) == {"ok": True}
    assert available(send, "ann") == 100
    assert balance_of(send, "ann") == 100


def test_capture_takes_the_money_without_a_fee(send, fees):
    hold(send, "ann", 100)
    assert send("capture", hold=1) == {"ok": True}
    assert balance_of(send, "ann") == 0
    assert available(send, "ann") == 0
    assert balance_of(send, "bank") == 0
    assert history(send, "ann")[1:] == [entry(2, "capture", -100, 0)]


def test_capture_leaves_other_holds(send, ann_and_bob):
    hold(send, "ann", 60)
    hold(send, "ann", 40)
    assert send("capture", hold=1) == {"ok": True}
    assert balance_of(send, "ann") == 40
    assert available(send, "ann") == 0


@pytest.mark.parametrize("do", ["release", "capture"])
@pytest.mark.parametrize("number", [2, 0, -1, True, 1.0, "1", None, [1]])
def test_unknown_hold(send, ann_and_bob, do, number):
    hold(send, "ann", 10)
    assert send(do, hold=number) == refused("unknown_hold")
    assert available(send, "ann") == 90


@pytest.mark.parametrize("end", ["release", "capture"])
@pytest.mark.parametrize("do", ["release", "capture"])
def test_ended_hold_is_unknown(send, ann_and_bob, end, do):
    hold(send, "ann", 10)
    send(end, hold=1)
    send("freeze", account="ann")
    assert send(do, hold=1) == refused("unknown_hold")


def test_frozen_account_can_hold_and_release_but_not_capture(send, ann_and_bob):
    send("freeze", account="ann")
    assert hold(send, "ann", 10) == {"ok": True, "hold": 1}
    assert send("capture", hold=1) == refused("frozen")
    assert available(send, "ann") == 90
    assert send("release", hold=1) == {"ok": True}


def test_refused_capture_keeps_the_hold(send, ann_and_bob):
    hold(send, "ann", 10)
    send("freeze", account="ann")
    send("capture", hold=1)
    send("unfreeze", account="ann")
    assert send("capture", hold=1) == {"ok": True}


@pytest.mark.parametrize("amount", [0, -1, 1.5, True, "5", None])
def test_bad_hold_amount(send, amount):
    assert hold(send, "eve", amount) == refused("bad_amount")


@pytest.mark.parametrize("do", ["hold", "available"])
def test_closed_account_refuses_holds(send, closed_bob, do):
    assert send(do, account="bob", amount=1) == refused("closed")


def test_account_with_a_hold_cannot_be_closed(send):
    send("open", account="ann")
    set_limit(send, "ann", 10)
    hold(send, "ann", 10)
    assert close(send, "ann") == refused("not_empty")
    send("release", hold=1)
    assert close(send, "ann") == {"ok": True}


def test_bank_can_hold_more_than_it_has(send):
    assert hold(send, "bank", 10) == {"ok": True, "hold": 1}
    assert available(send, "bank") == -10
    assert send("capture", hold=1) == {"ok": True}
    assert balance_of(send, "bank") == -10


def test_audit_lists_hold_commands_but_not_available(send, ann_and_bob):
    hold(send, "ann", 1)
    hold(send, "ann", 1)
    available(send, "ann")
    send("release", hold=1)
    send("capture", hold=2)
    assert audit(send)[3:] == ["hold", "hold", "release", "capture"]


def undo(send):
    return send("undo")


def everything_seen(send):
    """The answers to all commands that only read."""
    per_account = [
        send(do, account=name)
        for name in ("ann", "bob", "bank")
        for do in ("balance", "history", "available")
    ]
    return [send("accounts"), send("total"), send("audit"), *per_account]


def test_nothing_to_undo_at_the_start(send):
    assert undo(send) == refused("nothing_to_undo")


def test_reading_and_refused_commands_leave_nothing_to_undo(send):
    send("balance", account="bank")
    send("audit")
    send("deposit", account="eve", amount=1)
    send("shut")
    assert undo(send) == refused("nothing_to_undo")


@pytest.mark.parametrize("do, fields", [
    ("open", {"account": "cat"}),
    ("deposit", {"account": "ann", "amount": 5}),
    ("withdraw", {"account": "ann", "amount": 5}),
    ("transfer", {"from": "ann", "to": "bank", "amount": 5}),
    ("freeze", {"account": "ann"}),
    ("unfreeze", {"account": "bob"}),
    ("set_limit", {"account": "ann", "limit": 500}),
    ("set_fee", {"kind": "withdraw", "amount": 7}),
    ("close", {"account": "bob"}),
    ("hold", {"account": "ann", "amount": 5}),
    ("release", {"hold": 1}),
    ("capture", {"hold": 1}),
    ("interest", {"rate": 150}),
])
def test_undo_takes_back_any_command(send, fees, do, fields):
    hold(send, "ann", 10)
    send("freeze", account="bob")

    def probe():
        """Everything seen, including what only later commands can show."""
        return [
            everything_seen(send),
            send("withdraw", account="ann", amount=1),  # Fee and limit.
            send("deposit", account="bob", amount=1),  # Frozen or closed.
            send("open", account="cat"),
            hold(send, "ann", 1),  # The next hold number.
            history(send, "ann"),  # The next entry number.
        ]

    length = len(audit(send))
    expected = probe()
    while len(audit(send)) > length:  # Takes back what the probe did.
        assert undo(send) == {"ok": True}
    assert send(do, **fields)["ok"] is True
    assert undo(send) == {"ok": True}
    assert probe() == expected


def test_undo_gives_out_the_same_numbers_again(send, ann_and_bob):
    hold(send, "ann", 1)
    undo(send)
    assert hold(send, "ann", 2) == {"ok": True, "hold": 1}
    send("deposit", account="ann", amount=1)
    undo(send)
    send("deposit", account="ann", amount=2)
    assert history(send, "ann")[-1] == entry(2, "deposit", 2, 102)


def test_undo_can_be_repeated_to_the_very_start(send):
    start = everything_seen(send)
    send("open", account="ann")
    send("deposit", account="ann", amount=5)
    send("set_fee", kind="withdraw", amount=1)
    for _ in range(3):
        assert undo(send) == {"ok": True}
    assert everything_seen(send) == start
    assert undo(send) == refused("nothing_to_undo")


def test_undo_skips_reading_and_refused_commands(send, ann_and_bob):
    send("balance", account="ann")
    send("withdraw", account="ann", amount=1000)
    undo(send)
    assert balance_of(send, "ann") == 0
    assert audit(send) == ["open", "open"]


def test_undone_close_reopens_the_account(send):
    send("open", account="ann")
    close(send, "ann")
    undo(send)
    assert send("deposit", account="ann", amount=1) == {"ok": True, "balance": 1}


def batch(send, *commands):
    return send("batch", commands=list(commands))


def command(do, **fields):
    return {"do": do, **fields}


def refused_at(code, position):
    return {"ok": False, "error": code, "at": position}


def test_batch_answers_with_the_answers_of_its_commands(send, ann_and_bob):
    answer = batch(
        send,
        command("deposit", account="ann", amount=1),
        command("transfer", **{"from": "ann", "to": "bob", "amount": 101}),
        command("balance", account="bob"),
        command("hold", account="bob", amount=1),
    )
    assert answer == {"ok": True, "results": [
        {"ok": True, "balance": 101},
        {"ok": True},
        {"ok": True, "balance": 101},
        {"ok": True, "hold": 1},
    ]}
    assert balances(send) == [0, 101]


def test_empty_batch(send):
    assert batch(send) == {"ok": True, "results": []}
    assert audit(send) == ["batch"]


def test_batch_is_audited_once_and_records_the_entries_of_its_commands(send, fees):
    batch(
        send,
        command("deposit", account="ann", amount=1),
        command("withdraw", account="ann", amount=40),
    )
    assert audit(send)[-2:] == ["set_fee", "batch"]
    assert history(send, "ann")[1:] == [
        entry(2, "deposit", 1, 101),
        entry(3, "withdraw", -40, 61),
        entry(4, "fee", -25, 36),
    ]


def test_refused_batch_changes_nothing(send, fees):
    hold(send, "ann", 10)
    before = everything_seen(send)
    answer = batch(
        send,
        command("open", account="cat"),
        command("deposit", account="ann", amount=5),
        command("set_fee", kind="withdraw", amount=0),
        command("release", hold=1),
        command("hold", account="ann", amount=1),
        command("close", account="bob"),
        command("withdraw", account="ann", amount=1000),
        command("freeze", account="ann"),
    )
    assert answer == refused_at("insufficient", 6)
    assert everything_seen(send) == before
    # Fee, hold number, entry number, the new account and the closed one.
    assert send("withdraw", account="ann", amount=1) == {"ok": True, "balance": 74}
    assert history(send, "ann")[-1] == entry(3, "fee", -25, 74)
    assert hold(send, "ann", 1) == {"ok": True, "hold": 2}
    assert send("open", account="cat") == {"ok": True}
    assert send("deposit", account="bob", amount=1) == {"ok": True, "balance": 1}


@pytest.mark.parametrize("refused_command, code", [
    (command("shut"), "unknown_command"),
    (command(["undo"]), "unknown_command"),
    (command("deposit", account="ann", amount=0), "bad_amount"),
    (command("balance", account="eve"), "unknown_account"),
])
def test_refused_batch_names_the_error_and_position(send, refused_command, code):
    answer = batch(send, command("open", account="ann"), refused_command)
    assert answer == refused_at(code, 1)
    assert audit(send) == []
    assert undo(send) == refused("nothing_to_undo")


@pytest.mark.parametrize("inner", [command("undo"), command("batch", commands=[])])
def test_batch_with_batch_or_undo_is_a_bad_command(send, ann_and_bob, inner):
    answer = batch(
        send,
        command("withdraw", account="ann", amount=1000),  # Would be refused.
        inner,
    )
    assert answer == refused("bad_command")
    assert balances(send) == [100, 0]
    assert audit(send) == ["open", "open", "deposit"]


def test_one_undo_takes_back_the_whole_batch(send, ann_and_bob):
    before = everything_seen(send)
    batch(
        send,
        command("deposit", account="ann", amount=1),
        command("freeze", account="bob"),
    )
    assert undo(send) == {"ok": True}
    assert everything_seen(send) == before
    assert send("deposit", account="bob", amount=1) == {"ok": True, "balance": 1}


def test_batch_survives_undo_and_a_later_refused_batch(send):
    batch(
        send,
        command("open", account="ann"),
        command("deposit", account="ann", amount=5),
    )
    send("deposit", account="ann", amount=1)
    undo(send)
    assert balance_of(send, "ann") == 5
    batch(send, command("open", account="ann"))
    assert balance_of(send, "ann") == 5
    assert audit(send) == ["batch"]


def interest(send, rate):
    return send("interest", rate=rate)


def paid(amount):
    return {"ok": True, "paid": amount}


def test_interest_is_paid_out_of_the_bank(send):
    # Opened out of order: the entries follow the order of account lists.
    for name, amount in [("carl", 300), ("Bob", 200), ("ann", 100)]:
        send("open", account=name)
        send("deposit", account=name, amount=amount)
    assert interest(send, 150) == paid(9)  # 1.5, 3 and 4.5 cents.
    assert history(send, "bank") == [entry(4, "interest", -9, -9)]
    assert history(send, "ann")[1:] == [entry(5, "interest", 2, 102)]
    assert history(send, "Bob")[1:] == [entry(6, "interest", 3, 203)]
    assert history(send, "carl")[1:] == [entry(7, "interest", 4, 304)]


@pytest.mark.parametrize("balance, rate, cents", [
    (49, 100, 0),
    (50, 100, 0),  # Half a cent goes down to the even cent.
    (51, 100, 1),
    (150, 100, 2),  # One and a half go up to the even cent.
    (250, 100, 2),
    (1, 25_000, 2),  # A rate may be above 100 percent.
    (10**20 + 50, 100, 10**18),  # Too large for exact floats.
    (10**20 + 150, 100, 10**18 + 2),
])
def test_interest_is_rounded_half_to_even(send, balance, rate, cents):
    send("open", account="ann")
    send("deposit", account="ann", amount=balance)
    assert interest(send, rate) == paid(cents)
    assert balance_of(send, "ann") == balance + cents
    assert balance_of(send, "bank") == -cents


def test_interest_of_zero_leaves_no_entry(send):
    send("open", account="ann")
    send("deposit", account="ann", amount=1)
    assert interest(send, 1) == paid(0)
    assert history(send, "ann") == [entry(1, "deposit", 1, 1)]
    assert history(send, "bank") == []
    assert audit(send)[-1] == "interest"


def test_interest_needs_a_balance_above_zero_and_skips_the_bank(send, ann_and_bob):
    set_limit(send, "bob", 100)
    send("withdraw", account="bob", amount=100)
    send("open", account="cat")
    send("deposit", account="bank", amount=1000)
    assert interest(send, 10_000) == paid(100)
    assert send("accounts") == listed(
        ("ann", 200), ("bank", 900), ("bob", -100), ("cat", 0)
    )


def test_interest_skips_frozen_and_closed_accounts(send, closed_bob):
    send("open", account="cat")
    send("deposit", account="cat", amount=100)
    send("freeze", account="cat")
    assert interest(send, 10_000) == paid(60)
    assert balance_of(send, "ann") == 120
    assert balance_of(send, "cat") == 100
    assert balance_of(send, "bob") == 0


def test_held_money_earns_interest(send, ann_and_bob):
    hold(send, "ann", 100)
    assert interest(send, 10_000) == paid(100)
    assert available(send, "ann") == 100


def test_frozen_bank_cannot_pay_interest(send, ann_and_bob):
    send("freeze", account="bank")
    assert interest(send, 10_000) == refused("frozen")
    assert balances(send) == [100, 0]
    assert interest(send, 1) == paid(0)  # Nothing to pay changes no balance.


@pytest.mark.parametrize("rate", [0, -1, 1.5, 150.0, True, "150", None, [1]])
def test_bad_rate(send, ann_and_bob, rate):
    assert interest(send, rate) == refused("bad_amount")
    assert balances(send) == [100, 0]


def test_interest_in_a_batch(send, ann_and_bob):
    answer = batch(send, command("interest", rate=10_000))
    assert answer == {"ok": True, "results": [paid(100)]}
    answer = batch(
        send, command("interest", rate=10_000), command("interest", rate=0)
    )
    assert answer == refused_at("bad_amount", 1)
    assert balance_of(send, "ann") == 200


def next_day(send):
    return send("next_day")


def daily_limit(send, name, amount):
    return send("set_daily_limit", account=name, amount=amount)


OVER = refused("over_daily_limit")


def test_days_count_up_from_one(send):
    assert next_day(send) == {"ok": True, "day": 2, "failed": []}
    assert next_day(send) == {"ok": True, "day": 3, "failed": []}


def test_history_tells_the_day_of_each_entry(send, ann_and_bob):
    next_day(send)
    transfer(send, "ann", "bob", 40)
    assert history(send, "ann") == [
        entry(1, "deposit", 100, 100),
        entry(2, "transfer", -40, 60, day=2),
    ]
    assert history(send, "bob") == [entry(3, "transfer", 40, 40, day=2)]


def test_daily_limit_covers_all_money_leaving_in_a_day(send, ann_and_bob):
    assert daily_limit(send, "ann", 50) == {"ok": True}
    send("withdraw", account="ann", amount=20)
    transfer(send, "ann", "bob", 20)
    hold(send, "ann", 11)
    assert send("capture", hold=1) == OVER
    assert send("withdraw", account="ann", amount=11) == OVER
    assert transfer(send, "ann", "bob", 11) == OVER
    assert send("withdraw", account="ann", amount=10)["ok"] is True
    assert balances(send) == [50, 20]


def test_daily_limit_starts_anew_each_day(send, ann_and_bob):
    daily_limit(send, "ann", 30)
    send("withdraw", account="ann", amount=30)
    next_day(send)
    assert send("withdraw", account="ann", amount=30)["ok"] is True


def test_capture_counts_on_the_day_of_the_capture(send, ann_and_bob):
    daily_limit(send, "ann", 30)
    hold(send, "ann", 30)
    next_day(send)
    assert send("capture", hold=1) == {"ok": True}
    assert send("withdraw", account="ann", amount=1) == OVER


def test_money_that_left_before_the_limit_was_set_counts(send, ann_and_bob):
    send("withdraw", account="ann", amount=40)
    daily_limit(send, "ann", 30)
    assert send("withdraw", account="ann", amount=1) == OVER
    assert send("deposit", account="ann", amount=1)["ok"] is True


def test_money_coming_in_does_not_give_room(send, ann_and_bob):
    daily_limit(send, "ann", 30)
    send("withdraw", account="ann", amount=30)
    send("deposit", account="ann", amount=30)
    assert send("withdraw", account="ann", amount=1) == OVER


def test_fees_do_not_count(send, fees):
    daily_limit(send, "ann", 30)
    assert send("withdraw", account="ann", amount=20)["ok"] is True
    assert transfer(send, "ann", "bob", 10) == {"ok": True}


@pytest.mark.parametrize("limit", [0, None])
def test_daily_limit_of_zero_and_none(send, ann_and_bob, limit):
    daily_limit(send, "ann", 0)
    assert daily_limit(send, "ann", limit) == {"ok": True}
    answer = send("withdraw", account="ann", amount=100)
    assert answer == (OVER if limit == 0 else {"ok": True, "balance": 0})


def test_over_daily_limit_comes_after_frozen_and_before_insufficient(
    send, ann_and_bob
):
    daily_limit(send, "ann", 0)
    assert send("withdraw", account="ann", amount=101) == OVER
    send("freeze", account="ann")
    assert send("withdraw", account="ann", amount=101) == refused("frozen")


@pytest.mark.parametrize("amount", [-1, 1.5, 5.0, True, "5", [1]])
def test_bad_daily_limit(send, amount):
    assert daily_limit(send, "eve", amount) == refused("bad_amount")


@pytest.mark.parametrize("amount", [10, None])
def test_bank_cannot_have_a_daily_limit(send, amount):
    assert daily_limit(send, "bank", amount) == refused("reserved")


def test_closed_account_refuses_a_daily_limit(send, closed_bob):
    assert daily_limit(send, "bob", 1) == refused("closed")


def test_undo_takes_back_days_and_daily_limits(send, ann_and_bob):
    daily_limit(send, "ann", 10)
    send("withdraw", account="ann", amount=10)
    next_day(send)
    send("undo")
    assert send("withdraw", account="ann", amount=1) == OVER
    send("undo")  # The withdrawal.
    send("undo")  # The limit.
    assert send("withdraw", account="ann", amount=100)["ok"] is True
    assert next_day(send) == {"ok": True, "day": 2, "failed": []}


def test_refused_batch_takes_back_the_day_and_what_left(send, ann_and_bob):
    daily_limit(send, "ann", 10)
    answer = batch(
        send,
        command("next_day"),
        command("withdraw", account="ann", amount=10),
        command("withdraw", account="ann", amount=1),
    )
    assert answer == refused_at("over_daily_limit", 2)
    assert send("withdraw", account="ann", amount=10)["ok"] is True
    assert history(send, "ann")[-1]["day"] == 1


def schedule(send, sender, receiver, amount, day):
    fields = {"from": sender, "to": receiver, "amount": amount, "day": day}
    return send("schedule", **fields)


def cancel_payment(send, number):
    return send("cancel_payment", payment=number)


def planned(number, sender, receiver, amount, day):
    return {
        "payment": number,
        "from": sender,
        "to": receiver,
        "amount": amount,
        "day": day,
    }


def payments(send):
    answer = send("payments")
    assert answer["ok"] is True
    return answer["payments"]


def test_payments_are_listed_by_day_then_number(send, ann_and_bob):
    assert payments(send) == []
    assert schedule(send, "ann", "bob", 1, 3) == {"ok": True, "payment": 1}
    assert schedule(send, "bob", "ann", 2, 2) == {"ok": True, "payment": 2}
    assert schedule(send, "ann", "bob", 3, 3) == {"ok": True, "payment": 3}
    assert payments(send) == [
        planned(2, "bob", "ann", 2, 2),
        planned(1, "ann", "bob", 1, 3),
        planned(3, "ann", "bob", 3, 3),
    ]
    assert balances(send) == [100, 0]


@pytest.mark.parametrize("day", [1, 0, -1, 2.0, True, "2", None, [2]])
def test_bad_day(send, ann_and_bob, day):
    assert schedule(send, "ann", "bob", 1, day) == refused("bad_day")
    assert payments(send) == []


def test_day_must_be_later_than_the_present_one(send, ann_and_bob):
    next_day(send)
    assert schedule(send, "ann", "bob", 1, 2) == refused("bad_day")
    assert schedule(send, "ann", "bob", 1, 3)["ok"] is True


@pytest.mark.parametrize(
    "sender, receiver, amount, day, code",
    [
        ("eve", "eve", 0, 1, "bad_amount"),
        ("eve", "eve", 1, 1, "bad_day"),
        ("eve", "eve", 1, 2, "same_account"),
        ("ann", "eve", 1, 2, "unknown_account"),
        ("eve", "ann", 1, 2, "unknown_account"),
    ],
)
def test_refused_schedule(send, ann_and_bob, sender, receiver, amount, day, code):
    assert schedule(send, sender, receiver, amount, day) == refused(code)
    assert payments(send) == []


def test_schedule_refuses_a_closed_account(send, closed_bob):
    assert schedule(send, "ann", "bob", 1, 2) == refused("closed")


def test_frozen_and_missing_money_do_not_matter_when_scheduling(send, ann_and_bob):
    send("freeze", account="ann")
    daily_limit(send, "ann", 0)
    assert schedule(send, "ann", "bob", 1000, 2) == {"ok": True, "payment": 1}


def test_next_day_makes_the_due_payments_in_number_order(send, ann_and_bob):
    schedule(send, "bob", "ann", 50, 2)  # Bob has nothing yet.
    schedule(send, "ann", "bob", 60, 2)
    schedule(send, "bob", "ann", 10, 2)
    schedule(send, "ann", "bob", 1, 3)
    assert next_day(send) == {
        "ok": True,
        "day": 2,
        "failed": [{"payment": 1, "error": "insufficient"}],
    }
    assert balances(send) == [50, 50]
    assert history(send, "bob") == [
        entry(3, "transfer", 60, 60, day=2),
        entry(4, "transfer", -10, 50, day=2),
    ]
    assert payments(send) == [planned(4, "ann", "bob", 1, 3)]


def test_payment_pays_the_fee_of_its_day(send, ann_and_bob):
    schedule(send, "ann", "bob", 50, 2)
    set_fee(send, "transfer", 10)
    next_day(send)
    assert balances(send) == [40, 50]
    assert balance_of(send, "bank") == 10


def test_payment_counts_towards_the_limit_of_its_day(send, ann_and_bob):
    daily_limit(send, "ann", 30)
    send("withdraw", account="ann", amount=30)
    schedule(send, "ann", "bob", 30, 2)
    assert next_day(send)["failed"] == []
    assert send("withdraw", account="ann", amount=1) == OVER


@pytest.mark.parametrize("do, code", [("freeze", "frozen"), ("close", "closed")])
def test_refused_payment_is_dropped(send, ann_and_bob, do, code):
    schedule(send, "ann", "bob", 1, 2)
    send(do, account="bob")
    assert next_day(send)["failed"] == [{"payment": 1, "error": code}]
    assert payments(send) == []
    assert cancel_payment(send, 1) == refused("unknown_payment")


def test_cancelled_payment_is_not_made(send, ann_and_bob):
    schedule(send, "ann", "bob", 1, 2)
    assert cancel_payment(send, 1) == {"ok": True}
    assert cancel_payment(send, 1) == refused("unknown_payment")
    assert payments(send) == []
    assert next_day(send)["failed"] == []
    assert balances(send) == [100, 0]
    assert schedule(send, "ann", "bob", 1, 3) == {"ok": True, "payment": 2}


@pytest.mark.parametrize("number", [2, 0, -1, True, 1.0, "1", None, [1]])
def test_unknown_payment(send, ann_and_bob, number):
    schedule(send, "ann", "bob", 1, 2)
    assert cancel_payment(send, number) == refused("unknown_payment")


def test_undo_takes_back_payments(send, ann_and_bob):
    schedule(send, "ann", "bob", 40, 2)
    next_day(send)
    assert audit(send)[-2:] == ["schedule", "next_day"]
    undo(send)
    assert balances(send) == [100, 0]
    assert payments(send) == [planned(1, "ann", "bob", 40, 2)]
    cancel_payment(send, 1)
    undo(send)
    assert payments(send) == [planned(1, "ann", "bob", 40, 2)]
    undo(send)
    assert payments(send) == []


def test_refused_batch_takes_back_payments(send, ann_and_bob):
    schedule(send, "ann", "bob", 40, 2)
    answer = batch(
        send,
        command("next_day"),
        command("cancel_payment", payment=1),
    )
    assert answer == refused_at("unknown_payment", 1)
    assert payments(send) == [planned(1, "ann", "bob", 40, 2)]
    assert balances(send) == [100, 0]


def rename(send, name, new_name):
    return send("rename", account=name, name=new_name)


def test_renamed_account_keeps_balance_and_history(send, ann_and_bob):
    before = history(send, "ann")
    assert rename(send, "ann", "anna") == {"ok": True}
    assert balance_of(send, "anna") == 100
    assert history(send, "anna") == before
    assert send("accounts") == listed(("anna", 100), ("bank", 0), ("bob", 0))


def test_old_name_is_as_if_never_used(send, ann_and_bob):
    send("freeze", account="ann")
    set_limit(send, "ann", 50)
    daily_limit(send, "ann", 0)
    rename(send, "ann", "anna")
    assert send("balance", account="ann") == refused("unknown_account")
    assert send("open", account="ann") == {"ok": True}
    assert history(send, "ann") == []
    assert available(send, "ann") == 0
    assert send("deposit", account="ann", amount=5)["ok"] is True
    assert send("withdraw", account="ann", amount=5)["ok"] is True


def test_renamed_account_stays_frozen(send, ann_and_bob):
    send("freeze", account="ann")
    rename(send, "ann", "anna")
    assert send("withdraw", account="anna", amount=1) == refused("frozen")
    send("unfreeze", account="anna")
    assert send("withdraw", account="anna", amount=1)["ok"] is True


def test_renamed_account_keeps_its_limit(send, ann_and_bob):
    set_limit(send, "ann", 50)
    rename(send, "ann", "anna")
    assert available(send, "anna") == 150


def test_renamed_account_keeps_daily_limit_and_what_left_today(send, ann_and_bob):
    daily_limit(send, "ann", 30)
    send("withdraw", account="ann", amount=20)
    rename(send, "ann", "anna")
    assert send("withdraw", account="anna", amount=11) == OVER
    assert send("withdraw", account="anna", amount=10)["ok"] is True
    next_day(send)
    assert send("withdraw", account="anna", amount=31) == OVER


def test_renamed_account_keeps_its_holds(send, ann_and_bob):
    hold(send, "ann", 60)
    rename(send, "ann", "anna")
    assert available(send, "anna") == 40
    assert send("capture", hold=1) == {"ok": True}
    assert balance_of(send, "anna") == 40


def test_planned_payments_use_the_new_name(send, ann_and_bob):
    schedule(send, "ann", "bob", 40, 2)
    schedule(send, "bob", "ann", 10, 2)
    rename(send, "ann", "anna")
    assert payments(send) == [
        planned(1, "anna", "bob", 40, 2),
        planned(2, "bob", "anna", 10, 2),
    ]
    send("open", account="ann")
    assert next_day(send)["failed"] == []
    assert balance_of(send, "anna") == 70
    assert balance_of(send, "ann") == 0


@pytest.mark.parametrize(
    "name, new_name, code",
    [
        ("ann", "bob", "exists"),
        ("ann", "ann", "exists"),
        ("ann", "bank", "exists"),
        ("bank", "vault", "reserved"),
        ("bank", "bank", "reserved"),
        ("eve", "bob", "unknown_account"),
    ],
)
def test_refused_rename(send, ann_and_bob, name, new_name, code):
    assert rename(send, name, new_name) == refused(code)
    assert send("accounts") == listed(("ann", 100), ("bank", 0), ("bob", 0))


def test_closed_account_cannot_be_renamed_and_keeps_its_name(send, closed_bob):
    assert rename(send, "bob", "robert") == refused("closed")
    assert rename(send, "ann", "bob") == refused("exists")


def test_undo_takes_back_a_rename(send, ann_and_bob):
    schedule(send, "ann", "bob", 40, 2)
    rename(send, "ann", "anna")
    assert audit(send)[-1] == "rename"
    undo(send)
    assert balance_of(send, "ann") == 100
    assert send("balance", account="anna") == refused("unknown_account")
    assert payments(send) == [planned(1, "ann", "bob", 40, 2)]


def test_refused_batch_takes_back_a_rename(send, ann_and_bob):
    answer = batch(
        send,
        command("rename", account="ann", name="anna"),
        command("balance", account="ann"),
    )
    assert answer == refused_at("unknown_account", 1)
    assert balance_of(send, "ann") == 100


ANN = "Ann Lee"


@pytest.fixture
def owned_ann(send, ann_and_bob):
    """ann has an owner, hold 1 and planned payment 1."""
    send("hold", account="ann", amount=10)
    schedule(send, "ann", "bob", 5, 2)
    assert send("set_owner", account="ann", owner=ANN) == {"ok": True}


NEEDS_OWNER = [
    ("withdraw", {"account": "ann", "amount": 1}),
    ("transfer", {"from": "ann", "to": "bob", "amount": 1}),
    ("schedule", {"from": "ann", "to": "bob", "amount": 1, "day": 5}),
    ("cancel_payment", {"payment": 1}),
    ("hold", {"account": "ann", "amount": 1}),
    ("release", {"hold": 1}),
    ("capture", {"hold": 1}),
    ("freeze", {"account": "ann"}),
    ("unfreeze", {"account": "ann"}),
    ("set_limit", {"account": "ann", "limit": 5}),
    ("set_daily_limit", {"account": "ann", "amount": 50}),
    ("set_minimum", {"account": "ann", "amount": 5}),
    ("rename", {"account": "ann", "name": "amy"}),
    ("set_owner", {"account": "ann", "owner": "Eve"}),
    ("set_owner", {"account": "ann", "owner": None}),
]


@pytest.mark.parametrize("do, fields", NEEDS_OWNER)
@pytest.mark.parametrize("stranger", [{}, {"by": "Eve"}, {"by": None}])
def test_only_the_owner_may(send, owned_ann, do, fields, stranger):
    assert send(do, **fields, **stranger) == refused("not_allowed")
    assert send(do, **fields, by=ANN)["ok"]


def test_only_the_owner_may_close(send):
    send("open", account="ann")
    send("set_owner", account="ann", owner=ANN)
    assert send("close", account="ann") == refused("not_allowed")
    assert send("close", account="ann", by=ANN) == {"ok": True}
    assert send("close", account="ann") == refused("closed")
    assert send("set_owner", account="ann", owner=None) == refused("closed")


def test_money_in_reading_and_program_commands_need_no_owner(send, owned_ann):
    assert send("deposit", account="ann", amount=1)["ok"]
    assert transfer(send, "bob", "ann", 0) == refused("bad_amount")
    send("deposit", account="bob", amount=1)
    assert transfer(send, "bob", "ann", 1) == {"ok": True}
    for do in ("balance", "history", "available"):
        assert send(do, account="ann")["ok"]
    assert send("set_fee", kind="transfer", amount=1) == {"ok": True}
    assert send("interest", rate=100)["ok"]
    assert send("undo") == {"ok": True}


def test_planned_payment_of_an_owned_account_is_made(send, owned_ann):
    assert next_day(send) == {"ok": True, "day": 2, "failed": []}
    assert balances(send) == [95, 5]


def test_removed_owner_is_not_asked_for(send, owned_ann):
    send("set_owner", account="ann", owner=None, by=ANN)
    assert send("withdraw", account="ann", amount=1)["ok"]


def test_renamed_account_keeps_its_owner(send, owned_ann):
    send("rename", account="ann", name="amy", by=ANN)
    assert send("freeze", account="amy") == refused("not_allowed")
    send("open", account="ann")
    assert send("freeze", account="ann") == {"ok": True}


@pytest.mark.parametrize("do, fields", [
    ("withdraw", {"account": "ann", "amount": 1000}),
    ("transfer", {"from": "ann", "to": "eve", "amount": 1}),
    ("schedule", {"from": "ann", "to": "eve", "amount": 1, "day": 5}),
    ("hold", {"account": "ann", "amount": 1000}),
    ("set_limit", {"account": "ann", "limit": 0}),
    ("rename", {"account": "ann", "name": "bob"}),
    ("close", {"account": "ann"}),
])
def test_not_allowed_comes_before_later_errors(send, owned_ann, do, fields):
    assert send(do, **fields) == refused("not_allowed")


def test_closed_comes_before_not_allowed(send, owned_ann):
    send("open", account="cy")
    send("close", account="cy")
    assert transfer(send, "ann", "cy", 1) == refused("closed")


def test_bank_may_have_an_owner(send, ann_and_bob):
    send("set_owner", account="bank", owner=ANN)
    assert send("withdraw", account="bank", amount=1) == refused("not_allowed")
    assert send("interest", rate=100) == {"ok": True, "paid": 1}


def test_cancelling_a_payment_of_a_closed_account_needs_its_owner(send, ann_and_bob):
    schedule(send, "bob", "ann", 1, 2)
    send("set_owner", account="bob", owner=ANN)
    send("close", account="bob", by=ANN)
    assert cancel_payment(send, 1) == refused("not_allowed")
    assert send("cancel_payment", payment=1, by=ANN) == {"ok": True}


def test_each_command_in_a_batch_has_its_own_giver(send, owned_ann):
    withdrawal = {"do": "withdraw", "account": "ann", "amount": 1}
    answer = send("batch", commands=[{**withdrawal, "by": ANN}, withdrawal], by=ANN)
    assert answer == {"ok": False, "error": "not_allowed", "at": 1}
    assert balances(send) == [100, 0]


def test_undo_takes_back_an_owner(send, ann_and_bob):
    send("set_owner", account="ann", owner=ANN)
    assert send("undo") == {"ok": True}
    assert send("withdraw", account="ann", amount=1)["ok"]


def set_minimum(send, name, amount):
    return send("set_minimum", account=name, amount=amount)


def available(send, name):
    return send("available", account=name)["available"]


def test_minimum_has_to_stay_in_the_account(send, ann_and_bob):
    assert set_minimum(send, "ann", 30) == {"ok": True}
    assert available(send, "ann") == 70
    assert send("withdraw", account="ann", amount=71) == refused("insufficient")
    assert transfer(send, "ann", "bob", 71) == refused("insufficient")
    assert send("hold", account="ann", amount=71) == refused("insufficient")
    assert send("withdraw", account="ann", amount=70) == {"ok": True, "balance": 30}


def test_fee_has_to_leave_the_minimum(send, ann_and_bob):
    set_minimum(send, "ann", 30)
    send("set_fee", kind="withdraw", amount=1)
    assert send("withdraw", account="ann", amount=70) == refused("insufficient")
    assert send("withdraw", account="ann", amount=69) == {"ok": True, "balance": 30}


def test_held_money_is_not_part_of_the_minimum(send, ann_and_bob):
    send("hold", account="ann", amount=60)
    assert set_minimum(send, "ann", 41) == refused("insufficient")
    assert set_minimum(send, "ann", 40) == {"ok": True}
    assert available(send, "ann") == 0
    assert send("capture", hold=1) == {"ok": True}
    assert balance_of(send, "ann") == 40


def test_minimum_the_account_does_not_have_is_refused(send, ann_and_bob):
    send("set_limit", account="ann", limit=50)
    assert set_minimum(send, "ann", 101) == refused("insufficient")
    assert available(send, "ann") == 150
    assert set_minimum(send, "ann", 100) == {"ok": True}


def test_credit_limit_does_not_count_while_there_is_a_minimum(send, ann_and_bob):
    send("set_limit", account="ann", limit=50)
    set_minimum(send, "ann", 1)
    assert available(send, "ann") == 99
    assert send("set_limit", account="ann", limit=0) == {"ok": True}
    assert send("set_limit", account="ann", limit=20) == {"ok": True}
    assert available(send, "ann") == 99
    assert set_minimum(send, "ann", 0) == {"ok": True}
    assert available(send, "ann") == 120


def test_minimum_of_zero_is_accepted_below_zero(send, ann_and_bob):
    send("set_limit", account="ann", limit=50)
    send("withdraw", account="ann", amount=120)
    assert set_minimum(send, "ann", 1) == refused("insufficient")
    assert set_minimum(send, "ann", 0) == {"ok": True}
    assert available(send, "ann") == 30


@pytest.mark.parametrize("amount", [-1, 1.5, True, "5", None])
def test_bad_minimum(send, ann_and_bob, amount):
    assert set_minimum(send, "ann", amount) == refused("bad_amount")


def test_bank_cannot_have_a_minimum(send):
    assert set_minimum(send, "bank", 0) == refused("reserved")


def test_unknown_and_closed_accounts_refuse_a_minimum(send, closed_bob):
    assert set_minimum(send, "eve", 0) == refused("unknown_account")
    assert set_minimum(send, "bob", 0) == refused("closed")


def test_account_with_a_minimum_cannot_be_closed(send, ann_and_bob):
    set_minimum(send, "ann", 100)
    assert send("close", account="ann") == refused("not_empty")


def test_renamed_account_keeps_its_minimum(send, ann_and_bob):
    set_minimum(send, "ann", 30)
    rename(send, "ann", "amy")
    assert available(send, "amy") == 70
    send("open", account="ann")
    send("deposit", account="ann", amount=5)
    assert available(send, "ann") == 5


def test_undo_takes_back_a_minimum(send, ann_and_bob):
    set_minimum(send, "ann", 30)
    assert audit(send)[-1] == "set_minimum"
    undo(send)
    assert available(send, "ann") == 100


def split(send, sender, amount, *parts, **fields):
    to = [{"account": name, "weight": weight} for name, weight in parts]
    return send("split", **{"from": sender, "to": to, "amount": amount}, **fields)


def shared(*shares):
    return {"ok": True, "shares": list(shares)}


@pytest.fixture
def three(send, ann_and_bob):
    send("open", account="cid")


@pytest.mark.parametrize("amount, weights, shares", [
    (100, [2, 1], [67, 33]),
    (100, [1, 2], [33, 67]),
    (100, [1, 1, 1], [34, 33, 33]),
    (11, [3, 3, 1], [5, 5, 1]),
    (10, [1, 4, 4], [1, 5, 4]),
    (2, [1, 1, 1], [1, 1, 0]),
    (100, [7], [100]),
])
def test_divide(amount, weights, shares):
    assert divide(amount, weights) == shares


def test_split(send, three):
    assert split(send, "ann", 100, ("bob", 2), ("cid", 1)) == shared(67, 33)
    assert balances(send) == [0, 67]
    assert balance_of(send, "cid") == 33


def test_split_entries_follow_the_order_of_to(send, three, fees):
    assert split(send, "ann", 50, ("cid", 1), ("bob", 1)) == shared(25, 25)
    assert history(send, "ann")[1:] == [
        entry(2, "split", -50, 50),
        entry(5, "fee", -10, 40),
    ]
    assert history(send, "cid") == [entry(3, "split", 25, 25)]
    assert history(send, "bob") == [entry(4, "split", 25, 25)]
    assert history(send, "bank") == [entry(6, "fee", 10, 10)]


def test_share_of_zero_leaves_no_entry(send, three):
    send("freeze", account="cid")
    assert split(send, "ann", 1, ("bob", 1), ("cid", 1)) == shared(1, 0)
    assert history(send, "cid") == []


@pytest.mark.parametrize("weight", [0, -1, 1.5, 2.0, True, "1", None, [1]])
def test_bad_weight(send, three, weight):
    answer = split(send, "ann", 10, ("ann", 1), ("eve", weight))
    assert answer == refused("bad_amount")
    assert balances(send) == [100, 0]


@pytest.mark.parametrize("sender, amount, names, code", [
    ("ann", 0, ["ann"], "bad_amount"),
    ("ann", 10, ["bob", "bob"], "same_account"),
    ("ann", 10, ["bob", "ann"], "same_account"),
    ("eve", 10, ["bob", "eve"], "same_account"),
    ("ann", 10, ["eve", "eve"], "same_account"),
    ("eve", 10, ["bob"], "unknown_account"),
    ("ann", 10, ["bob", "eve"], "unknown_account"),
    ("ann", 101, ["bob", "cid"], "insufficient"),
    ("ann", 10, [], "bad_command"),
])
def test_refused_split(send, three, sender, amount, names, code):
    parts = [(name, 1) for name in names]
    assert split(send, sender, amount, *parts) == refused(code)
    assert balances(send) == [100, 0]


@pytest.mark.parametrize("do, fields, code", [
    ("close", {"account": "cid"}, "closed"),
    ("freeze", {"account": "cid"}, "frozen"),
    ("freeze", {"account": "ann"}, "frozen"),
    ("set_owner", {"account": "ann", "owner": "amy"}, "not_allowed"),
    ("set_daily_limit", {"account": "ann", "amount": 9}, "over_daily_limit"),
])
def test_split_is_refused_as_a_whole(send, three, do, fields, code):
    send(do, **fields)
    assert split(send, "ann", 10, ("bob", 1), ("cid", 1)) == refused(code)
    assert balances(send) == [100, 0]


def test_owner_may_split(send, three):
    send("set_owner", account="ann", owner="amy")
    assert split(send, "ann", 10, ("bob", 1), by="amy") == shared(10)


def test_split_needs_amount_and_one_fee(send, three, fees):
    parts = ("bob", 1), ("cid", 1)
    assert split(send, "ann", 91, *parts) == refused("insufficient")
    assert split(send, "ann", 90, *parts) == shared(45, 45)
    assert balance_of(send, "ann") == 0


def test_split_can_be_undone_and_batched(send, three):
    parts = [{"account": "bob", "weight": 1}]
    inner = command("split", **{"from": "ann", "to": parts, "amount": 5})
    assert batch(send, inner) == {"ok": True, "results": [shared(5)]}
    assert split(send, "ann", 5, ("bob", 1)) == shared(5)
    undo(send)
    assert balances(send) == [95, 5]
    assert audit(send)[-1] == "batch"


def summary(send, day):
    answer = send("summary", day=day)
    assert answer["ok"]
    return answer["accounts"]


def day_item(account, start, money_in, out, fees, end):
    return {
        "account": account,
        "start": start,
        "in": money_in,
        "out": out,
        "fees": fees,
        "end": end,
    }


def test_summary_of_each_day(send, ann_and_bob):
    send("set_fee", kind="transfer", amount=5)
    send("next_day")
    send("deposit", account="ann", amount=50)
    transfer(send, "ann", "bob", 30)
    send("next_day")
    send("withdraw", account="ann", amount=15)
    assert summary(send, 1) == [
        day_item("ann", 0, 100, 0, 0, 100),
        day_item("bank", 0, 0, 0, 0, 0),
        day_item("bob", 0, 0, 0, 0, 0),
    ]
    assert summary(send, 2) == [
        day_item("ann", 100, 50, 30, 5, 115),
        day_item("bank", 0, 5, 0, 0, 5),
        day_item("bob", 0, 30, 0, 0, 30),
    ]
    assert summary(send, 3)[0] == day_item("ann", 115, 0, 15, 0, 100)


def test_summary_of_a_day_without_entries_keeps_the_balance(send, ann_and_bob):
    send("next_day")
    send("next_day")
    send("deposit", account="ann", amount=1)
    assert summary(send, 2)[0] == day_item("ann", 100, 0, 0, 0, 100)


def test_summary_counts_captures_and_what_the_bank_pays_as_out(send, ann_and_bob):
    hold(send, "ann", 40)
    send("capture", hold=1)
    send("interest", rate=1000)
    ann, bank, _ = summary(send, 1)
    assert ann == day_item("ann", 0, 106, 40, 0, 66)
    assert bank == day_item("bank", 0, 0, 6, 0, -6)


def test_summary_leaves_out_closed_accounts(send, closed_bob):
    assert [item["account"] for item in summary(send, 1)] == ["ann", "bank"]


def test_summary_follows_a_renamed_account(send, ann_and_bob):
    send("rename", account="ann", name="zoe")
    assert summary(send, 1)[-1] == day_item("zoe", 0, 100, 0, 0, 100)


@pytest.mark.parametrize("day", [0, -1, 3, 1.0, 1.5, True, "1", None, [1]])
def test_summary_of_a_bad_day(send, day):
    send("next_day")
    assert send("summary", day=day) == refused("bad_day")


def test_summary_only_reads_and_may_be_batched(send):
    inner = command("summary", day=1)
    answer = {"ok": True, "accounts": [day_item("bank", 0, 0, 0, 0, 0)]}
    assert send("summary", day=1) == answer
    assert audit(send) == []
    assert batch(send, inner) == {"ok": True, "results": [answer]}
