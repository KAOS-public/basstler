from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
BALANCE = {"do": "balance", "account": "ann"}


def money(do, amount, account="ann"):
    return {"do": do, "account": account, "amount": amount}


def refused(error):
    return {"ok": False, "error": error}


def transfer(amount, source="ann", target="bob"):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


OPEN_BOB = {"do": "open", "account": "bob"}
BALANCE_BOB = {"do": "balance", "account": "bob"}


def history(account):
    return {"do": "history", "account": account}


opening = statement(
    "opening",
    "`open` with `account` opens an account of that name with balance 0 and names no answer fields. A name in use is "
    "refused with `exists`. Names are case-sensitive.",
)


@opening.case()
def opens_once_with_nothing(run):
    assert run([OPEN, BALANCE, OPEN, {"do": "open", "account": "Ann"}]) == [
        {"ok": True}, {"ok": True, "balance": 0}, refused("exists"), {"ok": True}]


depositing = statement(
    "depositing", "`deposit` with `account` and `amount` adds the amount and answers `balance`, the new balance.")


@depositing.case()
def deposits_add_up(run):
    assert [a.get("balance") for a in run([OPEN, money("deposit", 500), money("deposit", 1)])[1:]] == [500, 501]


withdrawing = statement(
    "withdrawing",
    "`withdraw` with `account` and `amount` takes the amount and answers `balance`, the new balance. Taking more than "
    "the balance plus the account's credit limit minus its holds is refused with `insufficient`; taking exactly that much is accepted. "
    "What is taken is the amount and the fee together (see `fee_charged`).",
)


@withdrawing.case()
def takes_up_to_the_balance(run):
    answers = run([OPEN, money("deposit", 500), money("withdraw", 200), money("withdraw", 301), money("withdraw", 300)])
    assert answers[2:] == [{"ok": True, "balance": 300}, refused("insufficient"), {"ok": True, "balance": 0}]


asking = statement("asking", "`balance` with `account` answers `balance`, the account's balance in whole cents.")


@asking.case()
def each_account_has_its_own_balance(run):
    commands = [OPEN, {"do": "open", "account": "bob"}, money("deposit", 7), BALANCE, {"do": "balance", "account": "bob"}]
    assert [a["balance"] for a in run(commands)[3:]] == [7, 0]


transferring = statement(
    "transferring",
    "`transfer` with `from`, `to` and `amount` takes the amount from the account named `from` and adds it to the account "
    "named `to`; it names no answer fields. Taking more than the balance plus the credit limit minus the holds of `from` is refused "
    "with `insufficient`; taking exactly that much is accepted. What is taken is the amount and the fee together "
    "(see `fee_charged`).",
)


@transferring.case()
def moves_up_to_the_balance(run):
    commands = [OPEN, OPEN_BOB, money("deposit", 500), transfer(200), transfer(301), transfer(300), BALANCE, BALANCE_BOB]
    assert run(commands)[3:] == [
        {"ok": True}, refused("insufficient"), {"ok": True}, {"ok": True, "balance": 0}, {"ok": True, "balance": 500}]


same_account = statement(
    "same_account",
    "A `transfer` whose `from` and `to` are the same name is refused with `same_account`. Names that differ only in case "
    "are different accounts.",
)


@same_account.case()
def moving_to_itself_is_refused(run):
    commands = [OPEN, {"do": "open", "account": "Ann"}, money("deposit", 5), transfer(5, "ann", "ann"), BALANCE,
                transfer(5, "ann", "Ann")]
    assert run(commands)[3:] == [refused("same_account"), {"ok": True, "balance": 5}, {"ok": True}]


amounts = standing(
    "amounts",
    "An `amount` must be a JSON integer of at least 1 (for `set_fee`: at least 0), otherwise `bad_amount`. `true`, "
    "`false`, `null`, text and numbers "
    "written with a fraction or exponent (also `5.0`) are refused. There is no upper limit.",
)


@amounts.case("deposit", "withdraw")
def only_positive_integers(run):
    bad = [0, -1, 1.5, 5.0, True, False, None, "5"]
    commands = [money(do, amount) for do in ("deposit", "withdraw") for amount in bad]
    assert run([OPEN, *commands])[1:] == [refused("bad_amount")] * len(commands)


@amounts.case("deposit", "withdraw")
def large_amounts_stay_exact(run):
    big = 10**30 + 1
    answers = run([OPEN, money("deposit", big), money("withdraw", 1)])
    assert [a["balance"] for a in answers[1:]] == [big, big - 1]


@amounts.case("transfer")
def transfers_take_only_positive_integers(run):
    commands = [transfer(amount) for amount in (0, -1, 1.5, 5.0, True, False, None, "5")]
    assert run([OPEN, OPEN_BOB, *commands])[2:] == [refused("bad_amount")] * len(commands)


