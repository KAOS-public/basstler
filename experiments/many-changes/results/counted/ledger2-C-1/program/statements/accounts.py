from kit import standing, statement


def refused(code):
    return {"ok": False, "error": code}


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def fee(kind, rate):
    return {"do": "set_fee", "kind": kind, "rate": rate}


opening = statement(
    "open",
    '`{"do": "open", "account": name}` opens an account with balance 0 under the name (see `given-names`) and answers '
    'with no further fields. A name already in use, compared exactly and with case, is refused with `exists`.',
)


@opening.case()
def opens_empty_and_only_once(run):
    ann = {"do": "open", "account": "ann"}
    answers = run([ann, {"do": "balance", "account": "ann"}, ann, {"do": "open", "account": "Ann"}])
    assert answers == [{"ok": True}, {"ok": True, "balance": 0}, refused("exists"), {"ok": True}]


deposit = statement(
    "deposit",
    '`{"do": "deposit", "account": name, "amount": n}` adds n cents to the account and answers with `balance`, the '
    "new balance.",
)


@deposit.case()
def deposits_add_up(run):
    pay = {"do": "deposit", "account": "ann", "amount": 500}
    assert run([{"do": "open", "account": "ann"}, pay, pay])[1:] == [{"ok": True, "balance": 500}, {"ok": True, "balance": 1000}]


withdraw = statement(
    "withdraw",
    '`{"do": "withdraw", "account": name, "amount": n}` takes n cents from the account and answers with `balance`, '
    "the new balance, and `left` (see `left-after-taking-out`). A balance cannot go further below zero than the limit of the account (see `credit-limit`), which is 0 unless "
    "set, and money on hold cannot be taken (see `money-on-hold-is-gone`): taking more than balance plus limit minus holds (with a minimum above 0: balance minus holds minus minimum, see `minimum-is-kept`) is refused with `insufficient`; taking exactly that much is accepted. A fee "
    "(see `fees`) is taken too and counts towards what is taken; `balance` and `left` are those after the fee. The "
    "account `bank` is never short (see `bank-has-enough-money`).",
)


@withdraw.case()
def takes_down_to_zero_and_no_further(run):
    def take(amount):
        return {"do": "withdraw", "account": "ann", "amount": amount}

    commands = [{"do": "open", "account": "ann"}, {"do": "deposit", "account": "ann", "amount": 500}, take(200), take(301), take(300)]
    assert run(commands)[2:] == [
        {"ok": True, "balance": 300, "left": 300},
        refused("insufficient"),
        {"ok": True, "balance": 0, "left": 0},
    ]


balance = statement("balance", '`{"do": "balance", "account": name}` answers with `balance`, the balance of the account.')


@balance.case()
def answers_the_balance(run):
    commands = [{"do": "open", "account": "ann"}, {"do": "deposit", "account": "ann", "amount": 7}, {"do": "balance", "account": "ann"}]
    assert run(commands)[-1] == {"ok": True, "balance": 7}


def two_accounts(cents):
    """Commands that open ann and bob and put cents on ann."""
    return [{"do": "open", "account": "ann"}, {"do": "open", "account": "bob"}, {"do": "deposit", "account": "ann", "amount": cents}]


def move(amount, source="ann", target="bob"):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


def balances(*names):
    return [{"do": "balance", "account": name} for name in names]


transfer = statement(
    "transfer",
    '`{"do": "transfer", "from": name, "to": name, "amount": n}` takes n cents from the account `from` and adds them '
    "to the account `to`. It answers with `left` (see `left-after-taking-out`) for the account `from`, and no other "
    "fields. Both accounts must exist (see `lookups`). Taking more than the balance of `from` plus its limit (see "
    "`credit-limit`) minus its holds (see `money-on-hold-is-gone`), or with a minimum what `minimum-is-kept` leaves, is refused with `insufficient`; taking exactly that much is accepted. A fee (see `fees`) is taken "
    "from `from` too and counts towards what is taken. The account `bank` is never short (see "
    "`bank-has-enough-money`).",
)


@transfer.case()
def moves_money_down_to_zero_and_no_further(run):
    answers = run(two_accounts(500) + [move(200), move(301), move(300)] + balances("ann", "bob"))
    assert answers[3:] == [
        {"ok": True, "left": 300},
        refused("insufficient"),
        {"ok": True, "left": 0},
        {"ok": True, "balance": 0},
        {"ok": True, "balance": 500},
    ]


