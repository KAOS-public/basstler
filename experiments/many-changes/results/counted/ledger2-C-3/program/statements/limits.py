"""Credit limits, and the rule about commands that set a value."""

from kit import standing, statement

from helpers import split
from helpers import (ANN, BALANCE, BOB, OK, deposit, entry, freeze, history, refused, set_fee, set_limit, transfer, unfreeze, withdraw, hold, release, available, daily_limit)
from helpers import by, set_owner


def was(value):
    return {"ok": True, "before": value}


limiting = statement("credit_limit", 
    '`{"do": "set_limit", "account": name, "limit": n}` sets the credit limit of the account to n cents: its '
    'balance may then go down to -n, except while its minimum is above 0 (`minimum_stays`): then the limit does '
    'not count, though it can be set and is kept. A newly opened account has the limit 0. It only looks up the '
    'account. `limit` must be a JSON integer (5.0 and `true` are not) of at least 0, otherwise `bad_amount`. A '
    'limit under which the present balance would already be too low (balance minus all holds below -n) is refused '
    'with `insufficient`; a balance minus holds of exactly -n is accepted; for `bank` no balance is too low '
    '(`bank_is_unlimited`). It answers `{"ok": true, "before": as `before` says}`, changes no balance and is no '
    'entry of a history.')


@limiting.case()
def balance_goes_down_to_minus_the_limit(run):
    given = run([ANN, set_limit(300), withdraw(301), withdraw(300), BALANCE])
    assert given[1:] == [was(0), refused("insufficient"), {"ok": True, "balance": -300, "left": 0},
                         {"ok": True, "balance": -300}]


@limiting.case()
def transfer_can_use_the_credit(run):
    given = run([ANN, BOB, deposit(5), set_limit(10), transfer(16), transfer(15), history()])
    assert given[4:6] == [refused("insufficient"), {"ok": True, "left": 0}]
    assert given[-1]["entries"][-1] == entry(2, "transfer", -15, -10)


@limiting.case()
def limit_cannot_be_below_the_debt(run):
    given = run([ANN, set_limit(300), withdraw(200), set_limit(199), set_limit(0), set_limit(200), withdraw(1)])
    assert given[3:] == [refused("insufficient"), refused("insufficient"), was(300), refused("insufficient")]


@limiting.case()
def holds_count_against_a_lower_limit(run):
    given = run([ANN, set_limit(10), hold(8), set_limit(7), set_limit(8), release(), set_limit(0)])
    assert given[3:] == [refused("insufficient"), was(10), {"ok": True}, was(8)]


@limiting.case()
def limit_can_be_taken_back(run):
    given = run([ANN, set_limit(5), set_limit(0), withdraw(1)])
    assert given[1:] == [was(0), was(5), refused("insufficient")]


@limiting.case()
def limit_is_per_account(run):
    assert run([ANN, BOB, set_limit(5), withdraw(1, "bob")])[-1] == refused("insufficient")


@limiting.case()
def bad_limits_are_refused(run):
    bad = [-1, 1.5, 5.0, True, "5", None]
    assert run([ANN, *map(set_limit, bad), set_limit(0)])[1:] == [*[refused("bad_amount")] * len(bad), was(0)]


before = standing("before", "Every command whose name begins with `set_` answers, when accepted, with `before`: the value "
                            "that it sets, as it was valid until then, also when it was never set (the default) or stays "
                            "the same.")


@before.case("set_limit")
def set_limit_says_the_limit_until_then(run):
    given = run([ANN, set_limit(7), set_limit(7), set_limit(2), set_limit(0)])
    assert given[1:] == [was(0), was(7), was(7), was(2)]


@before.case("set_fee")
def set_fee_says_the_rate_until_then(run):
    given = run([set_fee(7), set_fee(7), set_fee(2), set_fee(0), set_fee(0)])
    assert given == [was(0), was(7), was(7), was(2), was(0)]


for other in ("hold", "release", "capture", "holds", "available"):
    before.exempt_command(other, "its name does not begin with set_")
for other in ("open", "deposit", "withdraw", "balance", "transfer", "history", "freeze", "unfreeze", "audit", "accounts", "total", "close"):
    before.exempt_command(other, "its name does not begin with set_")


before.exempt_command("undo", "its name does not begin with set_")

before.exempt_command("batch", "its name does not begin with set_")


before.exempt_command("interest", "its name does not begin with set_")


@before.case("set_daily_limit")
def set_daily_limit_says_the_limit_until_then(run):
    given = run([ANN, daily_limit(None), daily_limit(7), daily_limit(7), daily_limit(0), daily_limit(None), daily_limit(2)])
    assert given[1:] == [was(None), was(None), was(7), was(7), was(0), was(None)]


before.exempt_command("next_day", "its name does not begin with set_")
for other in ("schedule", "cancel_payment", "payments"):
    before.exempt_command(other, "its name does not begin with set_")


before.exempt_command("rename", "its name does not begin with set_")

@before.case("set_owner")
def set_owner_says_the_owner_until_then(run):
    given = run([ANN, set_owner(None), set_owner("Cy"), by(set_owner("Cy"), "Cy"), by(set_owner(None), "Cy"), set_owner()])
    assert [answer["before"] for answer in given[1:]] == [None, None, "Cy", "Cy", None]


from helpers import set_minimum


@before.case("set_minimum")
def set_minimum_says_the_minimum_until_then(run):
    given = run([ANN, deposit(9), set_minimum(0), set_minimum(7), set_minimum(7), set_minimum(2), set_minimum(0)])
    assert [answer["before"] for answer in given[2:]] == [0, 0, 7, 7, 2]


before.exempt_command("split", "it sets no value")


from helpers import summary


before.exempt_command("summary", "its name does not begin with set_")