@amounts.case("transfer")
def large_transfers_stay_exact(run):
    big = 10**30 + 1
    answers = run([OPEN, OPEN_BOB, money("deposit", big), transfer(big - 1), BALANCE, BALANCE_BOB])
    assert [a["balance"] for a in answers[4:]] == [1, big - 1]


amounts.exempt_command("open", "it takes no amount")
amounts.exempt_command("balance", "it takes no amount")


known_account = standing(
    "known_account", "A command on an account that does not exist is refused with `unknown_account`; it does not create it.")


@known_account.case("deposit", "withdraw", "balance")
def missing_accounts_are_refused(run):
    commands = [money("deposit", 5), money("withdraw", 5), BALANCE]
    assert run(commands) == [refused("unknown_account")] * 3


@known_account.case("transfer")
def both_ends_of_a_transfer_must_exist(run):
    commands = [OPEN, money("deposit", 5), transfer(5), transfer(5, "bob", "ann"), BALANCE_BOB, BALANCE]
    assert run(commands)[2:] == [refused("unknown_account")] * 3 + [{"ok": True, "balance": 5}]


@known_account.case("history")
def history_of_a_missing_account_is_refused(run):
    assert run([history("ann"), BALANCE]) == [refused("unknown_account")] * 2


@known_account.case("freeze", "unfreeze")
def a_missing_account_cannot_be_frozen_or_unfrozen(run):
    commands = [{"do": "freeze", "account": "ann"}, {"do": "unfreeze", "account": "ann"}, BALANCE]
    assert run(commands) == [refused("unknown_account")] * 3


known_account.exempt_command("open", "it is the command that creates an account")


within_limit = standing(
    "within_limit",
    "Except for the account `bank`, which has no lower bound, no balance ever goes below minus the account's credit limit; with the limit 0, which every account has until "
    "`set_limit` changes it, none goes below zero.",
)


@within_limit.case("withdraw")
def overdrawing_is_refused(run):
    assert run([OPEN, money("withdraw", 1), BALANCE])[1:] == [refused("insufficient"), {"ok": True, "balance": 0}]


@within_limit.case("transfer")
def overdrawing_by_transfer_is_refused(run):
    answers = run([OPEN, OPEN_BOB, transfer(1), BALANCE, BALANCE_BOB])
    assert answers[2:] == [refused("insufficient")] + [{"ok": True, "balance": 0}] * 2


within_limit.exempt_command("open", "it starts at 0")
within_limit.exempt_command("deposit", "it only adds a positive amount")
within_limit.exempt_command("balance", "it only reads")


refusal_changes_nothing = standing("refusal_changes_nothing", "A refused command changes nothing at all: no account, no history and not the next entry number.")


@refusal_changes_nothing.case("open", "deposit", "withdraw")
def balance_survives_refusals(run):
    commands = [OPEN, money("deposit", 50), OPEN, money("deposit", -5), money("withdraw", 51), money("withdraw", True), BALANCE]
    assert run(commands)[-1] == {"ok": True, "balance": 50}


@refusal_changes_nothing.case("transfer")
def balances_survive_refused_transfers(run):
    commands = [OPEN, OPEN_BOB, money("deposit", 50), transfer(51), transfer(0), transfer(5, "ann", "ann"),
                transfer(5, "ann", "eve"), transfer(5, "eve", "ann"), BALANCE, BALANCE_BOB]
    assert [a["balance"] for a in run(commands)[-2:]] == [50, 0]


@refusal_changes_nothing.case("open", "deposit", "withdraw", "transfer")
def history_and_numbers_survive_refusals(run):
    commands = [OPEN, OPEN_BOB, money("deposit", 50), OPEN, money("deposit", 0), money("withdraw", 51), transfer(51),
                transfer(5, "ann", "ann"), transfer(5, "ann", "eve"), money("deposit", 1, "bob"), history("ann"), history("bob")]
    assert [a["entries"] for a in run(commands)[-2:]] == [
        [{"number": 1, "kind": "deposit", "amount": 50, "balance": 50}],
        [{"number": 2, "kind": "deposit", "amount": 1, "balance": 1}]]


@refusal_changes_nothing.case("freeze", "unfreeze")
def a_refused_freeze_leaves_no_mark(run):
    commands = [{"do": "freeze", "account": "ann"}, {"do": "unfreeze", "account": "ann"}, OPEN, money("deposit", 5)]
    assert run(commands)[-2:] == [{"ok": True}, {"ok": True, "balance": 5}]