same_account = statement(
    "same-account",
    "A `transfer` whose `from` and `to` are the same account is refused with `same_account`, whatever the account holds. "
    "Names are compared exactly, so `ann` and `Ann` are two accounts.",
)


@same_account.case()
def money_does_not_move_within_one_account(run):
    commands = two_accounts(5) + [{"do": "open", "account": "Ann"}, move(5, target="ann"), move(9, target="ann"), move(5, target="Ann")]
    assert run(commands)[4:] == [refused("same_account"), refused("same_account"), {"ok": True, "left": 0}]


left = standing(
    "left-after-taking-out",
    "Every command that takes money out of an account answers, in addition to its other fields, with `left`: how much "
    "money in cents could still be taken out of that account after the command. That is its balance plus any credit, "
    "less any money that rules set aside or keep in it. Fees and limits per day do not matter for `left`. `undo` answers without `left`, also when it lowers a balance (see "
    "`undo`). Credit is the "
    "limit of `credit-limit`. Money on hold is set aside (see `hold`), so `left` is the balance plus that limit minus "
    "all holds of the account; with a minimum above 0 it is the balance minus holds minus minimum (see `minimum-is-kept`). For the "
    "account `bank` it is `null` (see `bank-available-is-null`). `batch` answers without a `left` of its own: each of "
    "its `results` has its own, as it was right after that command. `next_day` answers without `left` too, also when "
    "its planned payments take money out (see `planned-payments-run`).",
)


@left.case("withdraw", "transfer")
def left_is_what_the_paying_account_still_holds(run):
    commands = two_accounts(100) + [
        {"do": "deposit", "account": "bob", "amount": 1000},
        {"do": "withdraw", "account": "ann", "amount": 10},
        move(20),
    ]
    assert run(commands)[-2:] == [{"ok": True, "balance": 90, "left": 90}, {"ok": True, "left": 70}]


for command in ("open", "deposit", "balance", "history", "freeze", "unfreeze", "set_limit", "set_fee"):
    left.exempt_command(command, "it takes no money out of an account")

rounding = standing(
    "rounding",
    "When the program has to work out a part of an amount, it rounds to whole cents against the holder of the account: "
    "what the holder gets is rounded down, what the holder has to pay is rounded up. The one exception are the shares "
    "of a `split`, which together are exactly its amount (see `split`).",
)

for command in ("open", "deposit", "balance", "history", "freeze", "unfreeze", "set_limit", "set_fee"):
    rounding.exempt_command(command, "it works out no part of an amount")

amounts = standing(
    "amounts",
    "All money is in whole cents. An `amount` must be a JSON integer of at least 1, of any size; anything else (0, "
    "negative, a number written with a fraction or exponent such as 5.0 or 1e3, `true`, `false`, `null`, text, a list, "
    "an object) is refused with `bad_amount`. The one exception is the `amount` of `set_daily_limit`, which is a limit and "
    "may also be 0 or `null` (see `set-daily-limit`).",
)


@amounts.case("deposit", "withdraw")
def only_positive_integers_are_amounts(run):
    bad = [0, -5, 1.5, 5.0, True, False, None, "5", [5], {}]
    for do in ("deposit", "withdraw"):
        commands = [{"do": "open", "account": "ann"}] + [{"do": do, "account": "ann", "amount": a} for a in bad]
        assert run(commands)[1:] == [refused("bad_amount")] * len(bad)


@amounts.case("deposit", "withdraw")
def one_cent_and_huge_amounts_are_accepted(run):
    commands = [
        {"do": "open", "account": "ann"},
        {"do": "deposit", "account": "ann", "amount": 10**30},
        {"do": "withdraw", "account": "ann", "amount": 1},
    ]
    assert run(commands)[-1] == {"ok": True, "balance": 10**30 - 1, "left": 10**30 - 1}


@amounts.case("transfer")
def transfer_takes_only_positive_integers(run):
    bad = [0, -5, 1.5, 5.0, True, False, None, "5", [5], {}]
    assert run(two_accounts(10) + [move(a) for a in bad])[3:] == [refused("bad_amount")] * len(bad)


@amounts.case("transfer")
def transfer_moves_one_cent_and_huge_amounts(run):
    assert run(two_accounts(10**30) + [move(1), move(10**30 - 1)])[3:] == [{"ok": True, "left": 10**30 - 1}, {"ok": True, "left": 0}]


