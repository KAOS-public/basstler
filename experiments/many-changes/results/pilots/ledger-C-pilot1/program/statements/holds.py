from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
OPEN_BOB = {"do": "open", "account": "bob"}
BALANCE = {"do": "balance", "account": "ann"}
OK = {"ok": True}


def money(do, amount, account="ann"):
    return {"do": do, "account": account, "amount": amount}


def hold(amount, account="ann"):
    return money("hold", amount, account)


def release(number):
    return {"do": "release", "hold": number}


def capture(number):
    return {"do": "capture", "hold": number}


def available(account="ann"):
    return {"do": "available", "account": account}


def set_limit(limit):
    return {"do": "set_limit", "account": "ann", "limit": limit}


def transfer(amount, source="ann", target="bob"):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


def refused(error):
    return {"ok": False, "error": error}


def held(number):
    return {"ok": True, "hold": number}


def free(amount):
    return {"ok": True, "available": amount}


def at(amount):
    return {"ok": True, "balance": amount}


holding = statement(
    "holding",
    "`hold` with `account` and `amount` sets the amount aside on the account and answers `hold`, the number of the new "
    "hold: 1, 2, 3, ... over all accounts together, never used again unless `undo` has taken back the `hold` that gave it out; a refused `hold` uses up no number. It is refused "
    "with `insufficient` when the amount is more than the balance plus the credit limit minus the holds the account "
    "already has; exactly that much is accepted. On `bank` every amount is accepted. A hold costs no fee and does not "
    "change the balance. Holds are kept in memory only.",
)


@holding.case()
def numbers_run_over_all_accounts_and_are_not_reused(run):
    commands = [OPEN, OPEN_BOB, money("deposit", 9), money("deposit", 9, "bob"), hold(1), hold(99), hold(1, "bob"),
                release(2), hold(1), BALANCE]
    assert run(commands)[4:] == [held(1), refused("insufficient"), held(2), OK, held(3), at(9)]


@holding.case()
def balance_and_limit_less_the_other_holds_can_be_held(run):
    commands = [OPEN, money("deposit", 10), set_limit(5), hold(10), hold(6), hold(5), hold(1)]
    assert run(commands)[3:] == [held(1), refused("insufficient"), held(2), refused("insufficient")]


@holding.case()
def the_bank_can_hold_any_amount_and_no_fee_is_needed(run):
    fee = {"do": "set_fee", "kind": "withdraw", "amount": 5}
    commands = [OPEN, fee, money("deposit", 3), hold(3), hold(10**30, "bank")]
    assert run(commands)[3:] == [held(1), held(2)]


ending_holds = statement(
    "ending_holds",
    "`release` with `hold` (a hold's number) ends that hold, so that its money can be used again. `capture` with `hold` "
    "ends the hold and takes its amount out of the balance of its account, without a fee, as an entry of the kind "
    "`capture`. Neither names answer fields. A hold is always captured or released as a whole.",
)


@ending_holds.case()
def releasing_frees_the_money(run):
    commands = [OPEN, money("deposit", 10), hold(10), release(1), BALANCE, money("withdraw", 10)]
    assert run(commands)[3:] == [OK, at(10), at(0)]


@ending_holds.case()
def capturing_takes_the_money_without_a_fee(run):
    fees = [{"do": "set_fee", "kind": kind, "amount": 5} for kind in ("withdraw", "transfer")]
    commands = [OPEN, *fees, money("deposit", 10), set_limit(5), hold(12), hold(3), capture(1), BALANCE, available(),
                capture(2), BALANCE, {"do": "balance", "account": "bank"}]
    assert run(commands)[7:] == [OK, at(-2), free(0), OK, at(-5), at(0)]


unknown_hold = statement(
    "unknown_hold",
    "A `release` or `capture` whose `hold` is not the number of a hold that exists and has not ended (by either of the "
    "two) is refused with `unknown_hold`. Only a JSON integer is a number of a hold: `true`, `1.0`, text, `null`, lists "
    "and objects are refused in the same way.",
)


@unknown_hold.case()
def missing_and_ended_holds_are_unknown(run):
    commands = [release(1), capture(1), OPEN, money("deposit", 10), hold(1), hold(1), release(1), capture(2)]
    ended = [do(number) for do in (release, capture) for number in (0, 1, 2, 3)]
    answers = run([*commands, *ended])
    assert answers[:2] == [refused("unknown_hold")] * 2
    assert answers[len(commands):] == [refused("unknown_hold")] * len(ended)


