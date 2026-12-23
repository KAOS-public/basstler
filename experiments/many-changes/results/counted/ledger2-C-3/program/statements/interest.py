"""Interest."""

from kit import statement

from helpers import (ANN, BOB, accounts, balance, close, deposit, entry, history, hold, interest, paid, refused, row, set_fee,
                     set_limit, withdraw)

paying = statement("interest", '`{"do": "interest", "rate": r}` pays interest to every account other than `bank` whose '
                               "balance is above zero, frozen ones included (`frozen`), and answers "
                               '`{"ok": true, "paid": cents, "left": null}`: `paid` is the sum of all interest, `left` is '
                               "that of `bank`, which pays (`left`). `rate` is in hundredths of a percent (150 is 1.5 "
                               "percent); it must be a JSON integer (5.0 and `true` are not) of at least 1, otherwise "
                               "`bad_amount`; there is no upper bound. The interest of an account is its balance times the "
                               "rate / 10000, rounded down for each account by itself (`rounding`); money on hold is part "
                               "of the balance, a credit limit is not. There is no fee. Recorded with the kind `interest` "
                               "are first one entry of `bank` with minus the whole sum, then one entry for each account "
                               "that gets interest, in the order of `account_order`. An interest of 0 cents is no entry; "
                               "when `paid` is 0, nothing changes, the command is still accepted, even while `bank` is "
                               "frozen. When `paid` is above 0 and `bank` is frozen, it is refused with `frozen`.")


@paying.case()
def pays_every_account_with_money_in_list_order(run):
    cat = {"do": "open", "account": "Cat"}
    given = run([cat, BOB, ANN, deposit(1000, "Cat"), deposit(200), interest(150), history("bank"), history(),
                 history("Cat"), history("bob")])
    assert given[5] == paid(18)
    assert given[6]["entries"] == [entry(3, "interest", -18, -18)]
    assert given[7]["entries"][-1] == entry(4, "interest", 3, 203)
    assert given[8]["entries"][-1] == entry(5, "interest", 15, 1015)
    assert given[9]["entries"] == []


@paying.case()
def bank_and_accounts_without_money_get_nothing(run):
    given = run([ANN, BOB, set_limit(100), withdraw(100), deposit(500, "bank"), interest(10000), accounts()])
    assert given[-2] == paid(0)
    assert given[-1]["accounts"] == [row("bank", 500), row("ann", -100), row("bob", 0)]


@paying.case()
def held_money_earns_interest_and_there_is_no_fee(run):
    given = run([ANN, deposit(100), hold(100), set_limit(50), set_fee(1000), interest(100), balance()])
    assert given[-2:] == [paid(1), {"ok": True, "balance": 101}]


@paying.case()
def bad_rates_are_refused(run):
    bad = [0, -1, 1.5, 150.0, True, "150", None]
    assert run([ANN, *map(interest, bad)])[1:] == [refused("bad_amount")] * len(bad)
