from kit import statement


def interest(rate):
    return {"do": "interest", "rate": rate}


def paid(cents):
    return {"ok": True, "paid": cents, "left": None}


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def entry(number, kind, amount, balance):
    return {"number": number, "kind": kind, "amount": amount, "balance": balance, "day": 1}


paying = statement(
    "interest",
    '`{"do": "interest", "rate": n}` pays interest to every account other than `bank` that has a balance above zero, '
    "frozen ones too (see `frozen-balance`). `rate` is in hundredths of a percent (150 is 1.5 percent) and must be a JSON integer of at least 1, "
    "of any size, else `bad_amount`. The interest of an account is its balance (money on hold included, credit limit "
    "not counted) times the rate divided by 10000, rounded as in `rounding`, so down; it is worked out for each account "
    "on its own. It answers with `paid`, the sum of all interest (0 when there is none), and, as it takes money out of "
    "`bank`, with `left`, which is `null` (see `left-after-taking-out`), also when nothing is paid. `bank` pays: the "
    "history gets one entry for `bank` with the whole sum, then one for each account paid, in the order of "
    "`account-lists-sorted`, all of kind `interest`. An account whose interest rounds to 0 gets no entry, and when the "
    "sum is 0 `bank` gets none either. There is no fee. "
    "A frozen `bank` cannot pay: when the sum is above 0 the command is refused with `frozen` (see `frozen-balance`), "
    "when it is 0 it is accepted.",
)


@paying.case()
def pays_positive_balances_out_of_the_bank_in_list_order(run):
    commands = [on("open", "cat"), on("open", "Bob"), on("open"), on("open", "dan"), on("deposit", "cat", amount=1000)]
    commands += [on("deposit", "Bob", amount=199), on("deposit", amount=66), on("set_limit", "dan", limit=500)]
    commands += [on("withdraw", "dan", amount=500), on("deposit", "bank", amount=5000), interest(150)]
    commands += [on("history", name) for name in ("bank", "ann", "Bob", "cat", "dan")]
    answers = run(commands)
    assert answers[10] == paid(17)
    assert [answer["entries"][-1] for answer in answers[11:15]] == [
        entry(6, "interest", -17, 4983),
        entry(3, "deposit", 66, 66),
        entry(7, "interest", 2, 201),
        entry(8, "interest", 15, 1015),
    ]
    assert answers[15]["entries"][-1]["kind"] == "withdraw"


@paying.case()
def held_money_and_frozen_accounts_earn(run):
    commands = [on("open"), on("open", "bob"), on("deposit", amount=100), on("deposit", "bob", amount=100)]
    commands += [on("hold", amount=100), on("freeze", "bob"), interest(10000), on("balance"), on("balance", "bob")]
    assert run(commands)[-3:] == [paid(200), {"ok": True, "balance": 200}, {"ok": True, "balance": 200}]


@paying.case()
def the_rate_is_a_whole_number_of_at_least_one(run):
    bad = [0, -1, 1.5, 150.0, True, False, None, "150", [1], {}]
    commands = [on("open"), on("deposit", amount=1)] + [interest(n) for n in bad] + [interest(1), interest(10**30)]
    assert run(commands)[2:] == [{"ok": False, "error": "bad_amount"}] * len(bad) + [paid(0), paid(10**26)]


@paying.case()
def with_nothing_to_pay_a_frozen_bank_is_no_obstacle(run):
    commands = [on("freeze", "bank"), interest(150), on("open"), on("deposit", amount=100), interest(1), interest(100)]
    answers = run(commands)
    assert [answers[i] for i in (1, 4, 5)] == [paid(0), paid(0), {"ok": False, "error": "frozen"}]