amounts.exempt_command("set_limit", "its `limit` is no `amount` and may be 0, see `credit-limit`")
amounts.exempt_command("open", "it takes no amount")
amounts.exempt_command("freeze", "it takes no amount")
amounts.exempt_command("unfreeze", "it takes no amount")
amounts.exempt_command("balance", "it takes no amount")
amounts.exempt_command("history", "it takes no amount; for its `first` see `first-entries`")

given_names = standing(
    "given-names",
    "Wherever a command gives a name to something or someone, blanks (all leading and trailing whitespace) are "
    "dropped from it, and a name that is then empty or longer than 12 characters is refused with `bad_name`. The name "
    "without the blanks is the one kept. Names are text.",
)


@given_names.case("open")
def open_trims_and_limits_the_name(run):
    names = ["  ann \t", "ann", "", "   ", "a" * 13, " " + "b" * 12 + " ", "b" * 12, "mary jo"]
    answers = run([{"do": "open", "account": n} for n in names])
    ok, bad = {"ok": True}, refused("bad_name")
    assert answers == [ok, refused("exists"), bad, bad, bad, ok, refused("exists"), ok]


for command in ("deposit", "withdraw", "balance", "transfer", "history", "freeze", "unfreeze", "set_limit"):
    given_names.exempt_command(command, "it only looks up an account and gives no name")

lookups = standing(
    "lookups",
    "A command that only looks up an account gives no name: the text is compared exactly as written (no blanks are "
    "dropped, no length is checked), and if no account has it the command is refused with `unknown_account`, never "
    "with `bad_name`.",
)


@lookups.case("deposit", "withdraw", "balance")
def any_missing_name_is_unknown(run):
    commands = [{"do": "open", "account": "ann"}]
    for name in ["bob", "", "   ", " ann ", "Ann", "x" * 40]:
        commands += [{"do": do, "account": name, "amount": 1} for do in ("deposit", "withdraw", "balance")]
    assert run(commands)[1:] == [refused("unknown_account")] * 18


@lookups.case("transfer")
def either_side_of_a_transfer_may_be_unknown(run):
    commands = [{"do": "open", "account": "ann"}]
    for name in ["bob", "", "   ", " ann ", "Ann", "x" * 40]:
        commands += [move(1, target=name), move(1, source=name, target="ann"), move(1, source=name, target=name)]
    assert run(commands)[1:] == [refused("unknown_account")] * 18


@lookups.case("history")
def history_of_a_missing_name_is_unknown(run):
    names = ["bob", "", "   ", " ann ", "Ann", "x" * 40]
    commands = [{"do": "open", "account": "ann"}] + [{"do": "history", "account": name} for name in names]
    assert run(commands)[1:] == [refused("unknown_account")] * len(names)


@lookups.case("freeze", "unfreeze")
def freezing_a_missing_name_is_unknown(run):
    names = ["bob", "", "   ", " ann ", "Ann", "x" * 40]
    commands = [{"do": "open", "account": "ann"}]
    commands += [{"do": do, "account": name} for name in names for do in ("freeze", "unfreeze")]
    assert run(commands)[1:] == [refused("unknown_account")] * 12


lookups.exempt_command("open", "it gives a name and looks none up")


@left.case("withdraw", "transfer")
def left_counts_the_credit(run):
    commands = two_accounts(100) + [
        {"do": "set_limit", "account": "ann", "limit": 300},
        {"do": "withdraw", "account": "ann", "amount": 150},
        move(20),
    ]
    assert run(commands)[-2:] == [{"ok": True, "balance": -50, "left": 250}, {"ok": True, "left": 230}]


@lookups.case("set_limit")
def a_limit_for_a_missing_name_is_unknown(run):
    names = ["bob", "", "   ", " ann ", "Ann", "x" * 40]
    commands = [{"do": "open", "account": "ann"}] + [{"do": "set_limit", "account": n, "limit": 1} for n in names]
    assert run(commands)[1:] == [{"ok": False, "error": "unknown_account"}] * len(names)


left.exempt_command("audit", "it takes no money out of an account")
rounding.exempt_command("audit", "it works out no part of an amount")
amounts.exempt_command("audit", "it takes no amount; for its `first` see `first-entries`")
given_names.exempt_command("audit", "it gives no name")
lookups.exempt_command("audit", "it looks up no account")
amounts.exempt_command("set_fee", "its `rate` is no `amount` and may be 0, see `fees`")
given_names.exempt_command("set_fee", "it gives no name: its `kind` is one of two fixed words, see `fees`")
lookups.exempt_command("set_fee", "it looks up no account")


