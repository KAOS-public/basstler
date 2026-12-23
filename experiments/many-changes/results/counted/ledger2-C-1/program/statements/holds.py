from kit import standing, statement

DONE = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def hold(amount, account="ann"):
    return on("hold", account, amount=amount)


def release(number):
    return {"do": "release", "hold": number}


def capture(number):
    return {"do": "capture", "hold": number}


def held(number):
    return {"ok": True, "hold": number}


def listed(*pairs):
    return {"ok": True, "holds": [{"hold": number, "amount": amount} for number, amount in pairs]}


def available(cents):
    return {"ok": True, "available": cents}


RICH = [on("open"), on("deposit", amount=100)]

holding = statement(
    "hold",
    '`{"do": "hold", "account": name, "amount": n}` sets n cents of the account aside and answers with `hold`, the '
    "number of this hold: 1, 2, 3, ... over all accounts; only accepted holds use up a number, and a number is never "
    "used again, unless `undo` takes back the hold that got it (see `undo`). It takes no money out: balance, history and `total` stay as they are, and there is no fee. Holding more "
    "than is available (see `available`) is refused with `insufficient`; exactly that much is accepted. A frozen "
    "account can hold, as its balance does not change. A hold lasts until `release` or `capture` ends it.",
)


@holding.case()
def holds_are_numbered_over_all_accounts(run):
    commands = RICH + [on("open", "bob"), on("deposit", "bob", amount=5), hold(101), hold(60), hold(5, "bob")]
    commands += [release(2), hold(40), hold(1), on("balance"), on("history"), {"do": "total"}]
    answers = run(commands)
    assert answers[4:11] == [
        refused("insufficient"), held(1), held(2), DONE, held(3), refused("insufficient"), {"ok": True, "balance": 100},
    ]
    assert len(answers[11]["entries"]) == 1
    assert answers[12] == {"ok": True, "total": 105}


releasing = statement(
    "release",
    '`{"do": "release", "hold": number}` ends the hold, so that its money can be used again, and answers '
    '`{"ok": true}` with no further fields. It changes no balance, so it works also for a frozen account.',
)


@releasing.case()
def released_money_can_be_used_again(run):
    commands = RICH + [hold(100), on("withdraw", amount=1), on("freeze"), release(1), on("unfreeze"), on("withdraw", amount=100)]
    assert run(commands)[3:] == [refused("insufficient"), DONE, DONE, DONE, {"ok": True, "balance": 0, "left": 0}]


capturing = statement(
    "capture",
    '`{"do": "capture", "hold": number}` ends the hold and takes its amount out of its account. There is no fee. It '
    "answers with `left` (see `left-after-taking-out`) and no other fields. The history entry has the kind `capture`. "
    "The held money is there to take, so it is never refused with `insufficient`; for a frozen account it is refused "
    "with `frozen`, and the hold stays.",
)


@capturing.case()
def takes_the_held_money_without_a_fee(run):
    commands = RICH + [{"do": "set_fee", "kind": "withdraw", "rate": 10000}, hold(30), hold(70), capture(1)]
    commands += [on("balance"), on("balance", "bank"), on("history"), on("holds")]
    answers = run(commands)
    assert answers[5:8] == [{"ok": True, "left": 0}, {"ok": True, "balance": 70}, {"ok": True, "balance": 0}]
    assert answers[8]["entries"][-1] == {"number": 2, "kind": "capture", "amount": -30, "balance": 70, "day": 1}
    assert answers[9] == listed((2, 70))


unknown = statement(
    "unknown-hold",
    "The field `hold` of `release` and `capture` must be the JSON integer of a hold that has not ended. Anything else (a "
    "number never given out, a released or captured hold, `true`, 1.0, text, `null`, a list, an object) is refused with "
    "`unknown_hold` (its place is in `error-order`).",
)


@unknown.case()
def ended_and_made_up_holds_are_unknown(run):
    bad = [0, 3, -1, True, 1.0, "1", None, [1], {}]
    commands = RICH + [hold(1), hold(1)]
    commands += [do(number) for number in bad for do in (release, capture)]
    commands += [release(1), release(1), capture(1), capture(2), capture(2), release(2)]
    answers = run(commands)
    gone = refused("unknown_hold")
    assert answers[4:-6] == [gone] * (2 * len(bad))
    assert answers[-6:] == [DONE, gone, gone, {"ok": True, "left": 99}, gone, gone]


listing = statement(
    "holds",
    '`{"do": "holds", "account": name}` answers with `holds`, the list of the holds of that account that have not ended, '
    'each an object with exactly `hold` (its number) and `amount`, such as `{"hold": 1, "amount": 100}`, highest number '
    "first (see `highest-number-first`). It only reads, and `first` works for it (see `first-entries`).",
)


@listing.case()
def lists_the_live_holds_of_one_account(run):
    commands = RICH + [on("open", "bob"), on("deposit", "bob", amount=9), on("holds"), hold(1), hold(2, "bob"), hold(3)]
    commands += [hold(4), release(3), on("holds"), on("holds", "bob")]
    answers = run(commands)
    assert answers[4] == listed()
    assert answers[-2:] == [listed((4, 4), (1, 1)), listed((2, 2))]