@unknown_hold.case()
def only_integers_number_a_hold(run):
    bad = [True, 1.0, "1", None, [1], {"hold": 1}]
    commands = [OPEN, money("deposit", 10), hold(1), *map(release, bad), *map(capture, bad), release(1)]
    assert run(commands)[3:] == [refused("unknown_hold")] * 2 * len(bad) + [OK]


availability = statement(
    "availability",
    "`available` with `account` answers `available`: the balance plus the credit limit minus all holds of the account, "
    "whether it is frozen or not. This formula is used for `bank` too, although it can always take more, so it can be "
    "below zero there.",
)


@availability.case()
def adds_the_limit_and_takes_off_the_holds_of_this_account(run):
    commands = [OPEN, OPEN_BOB, money("deposit", 10), set_limit(5), hold(4), hold(3), hold(5, "bank"), available(),
                available("bob"), available("bank"), {"do": "freeze", "account": "ann"}, available()]
    answers = run(commands)
    assert answers[7:10] == [free(8), free(0), free(-5)]
    assert answers[-1] == free(8)


held_is_gone = standing(
    "held_is_gone",
    "Money on hold cannot be used for anything else: wherever it is decided whether an account has enough money, also "
    "in every later command, the holds count as already gone. All such decisions are made by `Bank._covers`. An account "
    "with a hold is not empty. The account `bank` always has enough money.",
)


@held_is_gone.case("withdraw", "transfer")
def held_money_cannot_be_taken_or_moved(run):
    commands = [OPEN, OPEN_BOB, money("deposit", 10), hold(4), money("withdraw", 7), transfer(7), money("withdraw", 3),
                transfer(3)]
    assert run(commands)[4:] == [refused("insufficient")] * 2 + [at(7), OK]


@held_is_gone.case("withdraw", "transfer")
def a_fee_cannot_be_paid_from_held_money(run):
    fees = [{"do": "set_fee", "kind": kind, "amount": 2} for kind in ("withdraw", "transfer")]
    commands = [OPEN, OPEN_BOB, *fees, money("deposit", 10), hold(4), money("withdraw", 5), transfer(5),
                money("withdraw", 4)]
    assert run(commands)[-3:] == [refused("insufficient")] * 2 + [at(4)]


@held_is_gone.case("hold", "available")
def held_money_cannot_be_held_again(run):
    commands = [OPEN, money("deposit", 10), hold(6), hold(5), available()]
    assert run(commands)[3:] == [refused("insufficient"), free(4)]


@held_is_gone.case("set_limit")
def a_limit_must_still_cover_the_holds(run):
    commands = [OPEN, set_limit(10), hold(8), set_limit(7), set_limit(8), available()]
    assert run(commands)[3:] == [refused("insufficient"), OK, free(0)]


@held_is_gone.case("close")
def an_account_with_a_hold_cannot_be_closed(run):
    close = {"do": "close", "account": "ann"}
    commands = [OPEN, set_limit(10), hold(1), close, release(1), close]
    assert run(commands)[3:] == [refused("not_empty"), OK, OK]


@held_is_gone.case("capture")
def a_capture_uses_only_its_own_hold(run):
    commands = [OPEN, money("deposit", 10), hold(6), hold(4), capture(1), available(), capture(2), BALANCE]
    assert run(commands)[4:] == [OK, free(0), OK, at(0)]


for command, reason in (("open", "it takes no money"), ("deposit", "it only adds money"),
                        ("release", "it only frees money"), ("balance", "a hold does not change the balance"),
                        ("history", "it only reads"), ("freeze", "it takes no money"),
                        ("unfreeze", "it takes no money"), ("set_fee", "it takes no money"), ("audit", "it only reads"),
                        ("accounts", "a hold does not change a balance"), ("total", "a hold does not change a balance")):
    held_is_gone.exempt_command(command, reason)

held_is_gone.exempt_command("undo", "it takes no money; it only restores an earlier state")


@held_is_gone.case("batch")
def held_money_is_gone_inside_a_batch_too(run):
    batch = {"do": "batch", "commands": [hold(4), money("withdraw", 7)]}
    assert run([OPEN, money("deposit", 10), batch])[-1] == {**refused("insufficient"), "at": 1}

held_is_gone.exempt_command("interest", "it takes money only from `bank`, which always has enough")