@rounding.case("withdraw", "transfer")
def a_fee_is_rounded_up(run):
    commands = two_accounts(1000) + [fee("withdraw", 1), fee("transfer", 50), on("withdraw", amount=1), move(201)]
    assert run(commands)[-2:] == [{"ok": True, "balance": 998, "left": 998}, {"ok": True, "left": 795}]


@left.case("withdraw", "transfer")
def left_is_after_the_fee_and_ignores_further_fees(run):
    commands = two_accounts(1000) + [fee("withdraw", 1000), fee("transfer", 1000), on("withdraw", amount=100), move(100)]
    assert run(commands)[-2:] == [{"ok": True, "balance": 890, "left": 890}, {"ok": True, "left": 780}]

for command in ("accounts", "total"):
    left.exempt_command(command, "it takes no money out of an account")

for command in ("accounts", "total"):
    rounding.exempt_command(command, "it works out no part of an amount")

for command in ("accounts", "total"):
    amounts.exempt_command(command, "it takes no amount; a `first` is covered by `first-entries`")

for command in ("accounts", "total"):
    given_names.exempt_command(command, "it gives no name")

for command in ("accounts", "total"):
    lookups.exempt_command(command, "it looks up no account")


for standing_statement, reason in (
    (left, "it takes no money out of an account"),
    (rounding, "it works out no part of an amount"),
    (amounts, "it takes no amount"),
    (given_names, "it only looks up an account and gives no name"),
):
    standing_statement.exempt_command("close", reason)


@lookups.case("close")
def closing_a_missing_name_is_unknown(run):
    names = ["bob", "", "   ", " ann ", "Ann", "x" * 40]
    commands = [on("open")] + [on("close", name) for name in names]
    assert run(commands)[1:] == [refused("unknown_account")] * len(names)


@left.case("capture")
def left_after_a_capture_counts_the_other_holds(run):
    commands = [on("open"), on("deposit", amount=100), on("hold", amount=10), on("hold", amount=20), {"do": "capture", "hold": 1}]
    assert run(commands)[-1] == {"ok": True, "left": 70}


for command in ("hold", "release", "holds", "available"):
    left.exempt_command(command, "it takes no money out of an account")

for command in ("hold", "release", "capture", "holds", "available"):
    rounding.exempt_command(command, "it works out no part of an amount")
    given_names.exempt_command(command, "it gives no name")


@amounts.case("hold")
def hold_takes_only_positive_integers(run):
    bad = [0, -5, 1.5, 5.0, True, False, None, "5", [5], {}]
    commands = [on("open"), on("deposit", amount=10**30)] + [on("hold", amount=n) for n in bad]
    commands += [on("hold", amount=1), on("hold", amount=10**30 - 1)]
    assert run(commands)[2:] == [refused("bad_amount")] * len(bad) + [{"ok": True, "hold": 1}, {"ok": True, "hold": 2}]


for command in ("release", "capture", "holds", "available"):
    amounts.exempt_command(command, "it takes no amount; a `first` is covered by `first-entries`")


@lookups.case("hold", "holds", "available")
def holding_for_a_missing_name_is_unknown(run):
    names = ["bob", "", "   ", " ann ", "Ann", "x" * 40]
    commands = [on("open")]
    for name in names:
        commands += [on("hold", name, amount=1), on("holds", name), on("available", name)]
    assert run(commands)[1:] == [refused("unknown_account")] * 18


for command in ("release", "capture"):
    lookups.exempt_command(command, "it names a hold and no account, see `unknown-hold`")


left.exempt_command("undo", "it answers only `ok`, also when it lowers a balance, see `undo`")
rounding.exempt_command("undo", "it works out no part of an amount: it restores what was there")
amounts.exempt_command("undo", "it takes no amount")
given_names.exempt_command("undo", "it gives no name")
lookups.exempt_command("undo", "it looks up no account")


def batch(*commands):
    return {"do": "batch", "commands": list(commands)}


@left.case("batch", "withdraw")
def each_result_has_its_own_left(run):
    take = {"do": "withdraw", "account": "ann", "amount": 2}
    commands = [{"do": "open", "account": "ann"}, {"do": "deposit", "account": "ann", "amount": 5}, batch(take, take)]
    assert run(commands)[-1] == {
        "ok": True,
        "results": [{"ok": True, "balance": 3, "left": 3}, {"ok": True, "balance": 1, "left": 1}],
    }


