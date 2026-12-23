from kit import statement

OPEN = {"do": "open", "account": "ann"}
OPEN_BOB = {"do": "open", "account": "bob"}
BALANCE = {"do": "balance", "account": "ann"}
BALANCE_BOB = {"do": "balance", "account": "bob"}
OK = {"ok": True}


def money(do, amount, account="ann"):
    return {"do": do, "account": account, "amount": amount}


def transfer(amount, source="ann", target="bob"):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


def refused(error):
    return {"ok": False, "error": error}


def set_limit(limit, account="ann"):
    return {"do": "set_limit", "account": account, "limit": limit}


def at(balance):
    return {"ok": True, "balance": balance}


credit_limit = statement(
    "credit_limit",
    "`set_limit` with `account` and `limit` sets the account's credit limit, in whole cents; it names no answer fields. "
    "The balance may then go down to minus the limit by `withdraw` or `transfer`. A new limit replaces the old one, "
    "it is not added to it. A newly opened account has the limit 0. Each account has its own limit.",
)


@credit_limit.case()
def the_balance_goes_down_to_minus_the_limit(run):
    commands = [OPEN, set_limit(300), money("withdraw", 301), money("withdraw", 300), money("withdraw", 1),
                money("deposit", 100), BALANCE]
    assert run(commands)[1:] == [OK, refused("insufficient"), at(-300), refused("insufficient"), at(-200), at(-200)]


@credit_limit.case()
def transfers_use_the_limit_of_the_source(run):
    commands = [OPEN, OPEN_BOB, money("deposit", 10), set_limit(20), transfer(31), transfer(30), BALANCE, BALANCE_BOB,
                transfer(31, "bob", "ann")]
    assert run(commands)[4:] == [refused("insufficient"), OK, at(-20), at(30), refused("insufficient")]


@credit_limit.case()
def a_new_limit_replaces_the_old_one(run):
    commands = [OPEN, set_limit(100), set_limit(50), money("withdraw", 51), set_limit(0), money("withdraw", 1)]
    assert run(commands)[3:] == [refused("insufficient"), OK, refused("insufficient")]


limit_values = statement(
    "limit_values",
    "A `limit` must be a JSON integer of at least 0, otherwise `bad_amount`. `true`, `false`, `null`, text and numbers "
    "written with a fraction or exponent (also `5.0`) are refused. There is no upper limit.",
)


@limit_values.case()
def only_integers_from_zero(run):
    bad = [-1, 1.5, 0.0, 5.0, True, False, None, "5"]
    assert run([OPEN, set_limit(0), *map(set_limit, bad)])[1:] == [OK] + [refused("bad_amount")] * len(bad)


@limit_values.case()
def large_limits_stay_exact(run):
    big = 10**30 + 1
    assert run([OPEN, set_limit(big), money("withdraw", big)])[-1] == at(-big)


limit_below_balance = statement(
    "limit_below_balance",
    "A `set_limit` under which the present balance minus the holds would be too low (below minus the new limit) is "
    "refused with `insufficient`; exactly minus the new limit is accepted. For `bank`, which has no lower bound, every "
    "limit is accepted.",
)


@limit_below_balance.case()
def the_limit_cannot_drop_below_the_debt(run):
    commands = [OPEN, set_limit(100), money("withdraw", 60), set_limit(59), set_limit(0), set_limit(60),
                money("withdraw", 1)]
    assert run(commands)[3:] == [refused("insufficient")] * 2 + [OK, refused("insufficient")]
