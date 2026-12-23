from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
OPEN_BOB = {"do": "open", "account": "bob"}
CLOSE = {"do": "close", "account": "ann"}
BALANCE = {"do": "balance", "account": "ann"}
HISTORY = {"do": "history", "account": "ann"}
ACCOUNTS = {"do": "accounts"}
OK = {"ok": True}


def money(do, amount, account="ann"):
    return {"do": do, "account": account, "amount": amount}


def transfer(amount, source, target):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


def refused(error):
    return {"ok": False, "error": error}


closing = statement(
    "closing",
    "`close` with `account` closes the account and names no answer fields. It is accepted only when the balance is "
    "exactly 0 and the account has no hold, otherwise (balance above or below 0, or a hold) it is refused with "
    "`not_empty`. The account `bank` cannot be closed, "
    "whatever its balance: `reserved`. A credit limit does not hinder closing, and neither does being frozen, as "
    "closing changes no balance. No command opens a closed account again; only `undo` can take the closing back.",
)


@closing.case()
def only_a_balance_of_zero_can_be_closed(run):
    commands = [OPEN, {"do": "set_limit", "account": "ann", "limit": 10}, money("withdraw", 3), CLOSE,
                money("deposit", 4), CLOSE, money("withdraw", 1), CLOSE]
    answers = run(commands)
    assert [answers[i] for i in (3, 5, 7)] == [refused("not_empty"), refused("not_empty"), OK]


@closing.case()
def the_bank_cannot_be_closed(run):
    close = {"do": "close", "account": "bank"}
    commands = [close, money("withdraw", 1, "bank"), close]
    answers = run(commands)
    assert [answers[0], answers[2]] == [refused("reserved")] * 2


closed_refused = standing(
    "closed_refused",
    "A closed account still answers `balance` (with 0) and `history` (with all its entries). Every other command that "
    "names it, in whatever field, also every later one, is refused with `closed`. Its name stays taken: `open` of it "
    "is refused with `exists`, which comes before `closed` in the order of errors.",
)


@closed_refused.case("balance", "history", "open")
def it_can_still_be_read_and_its_name_is_taken(run):
    commands = [OPEN, money("deposit", 5), money("withdraw", 5), CLOSE, BALANCE, HISTORY, OPEN]
    assert run(commands)[4:] == [
        {"ok": True, "balance": 0},
        {"ok": True, "entries": [{"number": 1, "kind": "deposit", "amount": 5, "balance": 5},
                                 {"number": 2, "kind": "withdraw", "amount": -5, "balance": 0}]},
        refused("exists")]


@closed_refused.case("deposit", "withdraw", "transfer", "set_limit", "freeze", "unfreeze", "close")
def every_other_command_is_refused(run):
    commands = [OPEN, OPEN_BOB, money("deposit", 5, "bob"), CLOSE, money("deposit", 1), money("withdraw", 1),
                transfer(1, "ann", "bob"), transfer(1, "bob", "ann"), {"do": "set_limit", "account": "ann", "limit": 1},
                {"do": "freeze", "account": "ann"}, {"do": "unfreeze", "account": "ann"}, CLOSE,
                {"do": "balance", "account": "bob"}]
    assert run(commands)[4:] == [refused("closed")] * 8 + [{"ok": True, "balance": 5}]


for command in ("set_fee", "audit", "accounts", "total"):
    closed_refused.exempt_command(command, "it names no account")


closed_unlisted = standing(
    "closed_unlisted",
    "A closed account appears in no list of accounts in any answer, also not in lists added later. "
    "(The names in `audit` are command names, not accounts.)",
)


@closed_unlisted.case("accounts")
def a_closed_account_is_not_listed(run):
    assert run([OPEN, OPEN_BOB, CLOSE, ACCOUNTS])[-1]["accounts"] == [
        {"account": "bank", "balance": 0}, {"account": "bob", "balance": 0}]


for command in ("open", "deposit", "withdraw", "transfer", "balance", "history", "freeze", "unfreeze", "set_limit",
                "set_fee", "audit", "total", "close"):
    closed_unlisted.exempt_command(command, "its answer has no list of accounts")


@closed_refused.case("hold", "available")
def nothing_can_be_held_or_available_on_a_closed_account(run):
    commands = [OPEN, CLOSE, money("hold", 1), {"do": "available", "account": "ann"}]
    assert run(commands)[2:] == [refused("closed")] * 2


for command in ("release", "capture"):
    closed_refused.exempt_command(command, "it names a hold, and a closed account has none (see `closing`)")
for command in ("hold", "release", "capture", "available"):
    closed_unlisted.exempt_command(command, "its answer has no list of accounts")

closed_refused.exempt_command("undo", "it names no account")
closed_unlisted.exempt_command("undo", "its answer has no list of accounts")


@closed_refused.case("batch")
def a_batch_cannot_use_a_closed_account(run):
    batch = {"do": "batch", "commands": [BALANCE, money("deposit", 1)]}
    assert run([OPEN, CLOSE, batch])[-1] == {**refused("closed"), "at": 1}


@closed_unlisted.case("batch")
def lists_inside_a_batch_leave_out_closed_accounts(run):
    batch = {"do": "batch", "commands": [CLOSE, ACCOUNTS]}
    assert run([OPEN, batch])[-1]["results"][-1]["accounts"] == [{"account": "bank", "balance": 0}]

closed_refused.exempt_command("interest", "it names no account, and a closed account has balance 0")
closed_unlisted.exempt_command("interest", "its answer has no list of accounts")
