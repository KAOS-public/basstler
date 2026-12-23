from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
BOB = {"do": "open", "account": "bob"}
FUND = {"do": "deposit", "account": "ann", "amount": 500}
ACCOUNTS = {"do": "accounts"}
TOTAL = {"do": "total"}


def account(name, balance):
    return {"account": name, "balance": balance}


listing = statement(
    "accounts",
    "`accounts` answers `accounts`, a list with one entry for every account that is not closed (see "
    "`closed_not_listed`), `bank` (see `bank_account`) and frozen accounts included. Each entry has exactly the fields `account`, the name, and `balance`, the balance in whole "
    "cents. The list is sorted as `account_order` says. It needs no other field (for `first` see `first_entries`).",
)


@listing.case()
def every_account_with_its_balance(run):
    got = run([OPEN, BOB, FUND, {"do": "freeze", "account": "ann"},
               {"do": "withdraw", "account": "bank", "amount": 7}, ACCOUNTS])
    assert got[-1] == {"ok": True, "accounts": [account("bank", -7), account("ann", 500), account("bob", 0)]}


total = statement(
    "total",
    "`total` answers `total`, the sum of the balances of all accounts, `bank` and frozen accounts included, in whole "
    "cents; negative balances count as negative, so the sum can be below 0. It needs no other field.",
)


@total.case()
def sum_of_all_balances(run):
    got = run([TOTAL, OPEN, BOB, FUND, {**FUND, "account": "bob", "amount": 20}, {"do": "freeze", "account": "bob"},
               TOTAL, {"do": "withdraw", "account": "bank", "amount": 1000}, TOTAL])
    assert [got[0], got[6], got[8]] == [{"ok": True, "total": value} for value in (0, 520, -480)]


ordered = standing(
    "account_order",
    "In every list of accounts in any answer `bank` stands first, when it is in the list. The others are sorted by name without regard to upper and lower case, that is by the "
    "Unicode case folding of the name (Python `str.casefold`) compared code point by code point; names that are then "
    "equal are sorted by the names as they stand, also code point by code point (`Ann` before `ann`). Design: the "
    "order comes from `Bank.names`.",
)


@ordered.case("accounts")
def accounts_are_sorted_without_regard_to_case(run):
    names = ["carl", "ann", "Bob", "Ann", "\u00c4rna", "\u00e4rna"]
    got = run([*({"do": "open", "account": name} for name in names), ACCOUNTS])
    assert [a["account"] for a in got[-1]["accounts"]] == ["bank", "Ann", "ann", "Bob", "carl", "\u00c4rna", "\u00e4rna"]


@ordered.case("accounts")
def folding_not_only_lowering_decides(run):
    got = run([*({"do": "open", "account": name} for name in ["stz", "st\u00df", "STSS"]), ACCOUNTS])
    assert [a["account"] for a in got[-1]["accounts"]] == ["bank", "STSS", "st\u00df", "stz"]


@ordered.case("accounts")
def only_the_account_bank_itself_stands_first(run):
    got = run([*({"do": "open", "account": name} for name in ["Bank", "abe"]), ACCOUNTS])
    assert [a["account"] for a in got[-1]["accounts"]] == ["bank", "abe", "Bank"]


ordered.exempt_command("audit", "its list holds names of commands, not accounts")
ordered.exempt_command("history", "its list holds the entries of one account, not accounts")
for do in ["open", "deposit", "withdraw", "balance", "transfer", "freeze", "unfreeze", "set_limit", "set_fee", "total"]:
    ordered.exempt_command(do, "it answers no list")
ordered.exempt_command("close", "it answers no list")
for do in ["hold", "release", "capture", "available"]:
    ordered.exempt_command(do, "it answers no list")
for do in ["holds"]:
    ordered.exempt_command(do, "its list holds the holds of one account, not accounts")
ordered.exempt_command("undo", "it answers no list")


@ordered.case("batch", "accounts")
def accounts_in_a_batch_are_sorted(run):
    got = run([{"do": "batch", "commands": [BOB, OPEN, ACCOUNTS]}])
    assert [a["account"] for a in got[0]["results"][-1]["accounts"]] == ["bank", "ann", "bob"]

ordered.exempt_command("interest", "it answers no list; the order of its entries is stated in `interest`")


ordered.exempt_command("next_day", "its list holds refused payments, not accounts")
ordered.exempt_command("set_daily_limit", "it answers no list")


for do in ["schedule", "cancel_payment"]:
    ordered.exempt_command(do, "it answers no list")
ordered.exempt_command("payments", "its list holds payments, not accounts")


ordered.exempt_command("rename", "it answers no list")


@ordered.case("rename", "accounts")
def a_renamed_account_is_sorted_by_its_new_name(run):
    got = run([OPEN, BOB, {"do": "rename", "account": "ann", "name": "cy"}, ACCOUNTS])
    assert [a["account"] for a in got[-1]["accounts"]] == ["bank", "bob", "cy"]


ordered.exempt_command("set_owner", "it answers no list")
ordered.exempt_command("set_minimum", "it answers no list")


ordered.exempt_command("split", "its list holds amounts in the order of `to`, not accounts")


@ordered.case("summary")
def summary_lists_accounts_in_the_usual_order(run):
    got = run([*({"do": "open", "account": name} for name in ["carl", "Bob", "ann"]), {"do": "summary", "day": 1}])
    assert [a["account"] for a in got[-1]["accounts"]] == ["bank", "ann", "Bob", "carl"]
