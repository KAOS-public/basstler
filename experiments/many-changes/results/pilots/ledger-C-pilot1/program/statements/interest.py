from kit import statement

OK = {"ok": True}


def opened(account):
    return {"do": "open", "account": account}


def money(do, amount, account="ann"):
    return {"do": do, "account": account, "amount": amount}


def interest(rate):
    return {"do": "interest", "rate": rate}


def history(account):
    return {"do": "history", "account": account}


def paid(amount):
    return {"ok": True, "paid": amount}


def entry(number, amount, balance, kind="interest"):
    return {"number": number, "kind": kind, "amount": amount, "balance": balance}


paying_interest = statement(
    "interest",
    "`interest` with `rate` pays interest to every account other than `bank` that has a balance above zero and is not "
    "frozen, and answers `paid`, the sum of all interest (0 when there is none; the command is accepted then too). "
    "`rate` is in hundredths of a percent (150 is 1.5 percent) and must be a JSON integer of at least 1, otherwise "
    "`bad_amount`; there is no upper limit. Each account gets balance times rate / 10000, on its whole balance: holds "
    "and credit limits do not count. The sum is paid out of `bank`, whose balance may go below zero. There is no fee.",
)


@paying_interest.case()
def only_balances_above_zero_earn(run):
    commands = [opened("ann"), opened("bob"), opened("cid"), money("deposit", 1000),
                {"do": "set_limit", "account": "bob", "limit": 500}, money("withdraw", 500, "bob"),
                interest(150), {"do": "accounts"}]
    answers = run(commands)
    assert answers[-2] == paid(15)
    assert [a["balance"] for a in answers[-1]["accounts"]] == [1015, -15, -500, 0]


@paying_interest.case()
def the_bank_earns_nothing_even_above_zero(run):
    commands = [money("deposit", 1000, "bank"), interest(10000), {"do": "balance", "account": "bank"}]
    assert run(commands)[1:] == [paid(0), {"ok": True, "balance": 1000}]


@paying_interest.case()
def held_money_earns_and_no_fee_is_taken(run):
    fees = [{"do": "set_fee", "kind": kind, "amount": 5} for kind in ("withdraw", "transfer")]
    commands = [opened("ann"), *fees, money("deposit", 100), money("hold", 100), interest(20000),
                {"do": "available", "account": "ann"}]
    assert run(commands)[-2:] == [paid(200), {"ok": True, "available": 200}]


@paying_interest.case()
def the_rate_is_a_whole_number_from_one(run):
    bad = [0, -1, 1.5, 150.0, True, False, None, "150"]
    assert run([*map(interest, bad)]) == [{"ok": False, "error": "bad_amount"}] * len(bad)


rounding = statement(
    "interest_rounding",
    "The interest of each account is rounded on its own to the nearest cent, and exactly half a cent to the even cent; "
    "`paid` is the sum of the rounded amounts. It is exact for numbers of any size.",
)


@rounding.case()
def halves_go_to_the_even_cent(run):
    # at 50 percent: 0.5, 1.5, 2.5 and 3.5 cents
    names = ["a", "b", "c", "d"]
    deposits = [money("deposit", amount, name) for name, amount in zip(names, (1, 3, 5, 7))]
    answers = run([*map(opened, names), *deposits, interest(5000), {"do": "accounts"}])
    assert answers[-2] == paid(0 + 2 + 2 + 4)
    assert [a["balance"] for a in answers[-1]["accounts"][:2] + answers[-1]["accounts"][3:]] == [1, 5, 7, 11]


@rounding.case()
def other_fractions_go_to_the_nearest_cent(run):
    for balance, cents in ((49, 0), (51, 1), (149, 1), (151, 2)):
        assert run([opened("ann"), money("deposit", balance), interest(100)])[-1] == paid(cents)


@rounding.case()
def large_balances_stay_exact(run):
    big = 10**30 + 1
    assert run([opened("ann"), money("deposit", big), interest(10000)])[-1] == paid(big)


entries = statement(
    "interest_entries",
    "`interest` writes entries of the kind `interest`: first one for `bank` with the whole sum (negative), then one for "
    "each account that gets interest, in the order of lists of accounts. An account whose interest rounds to 0 gets no "
    "entry, and when the sum is 0 there is none for `bank` either.",
)


@entries.case()
def the_bank_first_then_in_list_order(run):
    names = ["bob", "Cid", "ann"]
    deposits = [money("deposit", 100, name) for name in names]
    commands = [*map(opened, names), *deposits, interest(100),
                *map(history, ["bank", "ann", "bob", "Cid"])]
    assert [a["entries"][-1] for a in run(commands)[-4:]] == [
        entry(4, -3, -3), entry(5, 1, 101), entry(6, 1, 101), entry(7, 1, 101)]


@entries.case()
def nothing_is_written_for_zero(run):
    commands = [opened("ann"), money("deposit", 1), interest(1), history("bank"), history("ann"),
                money("deposit", 1), history("ann")]
    answers = run(commands)
    assert answers[2:4] == [paid(0), {"ok": True, "entries": []}]
    assert answers[-1]["entries"][-1] == entry(2, 1, 2, "deposit")
