from kit import statement

OPEN = {"do": "open", "account": "ann"}
BOB = {"do": "open", "account": "bob"}
DEPOSIT = {"do": "deposit", "account": "ann", "amount": 1000}
PAY = {"do": "interest", "rate": 150}


def history(name):
    return {"do": "history", "account": name}


def entry(number, amount, balance):
    return {"number": number, "kind": "interest", "amount": amount, "balance": balance, "day": 1}


def paid(amount):
    return {"ok": True, "paid": amount, "left": None}


interest = statement(
    "interest",
    "`interest` pays interest to every account other than `bank` whose balance is above zero, frozen or not. "
    "`rate` is in hundredths of a percent (150 is 1.5 percent) and must be a JSON whole number of at least 1, written "
    "as an `amount` is (see `amounts`), otherwise `bad_amount`; there is no upper limit. The interest of an account is "
    "its balance times `rate` divided by 10000, rounded down to whole cents for each account on its own (see "
    "`rounding`); money on hold is part of the balance and earns interest too. It answers `paid`, the sum of all "
    "interest, and `left`, which is `null` as the money leaves `bank` (see `money_left` and `bank_left`), also when "
    "`paid` is 0. The entries have the kind `interest`: first one for `bank` with minus the whole sum, then one for "
    "each account that gets interest, in the order of `account_order`. An interest of 0 writes no entry (see "
    "`zero_not_recorded`), and when `paid` is 0 `bank` has none either. Money leaves `bank`, so while `bank` is "
    "frozen: when `paid` is above 0 the command is "
    "refused with `frozen`, when `paid` is 0 it is accepted. `bank` may go below zero.",
)


@interest.case()
def bank_pays_first_then_the_accounts_in_list_order(run):
    got = run([BOB, OPEN, {**DEPOSIT, "account": "bob", "amount": 200}, DEPOSIT, PAY,
               history("bank"), history("ann"), history("bob")])
    assert got[4] == paid(18)
    assert got[5]["entries"] == [entry(3, -18, -18)]
    assert got[6]["entries"][-1] == entry(4, 15, 1015)
    assert got[7]["entries"][-1] == entry(5, 3, 203)


@interest.case()
def only_balances_above_zero_earn(run):
    got = run([OPEN, BOB, {"do": "set_limit", "account": "ann", "limit": 500},
               {"do": "withdraw", "account": "ann", "amount": 500}, {"do": "deposit", "account": "bank", "amount": 900},
               PAY, {"do": "accounts"}])
    assert got[5] == paid(0)
    assert [a["balance"] for a in got[6]["accounts"]] == [900, -500, 0]


@interest.case()
def frozen_accounts_get_interest_too(run):
    got = run([OPEN, BOB, DEPOSIT, {**DEPOSIT, "account": "bob"}, {"do": "freeze", "account": "ann"}, PAY,
               history("ann")])
    assert got[5] == paid(30)
    assert [e["kind"] for e in got[6]["entries"]] == ["deposit", "interest"]


@interest.case()
def rate_must_be_a_whole_number_of_at_least_one(run):
    bad = [0, -1, 1.5, 1.0, 1e2, True, "5", None, [5]]
    got = run([{**PAY, "rate": value} for value in bad])
    assert got == [{"ok": False, "error": "bad_amount"}] * len(bad)
    assert run([OPEN, DEPOSIT, {**PAY, "rate": 10**20}])[-1] == paid(10**19)
