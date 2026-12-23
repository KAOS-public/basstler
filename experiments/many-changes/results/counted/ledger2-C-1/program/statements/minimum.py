from kit import standing, statement

DONE = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def minimum(amount, account="ann", **more):
    return on("set_minimum", account, amount=amount, **more)


def limit(cents):
    return on("set_limit", limit=cents)


def move(amount, source="ann", target="bob"):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


def was(cents):
    return {"ok": True, "before": cents}


RICH = [on("open"), on("open", "bob"), on("deposit", amount=100)]
SHORT = refused("insufficient")

setting = statement(
    "set-minimum",
    '`{"do": "set_minimum", "account": name, "amount": n}` sets the minimum of the account: the amount in cents that '
    "must stay in it (see `minimum-is-kept`). It answers with `before` (see `set-answers-before`), the minimum until "
    "then, and no other fields. A new account has minimum 0, which asks for nothing. The minimum holds until it is set "
    "again. `amount` must be a JSON integer of at least 0, of any size; anything else (also `null`) is refused with "
    "`bad_amount`. Names are looked up as in `lookups`. For `bank` it is refused with `reserved`, also for 0. A minimum "
    "above 0 that the account does not have now, that is one above balance minus holds (the credit limit does not "
    "count), is refused with `insufficient`; exactly balance minus holds is accepted. 0 is always accepted, also when "
    "the balance is below zero. It changes no balance, so it works also for a frozen account.",
)


@setting.case()
def a_minimum_is_a_whole_number_of_at_least_zero(run):
    bad = [-1, 1.5, 5.0, True, None, "5", [5], {}]
    commands = RICH + [minimum(n) for n in bad] + [minimum(100), minimum(0), minimum(7), minimum(7), on("balance")]
    answers = run(commands)[3:]
    assert answers == [refused("bad_amount")] * len(bad) + [was(0), was(100), was(0), was(7), {"ok": True, "balance": 100}]


@setting.case()
def the_minimum_must_be_there_without_credit_and_holds(run):
    commands = RICH + [limit(50), on("hold", amount=30), minimum(71), minimum(70), minimum(0)]
    assert run(commands)[-3:] == [SHORT, was(0), was(70)]


@setting.case()
def zero_is_accepted_below_zero(run):
    commands = RICH + [limit(50), on("withdraw", amount=120), minimum(1), minimum(0)]
    assert run(commands)[-2:] == [SHORT, was(0)]


@setting.case()
def the_bank_gets_no_minimum(run):
    assert run([minimum(0, "bank"), minimum(5, "bank")]) == [refused("reserved")] * 2


kept = standing(
    "minimum-is-kept",
    "While the minimum of an account (see `set-minimum`) is above 0, its credit limit does not count (the limit stays "
    "set, can still be set, and counts again once the minimum is 0), and the account has enough money only for what "
    "leaves at least the minimum: what is available is balance minus holds minus minimum. Wherever the program decides "
    "whether the account has enough money, also in commands added later, anything more is refused with `insufficient`, "
    "fees included, and wherever an answer says what can still be taken out, it is that amount. An account with a "
    "minimum above 0 cannot be closed: `not_empty`. Design: `Bank._available` subtracts the minimum; since "
    "`set_minimum` asks for money that is there, such an account never has a balance of 0.",
)


@kept.case("withdraw", "set_minimum", "set_limit", "available")
def only_what_is_above_the_minimum_can_be_withdrawn(run):
    commands = RICH + [limit(50), minimum(40), on("available"), on("withdraw", amount=61), on("withdraw", amount=60)]
    commands += [minimum(0), on("available")]
    assert run(commands)[5:] == [
        {"ok": True, "available": 60},
        SHORT,
        {"ok": True, "balance": 40, "left": 0},
        was(40),
        {"ok": True, "available": 90},
    ]


@kept.case("transfer", "set_fee", "set_minimum")
def a_transfer_and_its_fee_leave_the_minimum(run):
    commands = RICH + [{"do": "set_fee", "kind": "transfer", "rate": 1000}, minimum(12), move(81), move(80)]
    assert run(commands)[-2:] == [SHORT, {"ok": True, "left": 0}]


@kept.case("hold", "capture", "release", "holds", "set_minimum")
def holds_leave_the_minimum_and_can_be_captured(run):
    commands = RICH + [minimum(40), on("hold", amount=61), on("hold", amount=50), on("hold", amount=10), on("holds")]
    commands += [{"do": "release", "hold": 2}, {"do": "capture", "hold": 1}]
    answers = run(commands)
    assert answers[4] == SHORT and len(answers[7]["holds"]) == 2
    assert answers[-2:] == [DONE, {"ok": True, "left": 10}]


@kept.case("schedule", "next_day", "set_minimum")
def a_planned_payment_leaves_the_minimum(run):
    plan = {"do": "schedule", "from": "ann", "to": "bob", "amount": 61, "day": 2}
    commands = RICH + [plan, minimum(40), {"do": "next_day"}]
    assert run(commands)[-1] == {"ok": True, "day": 2, "failed": [{"payment": 1, "error": "insufficient"}]}


@kept.case("close", "set_minimum")
def an_account_with_a_minimum_is_not_closed(run):
    commands = RICH + [minimum(100), on("close"), minimum(0), on("withdraw", amount=100), on("close")]
    answers = run(commands)
    assert answers[4] == refused("not_empty") and answers[-1] == DONE


@kept.case("batch", "set_minimum")
def the_minimum_counts_inside_a_batch(run):
    commands = RICH + [{"do": "batch", "commands": [minimum(40), on("withdraw", amount=61)]}]
    assert run(commands)[-1] == {"ok": False, "error": "insufficient", "at": 1}


@kept.case("undo", "set_minimum")
def undo_brings_the_credit_back(run):
    commands = RICH + [limit(50), minimum(40), {"do": "undo"}, on("available")]
    assert run(commands)[-1] == {"ok": True, "available": 150}


@kept.case("rename", "set_minimum")
def the_minimum_moves_with_the_name(run):
    commands = RICH + [minimum(40), on("rename", name="anna"), on("available", "anna"), on("open"), on("available")]
    answers = run(commands)
    assert [answers[5], answers[7]] == [{"ok": True, "available": 60}, {"ok": True, "available": 0}]


@kept.case("interest", "set_minimum")
def interest_ignores_the_minimum(run):
    commands = RICH + [minimum(100), {"do": "interest", "rate": 1000}, on("available")]
    assert run(commands)[-1] == {"ok": True, "available": 10}


for command in ("open", "deposit"):
    kept.exempt_command(command, "it only brings an account into being or money into it")
for command in ("balance", "history", "audit", "accounts", "total", "payments"):
    kept.exempt_command(command, "it only reads and says nothing about what can be taken out")
for command in ("freeze", "unfreeze", "set_owner", "set_daily_limit", "cancel_payment"):
    kept.exempt_command(command, "it does not decide whether an account has enough money")


def split(amount, *names):
    return {"do": "split", "from": "ann", "to": [{"account": name, "weight": 1} for name in names], "amount": amount}


@kept.case("split", "set_minimum")
def a_split_leaves_the_minimum(run):
    commands = RICH + [minimum(40), split(61, "bob"), split(60, "bob")]
    assert run(commands)[-2:] == [SHORT, {"ok": True, "shares": [60], "left": 0}]


kept.exempt_command("summary", "it only reads and says nothing about what can be taken out")
