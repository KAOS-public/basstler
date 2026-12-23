from kit import standing, statement

ACCOUNTS = {"do": "accounts"}
TOTAL = {"do": "total"}


def opened(account):
    return {"do": "open", "account": account}


def money(do, amount, account):
    return {"do": do, "account": account, "amount": amount}


def row(account, balance):
    return {"account": account, "balance": balance}


listing_accounts = statement(
    "listing_accounts",
    "`accounts`, which needs no field besides `do`, answers `accounts`: a list with one object for every account, each "
    "with exactly `account` (the name) and `balance` (in whole cents). This includes `bank`, frozen accounts and "
    "accounts with a balance of 0 or below, but no closed account (see `closed_unlisted`).",
)


@listing_accounts.case()
def a_new_start_lists_the_bank(run):
    assert run([ACCOUNTS]) == [{"ok": True, "accounts": [row("bank", 0)]}]


@listing_accounts.case()
def every_account_is_listed_with_its_balance(run):
    commands = [opened("ann"), opened("bob"), opened("cid"), money("deposit", 500, "ann"),
                money("withdraw", 7, "bank"), {"do": "freeze", "account": "bob"}, ACCOUNTS]
    assert run(commands)[-1]["accounts"] == [row("ann", 500), row("bank", -7), row("bob", 0), row("cid", 0)]


totalling = statement(
    "totalling",
    "`total`, which needs no field besides `do`, answers `total`: the sum of the balances of all accounts, `bank` and "
    "frozen accounts included. Negative balances lower it, so it can be below zero.",
)


@totalling.case()
def all_balances_are_added_up(run):
    big = 10**30 + 1
    commands = [TOTAL, opened("ann"), money("deposit", big, "ann"), money("withdraw", 7, "bank"),
                {"do": "freeze", "account": "ann"}, TOTAL, money("withdraw", big, "bank"), TOTAL]
    answers = run(commands)
    assert [answers[i] for i in (0, 5, 7)] == [{"ok": True, "total": t} for t in (0, big - 7, -7)]


accounts_sorted = standing(
    "accounts_sorted",
    "Every list of accounts in any answer is sorted by name without regard to upper and lower case: names are compared "
    "by the code points of their Unicode case folding (Python `str.casefold`, so `_` comes before every letter and `ß` "
    "counts as `ss`). Names that are then equal are sorted by the code points of the names as they are (`Ann` before "
    "`ann`). All such lists take their order from `bank.name_order`.",
)


@accounts_sorted.case("accounts")
def case_counts_only_between_otherwise_equal_names(run):
    names = ["st", "bob", "ann", "Zed", "Bob", "ß", "_x", "Ann"]
    answer = run([*map(opened, names), ACCOUNTS])[-1]
    assert [a["account"] for a in answer["accounts"]] == ["_x", "Ann", "ann", "bank", "Bob", "bob", "ß", "st", "Zed"]


for command in ("open", "deposit", "withdraw", "transfer", "balance", "history", "freeze", "unfreeze", "set_limit",
                "set_fee", "audit", "total", "close"):
    accounts_sorted.exempt_command(command, "its answer has no list of accounts")

for command in ("hold", "release", "capture", "available"):
    accounts_sorted.exempt_command(command, "its answer has no list of accounts")

accounts_sorted.exempt_command("undo", "its answer has no list of accounts")


@accounts_sorted.case("batch")
def lists_inside_a_batch_are_sorted(run):
    batch = {"do": "batch", "commands": [opened("cid"), opened("Ann"), ACCOUNTS]}
    assert [a["account"] for a in run([batch])[0]["results"][-1]["accounts"]] == ["Ann", "bank", "cid"]

accounts_sorted.exempt_command("interest", "its answer has no list of accounts")
