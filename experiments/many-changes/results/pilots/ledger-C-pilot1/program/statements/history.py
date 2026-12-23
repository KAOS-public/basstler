from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
OPEN_BOB = {"do": "open", "account": "bob"}
HISTORY = {"do": "history", "account": "ann"}
HISTORY_BOB = {"do": "history", "account": "bob"}


def money(do, amount, account="ann"):
    return {"do": do, "account": account, "amount": amount}


def transfer(amount, source, target):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


def entry(number, kind, amount, balance):
    return {"number": number, "kind": kind, "amount": amount, "balance": balance}


listing = statement(
    "history",
    "`history` with `account` answers `entries`, the list of that account's entries, oldest first; an account without "
    "entries has an empty list (opening writes none). Each entry has exactly `number`, `kind`, `amount` and `balance`. "
    "`number` counts 1, 2, 3, ... over all accounts together.",
)


@listing.case()
def numbers_run_over_all_accounts(run):
    commands = [OPEN, OPEN_BOB, HISTORY, money("deposit", 500), money("deposit", 7, "bob"), money("withdraw", 200),
                HISTORY, HISTORY_BOB]
    answers = run(commands)
    assert answers[2] == {"ok": True, "entries": []}
    assert answers[-2:] == [
        {"ok": True, "entries": [entry(1, "deposit", 500, 500), entry(3, "withdraw", -200, 300)]},
        {"ok": True, "entries": [entry(2, "deposit", 7, 7)]}]


recorded = standing(
    "recorded",
    "Every change of a balance is recorded as one entry of that account, whatever command caused it, except that `undo` "
    "records nothing: it removes the entries of the command it takes back. `kind` is "
    "the name of the command unless a requirement says otherwise (fees have `fee`), `amount` is the change "
    "(negative when money leaves) and `balance` is the balance after it. A command that changes several balances "
    "writes one entry per account and change: first for the account the money leaves, then for the account or "
    "accounts it reaches. The entries of a fee follow all of these, so one account can get two entries from one "
    "command. A change of zero cents is not recorded. A `batch` records the entries of the commands in it, each as if "
    "that command had been given alone (also its `kind`), in the order of the commands.",
)


@recorded.case("deposit", "withdraw")
def deposits_and_withdrawals_are_recorded(run):
    commands = [OPEN, money("deposit", 500), money("withdraw", 500), HISTORY]
    assert run(commands)[-1]["entries"] == [entry(1, "deposit", 500, 500), entry(2, "withdraw", -500, 0)]


@recorded.case("transfer")
def a_transfer_is_recorded_for_the_source_first(run):
    commands = [OPEN, OPEN_BOB, money("deposit", 50, "bob"), transfer(20, "bob", "ann"), HISTORY, HISTORY_BOB]
    assert [a["entries"] for a in run(commands)[-2:]] == [
        [entry(3, "transfer", 20, 20)],
        [entry(1, "deposit", 50, 50), entry(2, "transfer", -20, 30)]]


recorded.exempt_command("open", "it starts at 0, which is a change of zero cents")
recorded.exempt_command("balance", "it only reads")
recorded.exempt_command("history", "it only reads")
recorded.exempt_command("freeze", "it changes no balance")
recorded.exempt_command("unfreeze", "it changes no balance")
recorded.exempt_command("set_limit", "it changes no balance")
recorded.exempt_command("audit", "it only reads")
recorded.exempt_command("set_fee", "it changes no balance")
recorded.exempt_command("accounts", "it only reads")
recorded.exempt_command("total", "it only reads")
recorded.exempt_command("close", "it changes no balance")


@recorded.case("capture", "hold", "release")
def only_the_capture_of_a_hold_is_recorded(run):
    commands = [OPEN, money("deposit", 10), money("hold", 3), money("hold", 4), {"do": "release", "hold": 1},
                {"do": "capture", "hold": 2}, HISTORY]
    assert run(commands)[-1]["entries"] == [entry(1, "deposit", 10, 10), entry(2, "capture", -4, 6)]


recorded.exempt_command("available", "it only reads")


@recorded.case("undo")
def undo_removes_the_entry_and_writes_none(run):
    commands = [OPEN, money("deposit", 5), money("withdraw", 2), {"do": "undo"}, HISTORY]
    assert run(commands)[-1]["entries"] == [entry(1, "deposit", 5, 5)]


@recorded.case("batch")
def a_batch_records_the_entries_of_its_commands(run):
    fee = {"do": "set_fee", "kind": "withdraw", "amount": 1}
    batch = {"do": "batch", "commands": [money("deposit", 9), fee, money("withdraw", 2)]}
    assert run([OPEN, batch, HISTORY])[-1]["entries"] == [
        entry(1, "deposit", 9, 9), entry(2, "withdraw", -2, 7), entry(3, "fee", -1, 6)]


@recorded.case("interest")
def interest_is_recorded_for_the_bank_first(run):
    commands = [OPEN, money("deposit", 50), {"do": "interest", "rate": 1000}, {"do": "history", "account": "bank"},
                HISTORY]
    assert [a["entries"][-1] for a in run(commands)[-2:]] == [
        entry(2, "interest", -5, -5), entry(3, "interest", 5, 55)]