rounding.exempt_command("batch", "it works out no part of an amount; its commands round as they do alone")
amounts.exempt_command("batch", "it takes no amount of its own; its commands check theirs")
given_names.exempt_command("batch", "it gives no name of its own; its commands treat theirs as alone")
lookups.exempt_command("batch", "it looks up no account of its own; its commands do as alone")


def interest(rate):
    return {"do": "interest", "rate": rate}


def paid(cents):
    return {"ok": True, "paid": cents, "left": None}


@left.case("interest")
def interest_takes_from_the_bank_which_has_no_end(run):
    assert run([{"do": "open", "account": "ann"}, {"do": "deposit", "account": "ann", "amount": 200}] + [interest(100)])[-1] == paid(2)


@rounding.case("interest")
def interest_is_rounded_down_for_each_account(run):
    commands = [on("open"), on("open", "bob"), on("deposit", amount=199), on("deposit", "bob", amount=199), interest(100)]
    assert run(commands)[-1] == paid(2)


amounts.exempt_command("interest", "it takes no amount; its `rate` is checked as `interest` says")
given_names.exempt_command("interest", "it gives no name")
lookups.exempt_command("interest", "it looks up no account")

amounts.exempt_command("set_daily_limit", "its `amount` is a limit, which may be 0 or `null`, see `set-daily-limit`")
amounts.exempt_command("next_day", "it takes no amount")
left.exempt_command("set_daily_limit", "it takes no money out of an account")
rounding.exempt_command("set_daily_limit", "it works out no part of an amount")
for command in ("set_daily_limit", "next_day"):
    given_names.exempt_command(command, "it gives no name")
lookups.exempt_command("next_day", "it looks up no account")


@lookups.case("set_daily_limit")
def a_daily_limit_for_a_missing_name_is_unknown(run):
    names = ["bob", "", "   ", " ann ", "Ann", "x" * 40]
    commands = [on("open")] + [on("set_daily_limit", name, amount=1) for name in names]
    assert run(commands)[1:] == [refused("unknown_account")] * len(names)


def plan(amount, source="ann", target="bob", day=2):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": day}


def cancel(number):
    return {"do": "cancel_payment", "payment": number}


@left.case("next_day")
def a_day_with_payments_answers_no_left(run):
    commands = two_accounts(10) + [plan(1), {"do": "next_day"}]
    assert run(commands)[-1] == {"ok": True, "day": 2, "failed": []}


for command in ("schedule", "cancel_payment", "payments"):
    left.exempt_command(command, "it takes no money out of an account")
    rounding.exempt_command(command, "it works out no part of an amount")
    given_names.exempt_command(command, "it gives no name")


@rounding.case("next_day")
def the_fee_of_a_planned_payment_is_rounded_up(run):
    commands = two_accounts(1000) + [fee("transfer", 50), plan(201), {"do": "next_day"}, on("balance")]
    assert run(commands)[-1] == {"ok": True, "balance": 797}


@amounts.case("schedule")
def schedule_takes_only_positive_integers(run):
    bad = [0, -5, 1.5, 5.0, True, False, None, "5", [5], {}]
    commands = two_accounts(1) + [plan(a) for a in bad] + [plan(1), plan(10**30)]
    assert run(commands)[3:] == [refused("bad_amount")] * len(bad) + [{"ok": True, "payment": 1}, {"ok": True, "payment": 2}]


for command in ("cancel_payment", "payments"):
    amounts.exempt_command(command, "it takes no amount; a `first` is covered by `first-entries`")


@lookups.case("schedule")
def either_side_of_a_payment_may_be_unknown(run):
    commands = [on("open")]
    for name in ["bob", "", "   ", " ann ", "Ann", "x" * 40]:
        commands += [plan(1, target=name), plan(1, source=name, target="ann")]
    assert run(commands)[1:] == [refused("unknown_account")] * 12


lookups.exempt_command("cancel_payment", "it names a payment and no account, see `cancel-payment`")
lookups.exempt_command("payments", "it looks up no account")


def rename(name="anna", account="ann"):
    return {"do": "rename", "account": account, "name": name}


left.exempt_command("rename", "it takes no money out of an account")
rounding.exempt_command("rename", "it works out no part of an amount")
amounts.exempt_command("rename", "it takes no amount")


@given_names.case("rename")
def rename_trims_and_limits_the_new_name(run):
    commands = [on("open"), rename(""), rename("   "), rename("a" * 13), rename("  anna \t"), on("balance", "anna")]
    commands += [rename(" " + "b" * 12 + " ", "anna"), on("balance", "b" * 12)]
    ok, empty, bad = {"ok": True}, {"ok": True, "balance": 0}, refused("bad_name")
    assert run(commands)[1:] == [bad, bad, bad, ok, empty, ok, empty]


