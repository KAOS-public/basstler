"""The account `bank` and the fees."""

from kit import standing, statement

from helpers import ANN, CAT, balance, split, split_done
from helpers import (ANN, BOB, OK, balance, deposit, entry, freeze, history, refused, set_fee, set_limit, transfer, unfreeze, withdraw, hold, capture, available, interest, paid,
                     NEXT_DAY, schedule, new_day)


def was(rate):
    return {"ok": True, "before": rate}


def money(cents):
    return {"ok": True, "balance": cents}


existing = statement("bank_account", "There is always an account named `bank`: it exists from the start of the program, "
                                     "with balance 0 and no entries. It is an account like every other, so commands "
                                     "can use it as such, except where a statement says otherwise.")


@existing.case()
def bank_is_there_from_the_start(run):
    given = run([balance("bank"), history("bank"), {"do": "open", "account": " bank "}])
    assert given == [money(0), {"ok": True, "entries": []}, refused("exists")]


@existing.case()
def bank_can_get_deposits_and_be_frozen(run):
    given = run([deposit(5, "bank"), freeze("bank"), deposit(1, "bank"), withdraw(1, "bank")])
    assert given == [money(5), OK, money(6), refused("frozen")]


unlimited = standing("bank_is_unlimited", "`bank` always has enough money: its balance may go below zero without any "
                                          "limit, and no command is ever refused with `insufficient` because of the money "
                                          "or the credit limit of `bank`. Wherever an answer says how much can still be "
                                          "taken out of an account (such as `left`), it is `null` for `bank`.")


@unlimited.case("withdraw")
def bank_can_be_emptied_beyond_zero(run):
    assert run([withdraw(10**12, "bank")]) == [{"ok": True, "balance": -10**12, "left": None}]


@unlimited.case("transfer")
def bank_can_always_send(run):
    given = run([ANN, transfer(500, "bank", "ann"), balance("bank")])
    assert given[1:] == [{"ok": True, "left": None}, money(-500)]


@unlimited.case("set_limit", "withdraw")
def a_limit_of_bank_limits_nothing(run):
    given = run([withdraw(9, "bank"), set_limit(0, "bank"), withdraw(1, "bank")])
    assert given[1:] == [was(0), {"ok": True, "balance": -10, "left": None}]


@unlimited.case("hold", "available", "capture")
def bank_can_always_hold(run):
    given = run([hold(10, "bank"), available("bank"), capture()])
    assert given == [{"ok": True, "hold": 1}, {"ok": True, "available": None}, {"ok": True, "left": None}]


for other in ("release", "holds"):
    unlimited.exempt_command(other, "it takes no money out and does not say how much can be taken out")
for other in ("open", "deposit"):
    unlimited.exempt_command(other, "it takes no money out and does not say how much can be taken out")
for other in ("balance", "history", "audit", "accounts", "total"):
    unlimited.exempt_command(other, "it only reads and does not say how much can be taken out")
for other in ("freeze", "unfreeze", "set_fee", "close"):
    unlimited.exempt_command(other, "it moves no money and does not say how much can be taken out")


rates = statement("set_fee", '`{"do": "set_fee", "kind": kind, "rate": r}` sets the fee rate of the command `kind`, which '
                             "is `withdraw` or `transfer` (it may be assumed to be one of the two), and answers "
                             '`{"ok": true, "before": as `before` says}`. The rate is in hundredths of a percent of the '
                             "amount (50 is half a percent). `rate` must be a JSON integer (5.0 and `true` are not) of at "
                             "least 0, otherwise `bad_amount`; there is no upper bound. Each of the two kinds has its own "
                             "rate; at the start both are 0.")


@rates.case()
def each_kind_has_its_own_rate(run):
    given = run([set_fee(50), set_fee(7, "transfer"), set_fee(0), set_fee(20000, "transfer")])
    assert given == [was(0), was(0), was(50), was(7)]


@rates.case()
def bad_rates_are_refused(run):
    bad = [-1, 1.5, 5.0, True, "5", None]
    assert run([*map(set_fee, bad), set_fee(0)]) == [*[refused("bad_amount")] * len(bad), was(0)]


charging = statement("fee", 
    'Each accepted `withdraw`, `transfer` or `split` also takes the fee from the account the money leaves and gives it to '
    '`bank`. The fee is the rate of that command (`set_fee`; a `split` has the rate of `transfer` and pays one fee) as a part of the amount, amount * rate / 10000, '
    'rounded as `rounding` says. The account needs enough money for amount and fee together (balance plus credit '
    'limit minus holds; with a minimum above 0, balance minus minimum minus holds, see `minimum_stays`), otherwise '
    '`insufficient` and nothing happens. When the money leaves `bank`, there is no fee. The fee is recorded after '
    'the entries of the command itself, as entries of kind `fee`: first for the account that pays, then for '
    '`bank`; also when `bank` is the target of the transfer. A fee of 0 changes and records nothing. The `balance` '
    'that `withdraw` answers is the one after the fee.')