free = statement(
    "available",
    '`{"do": "available", "account": name}` answers with `available`, the amount in cents that can still be taken out: '
    "the balance plus the credit limit minus all holds of the account; with a minimum above 0, the balance minus all holds minus the minimum (see `minimum-is-kept`). Fees do not matter for it. It is `null` for "
    "`bank` (see `bank-available-is-null`). It only reads.",
)


@free.case()
def counts_balance_limit_and_holds(run):
    commands = [on("open"), on("available"), on("deposit", amount=100), on("set_limit", limit=50), hold(120)]
    commands += [on("available"), {"do": "set_fee", "kind": "withdraw", "rate": 100}, on("available")]
    answers = run(commands)
    assert [answers[1], answers[5], answers[7]] == [available(0), available(30), available(30)]


gone = standing(
    "money-on-hold-is-gone",
    "Money on hold cannot be used for anything else: wherever the program decides whether an account has enough money "
    "(or how far its limit may be lowered), also in commands added later, the holds of the account count as already "
    "gone. An account with a hold cannot be closed (`not_empty`). Design: `Bank._available` subtracts the holds, so a "
    "command decides with `_require_available` or `_take_out`.",
)


@gone.case("withdraw", "transfer", "hold")
def held_money_cannot_be_spent(run):
    move = {"do": "transfer", "from": "ann", "to": "bob", "amount": 41}
    commands = RICH + [on("open", "bob"), hold(60), on("withdraw", amount=41), move, hold(41), on("withdraw", amount=40)]
    assert run(commands)[4:] == [refused("insufficient")] * 3 + [{"ok": True, "balance": 60, "left": 0}]


@gone.case("set_limit")
def a_limit_cannot_be_lowered_into_held_money(run):
    commands = [on("open"), on("set_limit", limit=10), hold(8), on("set_limit", limit=7), on("set_limit", limit=8)]
    assert run(commands)[3:] == [refused("insufficient"), {"ok": True, "before": 10}]


@gone.case("close", "release")
def an_account_with_a_hold_is_not_closed(run):
    commands = [on("open"), on("set_limit", limit=1), hold(1), on("close"), release(1), on("close")]
    assert run(commands)[3:] == [refused("not_empty"), DONE, DONE]


@gone.case("available", "capture", "deposit")
def held_money_is_not_available_and_is_taken_only_once(run):
    commands = RICH + [hold(30), hold(20), on("deposit", amount=1), on("available"), capture(1), on("available")]
    assert run(commands)[5:] == [available(51), {"ok": True, "left": 51}, available(51)]


for command in ("open", "balance", "history", "freeze", "unfreeze", "audit", "accounts", "total", "holds"):
    gone.exempt_command(command, "it does not decide whether an account has enough money")
gone.exempt_command("set_fee", "it decides nothing about any account")


gone.exempt_command("undo", "it does not decide whether an account has enough money: it restores an earlier state")


@gone.case("batch", "hold", "withdraw")
def money_held_in_a_batch_is_gone_for_its_later_commands(run):
    batch = {"do": "batch", "commands": [hold(60), on("withdraw", amount=41)]}
    assert run(RICH + [batch])[-1] == {"ok": False, "error": "insufficient", "at": 1}


gone.exempt_command("interest", "it does not decide whether an account has enough money: `bank` is never short")


gone.exempt_command("set_daily_limit", "it does not decide whether an account has enough money")


def plan(amount, source="ann", target="bob", day=2):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": day}


def cancel(number):
    return {"do": "cancel_payment", "payment": number}


@gone.case("schedule", "next_day", "hold")
def a_planned_payment_cannot_spend_held_money(run):
    commands = RICH + [on("open", "bob"), plan(41), hold(60), {"do": "next_day"}]
    assert run(commands)[-1] == {"ok": True, "day": 2, "failed": [{"payment": 1, "error": "insufficient"}]}


for command in ("cancel_payment", "payments"):
    gone.exempt_command(command, "it does not decide whether an account has enough money")


def rename(name="anna", account="ann"):
    return {"do": "rename", "account": account, "name": name}


@gone.case("rename", "withdraw", "close")
def held_money_stays_gone_after_renaming(run):
    commands = RICH + [hold(60), rename(), on("withdraw", "anna", amount=41), on("close", "anna")]
    assert run(commands)[3:] == [DONE, refused("insufficient"), refused("not_empty")]


gone.exempt_command("set_owner", "it does not decide whether an account has enough money")


def minimum(amount, account="ann", **more):
    return {"do": "set_minimum", "account": account, "amount": amount, **more}


@gone.case("set_minimum")
def held_money_does_not_count_for_a_minimum(run):
    assert run(RICH + [hold(60), minimum(41), minimum(40)])[-2:] == [refused("insufficient"), {"ok": True, "before": 0}]


def split(amount, *parts, source="ann", **more):
    to = [{"account": name, "weight": weight} for name, weight in parts]
    return {"do": "split", "from": source, "to": to, "amount": amount, **more}


@gone.case("split", "hold")
def a_split_cannot_spend_held_money(run):
    commands = RICH + [on("open", "bob"), hold(60), split(41, ("bob", 1)), split(40, ("bob", 1))]
    assert run(commands)[-2:] == [refused("insufficient"), {"ok": True, "shares": [40], "left": 0}]


gone.exempt_command("summary", "it does not decide whether an account has enough money")
