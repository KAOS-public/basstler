import sys
from pathlib import Path

from kit import standing, statement

ROOT = Path(__file__).resolve().parents[1]


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def listed(*pairs):
    return {"ok": True, "accounts": [{"account": name, "balance": balance} for name, balance in pairs]}


ACCOUNTS = {"do": "accounts"}
TOTAL = {"do": "total"}

shown = statement(
    "accounts",
    '`{"do": "accounts"}` answers with `accounts`, a list with one object for every account, `bank` included (see '
    '`bank-account`) and frozen ones too, but no closed one (see `closed-accounts-not-listed`). Each object has exactly `account`, the name as kept, and `balance`, its '
    'balance in cents (which may be negative), such as `{"account": "ann", "balance": 500}`. The order is that of '
    "`account-lists-sorted`. It only reads, and `first` works for it (see `first-entries`).",
)


@shown.case()
def lists_all_accounts_with_their_balances(run):
    commands = [ACCOUNTS, on("open", "cat"), on("open"), on("deposit", amount=500), on("set_limit", "cat", limit=9)]
    commands += [on("withdraw", "cat", amount=9), on("freeze"), ACCOUNTS]
    answers = run(commands)
    assert answers[0] == listed(("bank", 0))
    assert answers[-1] == listed(("bank", 0), ("ann", 500), ("cat", -9))


total = statement(
    "total",
    '`{"do": "total"}` answers with `total`, the sum in cents of the balances of all accounts, `bank` included. It '
    "may be negative and is of any size. Credit limits do not count. It only reads.",
)


@total.case()
def sums_all_balances_with_the_bank(run):
    commands = [TOTAL, on("open"), on("open", "bob"), on("deposit", amount=10**30), on("deposit", "bank", amount=7)]
    commands += [on("set_limit", "bob", limit=50), TOTAL, on("withdraw", "bob", amount=50), TOTAL]
    commands += [on("withdraw", "bank", amount=2 * 10**30), TOTAL]
    answers = run(commands)
    assert [answers[i] for i in (0, 6, 8, 10)] == [
        {"ok": True, "total": n} for n in (0, 10**30 + 7, 10**30 - 43, -(10**30) - 43)
    ]


ordered = standing(
    "account-lists-sorted",
    "Every list of accounts in any answer, also in those of commands added later, has the account `bank` (exactly so) "
    "first. The others follow, sorted by name without regard to "
    "upper and lower case (names compared after Unicode case folding, Python's `str.casefold`); names that are then "
    "equal are sorted by plain text comparison, by code point (`Ann` before `ann`).",
)


@ordered.case("accounts")
def sorted_without_case_then_as_plain_text(run):
    names = ["bob", "ann", "Cat", "_x", "Ann", "ANN", "Bank", "an"]
    answers = run([on("open", name) for name in names] + [ACCOUNTS])
    expected = ["bank", "_x", "an", "ANN", "Ann", "ann", "Bank", "bob", "Cat"]
    assert [each["account"] for each in answers[-1]["accounts"]] == expected


@ordered.case("accounts")
def case_is_folded_also_beyond_ascii(run):
    names = ["\u00e9b", "\u00c9a", "st", "\u00df", "sr"]
    answers = run([on("open", name) for name in names] + [ACCOUNTS])
    expected = ["bank", "sr", "\u00df", "st", "\u00c9a", "\u00e9b"]
    assert [each["account"] for each in answers[-1]["accounts"]] == expected


for command in ("open", "deposit", "withdraw", "balance", "transfer", "freeze", "unfreeze", "set_limit", "set_fee", "total"):
    ordered.exempt_command(command, "its answer has no list")
ordered.exempt_command("history", "its list holds entries of one account, not accounts")
ordered.exempt_command("audit", "its list holds names of commands, not accounts")

design = statement(
    "design-one-order-for-accounts",
    "Design: the order of `account-lists-sorted` is the sort key `account_order` in `bank.py`. A command that answers "
    "with a list of accounts sorts by it and writes no order of its own.",
)


@design.case()
def the_sort_key_gives_the_order(run):
    sys.path.insert(0, str(ROOT))
    from bank import account_order

    assert sorted(["b", "a", "bank", "A"], key=account_order) == ["bank", "A", "a", "b"]


ordered.exempt_command("close", "its answer has no list")


for command in ("hold", "release", "capture", "holds", "available"):
    ordered.exempt_command(command, "its answer has no list of accounts")


ordered.exempt_command("undo", "its answer has no list")


@ordered.case("batch", "accounts")
def lists_inside_a_batch_are_sorted(run):
    batch = {"do": "batch", "commands": [on("open", "cat"), on("open"), ACCOUNTS]}
    assert run([batch])[-1]["results"][-1] == listed(("bank", 0), ("ann", 0), ("cat", 0))


ordered.exempt_command("interest", "its answer has no list; its entries are made in this order, see `interest`")


ordered.exempt_command("set_daily_limit", "its answer has no list")
ordered.exempt_command("next_day", "its list holds refused payments, not accounts")


ordered.exempt_command("schedule", "its answer has no list")
ordered.exempt_command("cancel_payment", "its answer has no list")
ordered.exempt_command("payments", "its list holds payments, not accounts; it is ordered by number, see `payments`")


def rename(name="anna", account="ann"):
    return {"do": "rename", "account": account, "name": name}


ordered.exempt_command("rename", "its answer has no list")


ordered.exempt_command("set_owner", "its answer has no list")


ordered.exempt_command("set_minimum", "its answer has no list")


ordered.exempt_command("split", "its list holds amounts, not accounts; it is in the order of `to`")


@ordered.case("summary")
def the_summary_is_sorted(run):
    answers = run([on("open", name) for name in ("bob", "ann", "Ann")] + [{"do": "summary", "day": 1}])
    assert [each["account"] for each in answers[-1]["accounts"]] == ["bank", "Ann", "ann", "bob"]