@lookups.case("rename")
def renaming_a_missing_name_is_unknown(run):
    names = ["bob", "", "   ", " ann ", "Ann", "x" * 40]
    commands = [on("open")] + [rename(account=name) for name in names]
    assert run(commands)[1:] == [refused("unknown_account")] * len(names)


def own(owner, **more):
    return {"do": "set_owner", "account": "ann", "owner": owner, **more}


left.exempt_command("set_owner", "it takes no money out")
rounding.exempt_command("set_owner", "it works out no part of an amount")
amounts.exempt_command("set_owner", "it takes no amount")


@given_names.case("set_owner")
def an_owner_is_a_given_name(run):
    commands = [{"do": "open", "account": "ann"}, own(" Bo "), own(" " * 3, by="Bo"), own("x" * 13, by="Bo"), own(None, by="Bo")]
    assert run(commands)[1:] == [
        {"ok": True, "before": None}, {"ok": False, "error": "bad_name"}, {"ok": False, "error": "bad_name"},
        {"ok": True, "before": "Bo"},
    ]


@lookups.case("set_owner")
def the_account_of_an_owner_is_looked_up_as_written(run):
    commands = [{"do": "open", "account": "ann"}, {**own("Bo"), "account": " ann "}]
    assert run(commands)[-1] == {"ok": False, "error": "unknown_account"}


def minimum(amount, account="ann", **more):
    return {"do": "set_minimum", "account": account, "amount": amount, **more}


@amounts.case("set_minimum")
def set_minimum_takes_whole_numbers_from_zero(run):
    answers = run([{"do": "open", "account": "ann"}, minimum(0), minimum(-1), minimum(1.0), minimum(10**30)])
    assert [answer.get("error") for answer in answers[1:]] == [None, "bad_amount", "bad_amount", "insufficient"]


@lookups.case("set_minimum")
def a_minimum_for_a_missing_name_is_unknown(run):
    assert run([{"do": "open", "account": "ann"}, minimum(0, " ann ")])[-1] == {"ok": False, "error": "unknown_account"}


left.exempt_command("set_minimum", "it takes no money out")


rounding.exempt_command("set_minimum", "it works out no part of an amount")


given_names.exempt_command("set_minimum", "it gives no name")


def split(amount, *parts, source="ann", **more):
    to = [{"account": name, "weight": weight} for name, weight in parts]
    return {"do": "split", "from": source, "to": to, "amount": amount, **more}


@left.case("split")
def left_after_a_split_is_what_the_paying_account_still_holds(run):
    commands = two_accounts(1000) + [fee("transfer", 1000), split(100, ("bob", 1))]
    assert run(commands)[-1] == {"ok": True, "shares": [100], "left": 890}


@rounding.case("split")
def the_shares_add_up_and_the_fee_is_rounded_up(run):
    commands = two_accounts(1000) + [on("open", "cat"), fee("transfer", 50), split(201, ("bob", 1), ("cat", 1))]
    assert run(commands)[-1] == {"ok": True, "shares": [101, 100], "left": 797}


@amounts.case("split")
def split_takes_only_positive_integers(run):
    bad = [0, -5, 1.5, 5.0, True, False, None, "5", [5], {}]
    commands = two_accounts(10**30) + [split(a, ("bob", 1)) for a in bad] + [split(1, ("bob", 1)), split(10**30 - 1, ("bob", 1))]
    assert run(commands)[3:] == [refused("bad_amount")] * len(bad) + [
        {"ok": True, "shares": [1], "left": 10**30 - 1},
        {"ok": True, "shares": [10**30 - 1], "left": 0},
    ]


@lookups.case("split")
def every_account_of_a_split_may_be_unknown(run):
    commands = two_accounts(5)
    for name in ["cat", "", "   ", " ann ", "Ann", "x" * 40]:
        commands += [split(1, ("bob", 1), source=name), split(1, ("bob", 1), (name, 1))]
    assert run(commands)[3:] == [refused("unknown_account")] * 12


given_names.exempt_command("split", "it gives no name")


left.exempt_command("summary", "it takes no money out of an account")
rounding.exempt_command("summary", "it works out no part of an amount")
amounts.exempt_command("summary", "it takes no amount; for its `day` see `summary-day`")
given_names.exempt_command("summary", "it gives no name")
lookups.exempt_command("summary", "it looks up no account")