refusal_changes_nothing.exempt_command("balance", "it only reads")
refusal_changes_nothing.exempt_command("history", "it only reads")
amounts.exempt_command("history", "it takes no amount")
within_limit.exempt_command("history", "it only reads")
amounts.exempt_command("freeze", "it takes no amount")
amounts.exempt_command("unfreeze", "it takes no amount")
within_limit.exempt_command("freeze", "it changes no balance")
within_limit.exempt_command("unfreeze", "it changes no balance")


def set_limit(limit):
    return {"do": "set_limit", "account": "ann", "limit": limit}


@known_account.case("set_limit")
def a_missing_account_gets_no_limit(run):
    assert run([set_limit(5), BALANCE]) == [refused("unknown_account")] * 2


@within_limit.case("set_limit")
def no_limit_leaves_a_balance_beyond_it(run):
    commands = [OPEN, set_limit(10), money("withdraw", 10), set_limit(9), money("withdraw", 1), BALANCE]
    assert run(commands)[3:] == [refused("insufficient"), refused("insufficient"), {"ok": True, "balance": -10}]


@refusal_changes_nothing.case("set_limit")
def a_refused_limit_keeps_the_old_one(run):
    commands = [OPEN, set_limit(10), money("withdraw", 5), set_limit(-1), set_limit(4), money("withdraw", 5),
                {"do": "history", "account": "ann"}]
    answers = run(commands)
    assert answers[-2] == {"ok": True, "balance": -10}
    assert [e["number"] for e in answers[-1]["entries"]] == [1, 2]


amounts.exempt_command("set_limit", "it takes a `limit`, not an amount; see limit_values")
amounts.exempt_command("audit", "it takes no amount")
known_account.exempt_command("audit", "it names no account")
within_limit.exempt_command("audit", "it only reads")
refusal_changes_nothing.exempt_command("audit", "it only reads")


def set_fee(amount, kind="withdraw"):
    return {"do": "set_fee", "kind": kind, "amount": amount}


@amounts.case("set_fee")
def fees_take_only_integers_from_zero(run):
    bad = [-1, 1.5, 0.0, 5.0, True, False, None, "5"]
    assert run([set_fee(0), *map(set_fee, bad)]) == [{"ok": True}] + [refused("bad_amount")] * len(bad)


@amounts.case("set_fee")
def large_fees_stay_exact(run):
    big = 10**30 + 1
    answers = run([OPEN, money("deposit", big + 1), set_fee(big), money("withdraw", 1)])
    assert answers[-1] == {"ok": True, "balance": 0}


@within_limit.case("set_fee")
def a_fee_cannot_overdraw(run):
    commands = [OPEN, money("deposit", 10), set_fee(5), money("withdraw", 6), BALANCE]
    assert run(commands)[3:] == [refused("insufficient"), {"ok": True, "balance": 10}]


@refusal_changes_nothing.case("set_fee")
def a_refused_fee_keeps_the_old_one(run):
    commands = [OPEN, money("deposit", 10), set_fee(3), set_fee(-1), set_fee(1, "deposit"), money("withdraw", 1),
                history("ann")]
    answers = run(commands)
    assert answers[-2] == {"ok": True, "balance": 6}
    assert [e["number"] for e in answers[-1]["entries"]] == [1, 2, 3]


known_account.exempt_command("set_fee", "it names no account")


for command in ("accounts", "total"):
    amounts.exempt_command(command, "it takes no amount")
    known_account.exempt_command(command, "it names no account")
    within_limit.exempt_command(command, "it only reads")
    refusal_changes_nothing.exempt_command(command, "it only reads and is never refused")


CLOSE = {"do": "close", "account": "ann"}


@known_account.case("close")
def a_missing_account_cannot_be_closed(run):
    assert run([CLOSE, BALANCE]) == [refused("unknown_account")] * 2


@refusal_changes_nothing.case("close")
def a_refused_close_leaves_the_account_open(run):
    commands = [OPEN, money("deposit", 5), CLOSE, money("deposit", 1), {"do": "accounts"}]
    answers = run(commands)
    assert answers[-2] == {"ok": True, "balance": 6}
    assert [a["account"] for a in answers[-1]["accounts"]] == ["ann", "bank"]


amounts.exempt_command("close", "it takes no amount")
within_limit.exempt_command("close", "it changes no balance")


def hold(amount, account="ann"):
    return {"do": "hold", "account": account, "amount": amount}


RELEASE = {"do": "release", "hold": 1}
CAPTURE = {"do": "capture", "hold": 1}


def available(account="ann"):
    return {"do": "available", "account": account}


@amounts.case("hold")
def holds_take_only_positive_integers(run):
    bad = [0, -1, 1.5, 5.0, True, False, None, "5"]
    assert run([OPEN, *map(hold, bad)])[1:] == [refused("bad_amount")] * len(bad)