@charging.case()
def withdraw_pays_the_fee_to_bank(run):
    given = run([ANN, deposit(1000), set_fee(1000), withdraw(200), history(), history("bank")])
    assert given[3] == {"ok": True, "balance": 780, "left": 780}
    assert given[4]["entries"][1:] == [entry(2, "withdraw", -200, 800), entry(3, "fee", -20, 780)]
    assert given[5]["entries"] == [entry(4, "fee", 20, 20)]


@charging.case()
def transfer_records_its_own_entries_before_the_fee(run):
    given = run([ANN, deposit(1000), set_fee(1000, "transfer"), transfer(200, "ann", "bank"), history(), history("bank")])
    assert given[3] == {"ok": True, "left": 780}
    assert given[4]["entries"][1:] == [entry(2, "transfer", -200, 800), entry(4, "fee", -20, 780)]
    assert given[5]["entries"] == [entry(3, "transfer", 200, 200), entry(5, "fee", 20, 220)]


@charging.case()
def amount_and_fee_must_both_be_covered(run):
    given = run([ANN, BOB, deposit(100), set_fee(1000), set_fee(1000, "transfer"), withdraw(100), transfer(91),
                 set_limit(1), transfer(91), balance("bank")])
    assert given[5:7] == [refused("insufficient")] * 2
    assert given[-2:] == [{"ok": True, "left": 0}, money(10)]


@charging.case()
def money_on_hold_cannot_pay_the_fee(run):
    given = run([ANN, deposit(100), set_fee(1000), hold(1), withdraw(91), withdraw(90)])
    assert given[-2:] == [refused("insufficient"), {"ok": True, "balance": 1, "left": 0}]


@charging.case()
def capture_has_no_fee(run):
    given = run([ANN, deposit(100), set_fee(1000), set_fee(1000, "transfer"), hold(100), capture(), balance("bank")])
    assert given[-2:] == [{"ok": True, "left": 0}, money(0)]


@charging.case()
def bank_pays_no_fee(run):
    given = run([ANN, set_fee(1000), set_fee(1000, "transfer"), withdraw(100, "bank"), transfer(100, "bank", "ann"),
                 balance("bank")])
    assert given[3] == {"ok": True, "balance": -100, "left": None}
    assert given[-1] == money(-200)


@charging.case()
def deposits_have_no_fee(run):
    given = run([ANN, set_fee(1000), set_fee(1000, "transfer"), deposit(100), balance("bank")])
    assert given[-2:] == [money(100), money(0)]


@charging.case()
def a_frozen_bank_still_gets_fees(run):
    given = run([ANN, BOB, deposit(100), freeze("bank"), set_fee(1000), set_fee(1000, "transfer"), withdraw(10),
                 transfer(10), balance("bank")])
    assert given[-3:] == [{"ok": True, "balance": 89, "left": 89}, {"ok": True, "left": 78}, money(2)]


unlimited.exempt_command("undo", "it only restores an earlier state and does not say how much can be taken out")
unlimited.exempt_command("batch", "it takes no money out itself; the commands in it do as alone (`in_batch`)")


@unlimited.case("interest")
def bank_pays_interest_without_money(run):
    given = run([ANN, deposit(100), interest(10000), balance("bank")])
    assert given[-2:] == [paid(100), money(-100)]


for other in ("schedule", "cancel_payment", "payments"):
    unlimited.exempt_command(other, "it takes no money out and does not say how much can be taken out")


unlimited.exempt_command("set_daily_limit", "it is refused for `bank` with `reserved` (`set_daily_limit`)")


@unlimited.case("next_day", "schedule")
def a_payment_from_bank_needs_no_money(run):
    given = run([ANN, schedule(9, source="bank", target="ann"), NEXT_DAY, balance("bank")])
    assert given[-2:] == [new_day(2), {"ok": True, "balance": -9}]


unlimited.exempt_command("rename", "it takes no money out and does not say how much can be taken out")

unlimited.exempt_command("set_owner", "it does not decide whether an account has enough money")


from helpers import set_minimum


@unlimited.case("set_minimum")
def bank_gets_no_minimum(run):
    given = run([set_minimum(1, "bank"), {"do": "withdraw", "account": "bank", "amount": 1}])
    assert given == [{"ok": False, "error": "reserved"}, {"ok": True, "balance": -1, "left": None}]


@unlimited.case("split")
def bank_can_always_split_and_pays_no_fee(run):
    given = run([ANN, CAT, set_fee(1000, "transfer"), split(100, ("ann", 1), ("cat", 1), source="bank"), balance("bank")])
    assert given[-2:] == [split_done([50, 50], None), money(-100)]


from helpers import summary


unlimited.exempt_command("summary", "it only reads and does not say how much can be taken out")
