"""The lists of accounts, and the sum of all balances."""

from kit import standing, statement

from helpers import split
from helpers import (ANN, BOB, TOTAL, accounts, deposit, row, set_fee, set_limit, transfer, withdraw)

listing = statement("accounts", '`{"do": "accounts"}` answers `{"ok": true, "accounts": [...]}`: one '
                                '`{"account": name, "balance": cents}` and nothing more for every account that is not closed (`closed_not_listed`), `bank` '
                                "(`bank_account`) among them, each with the name it has and its balance, in the order of "
                                "`account_order`. It only reads and can carry `first` (`first`).")


@listing.case()
def lists_every_account_with_its_balance(run):
    given = run([BOB, ANN, deposit(500), withdraw(7, "bob"), set_limit(10, "bob"), withdraw(7, "bob"), accounts()])
    assert given[-1] == {"ok": True, "accounts": [row("bank", 0), row("ann", 500), row("bob", -7)]}


adding = statement("total", '`{"do": "total"}` answers `{"ok": true, "total": cents}`: the sum of the balances of all '
                            "accounts, `bank` included; negative balances count as negative, so the sum can be below 0. "
                            "It only reads.")


@adding.case()
def adds_up_all_balances_including_bank(run):
    given = run([TOTAL, ANN, BOB, deposit(500), deposit(20, "bank"), set_fee(1000, "transfer"), transfer(100), TOTAL])
    assert [given[0], given[-1]] == [{"ok": True, "total": 0}, {"ok": True, "total": 520}]


@adding.case()
def total_can_be_below_zero(run):
    assert run([withdraw(9, "bank"), TOTAL])[-1] == {"ok": True, "total": -9}


ordered = standing("account_order", "Every list of accounts in any answer begins with `bank` (exactly that name), if it "
                                    "lists it. The other accounts follow, sorted by name without regard to upper and "
                                    "lower case (names compared after Unicode case folding, Python `str.casefold`); names "
                                    "that are then equal are sorted by plain text comparison of the names as they are, by "
                                    "code point (`Ann` before `ann`).")


def listed_names(run, *given):
    opens = [{"do": "open", "account": name} for name in given]
    return [each["account"] for each in run([*opens, accounts()])[-1]["accounts"]]


@ordered.case("accounts", "open")
def case_does_not_count_except_between_equal_names(run):
    assert listed_names(run, "cat", "ann", "Bob", "Ann") == ["bank", "Ann", "ann", "Bob", "cat"]


@ordered.case("accounts", "open")
def case_is_folded_beyond_ascii(run):
    assert listed_names(run, "éb", "Éa", "st", "ß", "sr") == ["bank", "sr", "ß", "st", "Éa", "éb"]


@ordered.case("accounts", "open")
def only_bank_itself_stands_first(run):
    assert listed_names(run, "Bank", "abe") == ["bank", "abe", "Bank"]


for unlisted in ("hold", "release", "capture", "holds", "available"):
    ordered.exempt_command(unlisted, "its answer has no list of accounts")
for unlisted in ("deposit", "withdraw", "balance", "transfer", "history", "freeze", "unfreeze", "set_limit", "set_fee",
                 "audit", "total", "close"):
    ordered.exempt_command(unlisted, "its answer has no list of accounts")


ordered.exempt_command("undo", "its answer has no list of accounts")

ordered.exempt_command("batch", "its `results` are no list of accounts; lists in them are sorted as alone (`in_batch`)")


ordered.exempt_command("interest", "its answer has no list of accounts; the order of its entries is under `interest`")


ordered.exempt_command("next_day", "its answer has no list of accounts")
ordered.exempt_command("set_daily_limit", "its answer has no list of accounts")
for other in ("schedule", "cancel_payment"):
    ordered.exempt_command(other, "its answer has no list of accounts")
ordered.exempt_command("payments", "its list holds payments, which are ordered by number (`highest_number_first`)")


ordered.exempt_command("rename", "its answer has no list of accounts")

ordered.exempt_command("set_owner", "its answer has no list of accounts")


ordered.exempt_command("set_minimum", "its answer has no list of accounts")


ordered.exempt_command("split", "it answers with no list of accounts; `shares` has the order of `to`")


from helpers import summary


@ordered.case("summary")
def summary_lists_accounts_in_order(run):
    opens = [{"do": "open", "account": name} for name in ("cat", "ann", "Bob", "Ann")]
    given = run([*opens, summary()])
    assert [each["account"] for each in given[-1]["accounts"]] == ["bank", "Ann", "ann", "Bob", "cat"]