@amounts.case("hold")
def large_holds_stay_exact(run):
    big = 10**30 + 1
    commands = [OPEN, money("deposit", big), hold(big - 1), available()]
    assert run(commands)[-1] == {"ok": True, "available": 1}


@known_account.case("hold", "available")
def a_missing_account_has_no_holds_and_nothing_available(run):
    assert run([hold(5), available(), BALANCE]) == [refused("unknown_account")] * 3


@within_limit.case("hold", "capture")
def holding_and_capturing_cannot_overdraw(run):
    commands = [OPEN, money("deposit", 5), hold(6), hold(5), CAPTURE, CAPTURE, BALANCE]
    assert run(commands)[2:] == [refused("insufficient"), {"ok": True, "hold": 1}, {"ok": True},
                                 refused("unknown_hold"), {"ok": True, "balance": 0}]


@refusal_changes_nothing.case("hold", "release", "capture")
def refused_holds_leave_no_mark(run):
    commands = [OPEN, money("deposit", 10), hold(11), hold(0), hold(4), {"do": "freeze", "account": "ann"}, CAPTURE,
                available(), {"do": "unfreeze", "account": "ann"}, {"do": "release", "hold": 2}, CAPTURE, BALANCE]
    answers = run(commands)
    assert answers[4] == {"ok": True, "hold": 1}
    assert answers[6:8] == [refused("frozen"), {"ok": True, "available": 6}]
    assert answers[-3:] == [refused("unknown_hold"), {"ok": True}, {"ok": True, "balance": 6}]


for command in ("release", "capture"):
    amounts.exempt_command(command, "it takes no amount")
    known_account.exempt_command(command, "it names a hold, not an account; see unknown_hold")
amounts.exempt_command("available", "it takes no amount")
within_limit.exempt_command("release", "it changes no balance")
within_limit.exempt_command("available", "it only reads")
refusal_changes_nothing.exempt_command("available", "it only reads")

amounts.exempt_command("undo", "it takes no amount")
known_account.exempt_command("undo", "it names no account")
within_limit.exempt_command("undo", "it only restores an earlier state, which was within the limits")


@refusal_changes_nothing.case("undo")
def a_refused_undo_changes_nothing(run):
    undo = {"do": "undo"}
    assert run([undo, OPEN, money("deposit", 5), history("ann")])[1:] == [
        {"ok": True}, {"ok": True, "balance": 5},
        {"ok": True, "entries": [{"number": 1, "kind": "deposit", "amount": 5, "balance": 5}]}]


def batch(*commands):
    return {"do": "batch", "commands": list(commands)}


@amounts.case("batch")
def amounts_in_a_batch_are_checked_too(run):
    assert run([OPEN, batch(money("deposit", True))])[-1] == {**refused("bad_amount"), "at": 0}


@known_account.case("batch")
def a_batch_does_not_create_missing_accounts(run):
    assert run([batch(money("deposit", 5)), BALANCE]) == [
        {**refused("unknown_account"), "at": 0}, refused("unknown_account")]


@within_limit.case("batch")
def a_batch_cannot_overdraw_even_for_a_moment(run):
    commands = [OPEN, batch(money("withdraw", 1), money("deposit", 1)), BALANCE]
    assert run(commands)[1:] == [{**refused("insufficient"), "at": 0}, {"ok": True, "balance": 0}]


@refusal_changes_nothing.case("batch")
def a_refused_batch_leaves_no_mark(run):
    commands = [OPEN, batch(money("deposit", 5), OPEN), BALANCE, history("ann")]
    assert run(commands)[2:] == [{"ok": True, "balance": 0}, {"ok": True, "entries": []}]

amounts.exempt_command("interest", "it takes a `rate`, not an amount; see interest")
known_account.exempt_command("interest", "it names no account")


@within_limit.case("interest")
def interest_takes_only_the_bank_below_zero(run):
    commands = [OPEN, money("deposit", 5), {"do": "interest", "rate": 10000},
                {"do": "balance", "account": "bank"}]
    assert run(commands)[-2:] == [{"ok": True, "paid": 5}, {"ok": True, "balance": -5}]


@refusal_changes_nothing.case("interest")
def refused_interest_pays_nobody(run):
    commands = [OPEN, money("deposit", 50), {"do": "freeze", "account": "bank"}, {"do": "interest", "rate": 100},
                BALANCE, history("ann")]
    assert run(commands)[-2:] == [
        {"ok": True, "balance": 50},
        {"ok": True, "entries": [{"number": 1, "kind": "deposit", "amount": 50, "balance": 50}]}]
