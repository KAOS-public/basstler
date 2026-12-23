from kit import standing, statement

DONE = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def fee(kind, rate):
    return {"do": "set_fee", "kind": kind, "rate": rate}


def set_limit(limit, account="ann"):
    return on("set_limit", account, limit=limit)


def was(limit):
    return {"ok": True, "before": limit}


credit = statement(
    "credit-limit",
    '`{"do": "set_limit", "account": name, "limit": n}` sets the limit of the account to n cents: its balance may then '
    "go down to -n instead of 0, unless it has a minimum (see `minimum-is-kept`). It answers with `before` (see `set-answers-before`), the limit until then, and no "
    "other fields. A new account has limit 0. The limit concerns only that account and holds until it is set again. "
    "`limit` must be a JSON integer of at least 0, of any size; anything else (negative, a number written with a "
    "fraction or exponent, `true`, `false`, `null`, text, a list, an object) is refused with `bad_amount`. A limit "
    "under which the present balance would already be too low (balance minus holds below -n, see "
    "`money-on-hold-is-gone`) is refused with `insufficient`; exactly -n is accepted. Names are looked up as in `lookups`. Setting a limit changes no balance, so "
    "it is also possible for a frozen account. The account `bank` may go below zero without any limit (see "
    "`bank-has-enough-money`): a limit can be set for it and is answered as `before` the next time, but it restricts "
    "nothing, and no limit for `bank` is refused with `insufficient`.",
)


@credit.case()
def the_balance_may_go_down_to_minus_the_limit(run):
    def take(amount):
        return on("withdraw", amount=amount)

    commands = [on("open"), set_limit(300), take(301), take(300), take(1), on("balance")]
    assert run(commands)[1:] == [
        was(0),
        refused("insufficient"),
        {"ok": True, "balance": -300, "left": 0},
        refused("insufficient"),
        {"ok": True, "balance": -300},
    ]


@credit.case()
def a_transfer_may_use_the_limit_of_the_paying_account_only(run):
    def move(source, target, amount):
        return {"do": "transfer", "from": source, "to": target, "amount": amount}

    commands = [on("open"), on("open", "bob"), set_limit(50), move("bob", "ann", 1), move("ann", "bob", 51), move("ann", "bob", 50)]
    commands += [on("balance"), on("balance", "bob")]
    assert run(commands)[3:] == [
        refused("insufficient"),
        refused("insufficient"),
        {"ok": True, "left": 0},
        {"ok": True, "balance": -50},
        {"ok": True, "balance": 50},
    ]


@credit.case()
def a_limit_too_low_for_the_balance_is_refused(run):
    commands = [on("open"), set_limit(100), on("withdraw", amount=60), set_limit(59), set_limit(0), set_limit(60), set_limit(100)]
    commands += [on("deposit", amount=60), set_limit(0), on("withdraw", amount=1)]
    answers = run(commands)
    assert answers[3:7] == [refused("insufficient"), refused("insufficient"), was(100), was(60)]
    assert answers[7:] == [{"ok": True, "balance": 0}, was(100), refused("insufficient")]


@credit.case()
def a_limit_is_a_whole_number_of_at_least_zero(run):
    bad = [-1, 1.5, 5.0, 0.0, True, False, None, "5", [5], {}]
    commands = [on("open")] + [set_limit(n) for n in bad] + [set_limit(0), set_limit(10**30), set_limit(1)]
    assert run(commands)[1:] == [refused("bad_amount")] * len(bad) + [was(0), was(0), was(10**30)]


before = standing(
    "set-answers-before",
    "Every command whose name begins with `set_`, also those added later, answers with `before`: the value that was "
    "valid until then for what the command sets (also when the new value is the same).",
)


@before.case("set_limit")
def set_limit_answers_the_limit_until_then(run):
    commands = [on("open"), on("open", "bob"), set_limit(300), set_limit(20), set_limit(20), set_limit(5, "bob")]
    assert run(commands)[2:] == [was(0), was(300), was(20), was(0)]


for command in ("open", "deposit", "withdraw", "balance", "transfer", "history", "freeze", "unfreeze"):
    before.exempt_command(command, "its name does not begin with `set_`")


before.exempt_command("audit", "its name does not begin with `set_`")


@before.case("set_fee")
def set_fee_answers_the_rate_of_that_kind(run):
    commands = [fee("withdraw", 30), fee("transfer", 7), fee("withdraw", 30), fee("withdraw", 2), fee("transfer", 7)]
    assert run(commands) == [was(0), was(0), was(30), was(30), was(7)]

for command in ("accounts", "total"):
    before.exempt_command(command, "its name does not begin with `set_`")


before.exempt_command("close", "its name does not begin with `set_`")


for command in ("hold", "release", "capture", "holds", "available"):
    before.exempt_command(command, "its name does not begin with `set_`")


before.exempt_command("undo", "its name does not begin with `set_`")


before.exempt_command("batch", "its name does not begin with `set_`; a `set_` command inside answers `before` as alone")


before.exempt_command("interest", "its name does not begin with `set_`")


@before.case("set_daily_limit")
def set_daily_limit_answers_the_limit_until_then(run):
    daily = [on("set_daily_limit", amount=n) for n in (7, 7, None, 3)]
    assert run([on("open")] + daily)[1:] == [was(None), was(7), was(7), was(None)]


before.exempt_command("next_day", "its name does not begin with `set_`")


for command in ("schedule", "cancel_payment", "payments"):
    before.exempt_command(command, "its name does not begin with `set_`")


before.exempt_command("rename", "its name does not begin with `set_`")


@before.case("set_owner")
def set_owner_answers_the_owner_until_then(run):
    owners = [on("set_owner", owner="Bo"), on("set_owner", owner="Bo", by="Bo"), on("set_owner", owner=None, by="Bo")]
    assert run([on("open")] + owners)[1:] == [was(None), was("Bo"), was("Bo")]


def minimum(amount, account="ann", **more):
    return {"do": "set_minimum", "account": account, "amount": amount, **more}


@before.case("set_minimum")
def set_minimum_answers_the_minimum_until_then(run):
    commands = [{"do": "open", "account": "ann"}, {"do": "deposit", "account": "ann", "amount": 9}, minimum(7), minimum(3), minimum(3)]
    assert [answer["before"] for answer in run(commands)[2:]] == [0, 7, 3]


before.exempt_command("split", "its name does not begin with `set_`")


before.exempt_command("summary", "its name does not begin with `set_`")
