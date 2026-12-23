from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
BOB = {"do": "open", "account": "bob"}
FUND = {"do": "deposit", "account": "ann", "amount": 1000}
WITHDRAW = {"do": "withdraw", "account": "ann", "amount": 200}
MOVE = {"do": "transfer", "from": "ann", "to": "bob", "amount": 200}
FEE = {"do": "set_fee", "kind": "withdraw", "rate": 50}
MOVE_FEE = {"do": "set_fee", "kind": "transfer", "rate": 1000}
BALANCE = {"do": "balance", "account": "ann"}
BANK = {"do": "balance", "account": "bank"}
HISTORY = {"do": "history", "account": "ann"}


def entry(number, kind, amount, balance, day=1):
    return {"number": number, "kind": kind, "amount": amount, "balance": balance, "day": day}


house = statement(
    "bank_account",
    "There is always an account named `bank`: it exists from the start with balance 0, so opening it is refused with "
    "`exists`. It always has enough money: its balance may go below zero without any limit, so money leaving it is never "
    "refused with `insufficient`. It cannot be closed (see `closing`) or renamed (see `rename`). In all else it is an account like the others (it can be deposited to, frozen, asked "
    "for its history and so on).",
)


@house.case()
def bank_exists_and_never_runs_out(run):
    big = 10**20
    got = run([BANK, {"do": "open", "account": " bank "}, BOB,
               {"do": "withdraw", "account": "bank", "amount": big},
               {"do": "transfer", "from": "bank", "to": "bob", "amount": 5},
               {"do": "set_limit", "account": "bank", "limit": 0}, BANK])
    assert got[0] == {"ok": True, "balance": 0}
    assert got[1] == {"ok": False, "error": "exists"}
    assert got[3] == {"ok": True, "balance": -big, "left": None}
    assert got[4] == {"ok": True, "left": None}
    assert got[5:] == [{"ok": True, "before": 0}, {"ok": True, "balance": -big - 5}]


fees = statement(
    "fees",
    "`set_fee` sets the fee rate of the command named in `kind`, `withdraw` or `transfer`, to `rate`, in hundredths of "
    "a percent of the amount (50 is half a percent); its only field of its own is `before` (see `set_answers_before`). "
    "Any other `kind`, of whatever JSON type, is refused with `unknown_command`. `rate` must be a JSON whole number of "
    "at least 0, written as an `amount` is (see `amounts`), otherwise `bad_amount`; there is no upper limit. Both rates "
    "are 0 at the start and each counts only for its command; a `split` has no rate of its own and costs the fee of one "
    "`transfer` of its whole `amount`, at the rate of `transfer`. Each `withdraw`, `transfer` or `split` also takes the fee, the "
    "part of the amount rounded up (see `rounding`), from the account the money leaves and gives it to `bank`; that "
    "account needs enough for amount and fee together. When the money leaves `bank` itself there is no fee. The fee is "
    "recorded after the entries of the command itself, with the kind `fee`: first for the account that pays, then for "
    "`bank`. A fee of 0 changes no balance. A frozen `bank` gets fees like any other (see `frozen_accounts`).",
)


@fees.case()
def rate_must_be_a_whole_number_of_at_least_zero(run):
    bad = [-1, 1.5, 0.0, 1e2, False, True, "5", None, [5]]
    got = run([{**FEE, "rate": value} for value in bad])
    assert got == [{"ok": False, "error": "bad_amount"}] * len(bad)
    got = run([{**FEE, "rate": 10**20}, {**FEE, "rate": 0}])
    assert got == [{"ok": True, "before": 0}, {"ok": True, "before": 10**20}]


@fees.case()
def only_withdraw_and_transfer_have_a_fee(run):
    bad = ["deposit", "Withdraw", "", 5, None, ["withdraw"], {"do": 1}]
    got = run([{**FEE, "kind": kind} for kind in bad])
    assert got == [{"ok": False, "error": "unknown_command"}] * len(bad)


@fees.case()
def withdraw_pays_the_fee_after_its_own_entry(run):
    got = run([OPEN, FUND, FEE, WITHDRAW, HISTORY, {**HISTORY, "account": "bank"}])
    assert got[3] == {"ok": True, "balance": 799, "left": 799}
    assert got[4]["entries"][1:] == [entry(2, "withdraw", -200, 800), entry(3, "fee", -1, 799)]
    assert got[5]["entries"] == [entry(4, "fee", 1, 1)]


@fees.case()
def transfer_pays_the_fee_after_both_entries(run):
    got = run([OPEN, FUND, MOVE_FEE, {**MOVE, "to": "bank"}, HISTORY, {**HISTORY, "account": "bank"}])
    assert got[3] == {"ok": True, "left": 780}
    assert got[4]["entries"][1:] == [entry(2, "transfer", -200, 800), entry(4, "fee", -20, 780)]
    assert got[5]["entries"] == [entry(3, "transfer", 200, 200), entry(5, "fee", 20, 220)]


@fees.case()
def each_command_has_its_own_rate(run):
    got = run([OPEN, BOB, FUND, MOVE_FEE, WITHDRAW, FEE, {**MOVE_FEE, "rate": 0}, MOVE])
    assert got[4]["balance"] == 800
    assert got[-1] == {"ok": True, "left": 600}


@fees.case()
def amount_and_fee_must_both_be_covered(run):
    short = {"ok": False, "error": "insufficient"}
    got = run([OPEN, BOB, FUND, FEE, MOVE_FEE, {**WITHDRAW, "amount": 996}, {**MOVE, "amount": 910}, BALANCE, BANK,
               {"do": "set_limit", "account": "ann", "limit": 1}, {**WITHDRAW, "amount": 996}])
    assert got[5:9] == [short, short, {"ok": True, "balance": 1000}, {"ok": True, "balance": 0}]
    assert got[-1] == {"ok": True, "balance": -1, "left": 0}


@fees.case()
def money_leaving_the_bank_has_no_fee(run):
    got = run([BOB, FEE, MOVE_FEE, {"do": "withdraw", "account": "bank", "amount": 1000},
               {"do": "transfer", "from": "bank", "to": "bob", "amount": 1000}, BANK])
    assert got[3]["balance"] == -1000
    assert got[-1]["balance"] == -2000


@fees.case()
def a_frozen_bank_still_gets_fees(run):
    got = run([OPEN, BOB, FUND, {"do": "freeze", "account": "bank"}, WITHDRAW, MOVE, FEE, MOVE_FEE, WITHDRAW, MOVE,
               BALANCE, BANK])
    assert got[4]["ok"] and got[5]["ok"]
    assert got[8]["ok"] and got[9]["ok"]
    assert got[10:] == [{"ok": True, "balance": 179}, {"ok": True, "balance": 21}]


bank_left = standing(
    "bank_left",
    "Wherever an answer says how much can still be taken out of an account, it is `null` for `bank`.",
)


@bank_left.case("withdraw")
def withdraw_from_the_bank_leaves_null(run):
    assert run([{**WITHDRAW, "account": "bank"}])[-1] == {"ok": True, "balance": -200, "left": None}


@bank_left.case("transfer")
def transfer_from_the_bank_leaves_null(run):
    assert run([BOB, {**MOVE, "from": "bank"}])[-1] == {"ok": True, "left": None}


for do in ["open", "deposit", "balance", "history", "freeze", "unfreeze", "set_limit", "set_fee", "audit", "accounts", "total"]:
    bank_left.exempt_command(do, "its answer does not say how much can be taken out")
bank_left.exempt_command("close", "its answer does not say how much can be taken out")


@bank_left.case("available")
def available_of_the_bank_is_null(run):
    got = run([{"do": "hold", "account": "bank", "amount": 10**20}, {"do": "available", "account": "bank"}])
    assert got == [{"ok": True, "hold": 1}, {"ok": True, "available": None}]


@bank_left.case("capture")
def capture_from_the_bank_leaves_null(run):
    got = run([{"do": "hold", "account": "bank", "amount": 5}, {"do": "capture", "hold": 1}])
    assert got[-1] == {"ok": True, "left": None}
for do in ["hold", "release", "holds"]:
    bank_left.exempt_command(do, "its answer does not say how much can be taken out")
bank_left.exempt_command("undo", "its answer does not say how much can be taken out")


@bank_left.case("batch", "withdraw")
def the_bank_leaves_null_in_a_batch_too(run):
    got = run([{"do": "batch", "commands": [{**WITHDRAW, "account": "bank"}]}])
    assert got[0]["results"] == [{"ok": True, "balance": -200, "left": None}]


@bank_left.case("interest")
def interest_leaves_null_for_the_bank(run):
    assert run([{"do": "interest", "rate": 1}])[-1] == {"ok": True, "paid": 0, "left": None}
bank_left.exempt_command("next_day", "its answer does not say how much can be taken out")
bank_left.exempt_command("set_daily_limit", "its answer does not say how much can be taken out")


bank_left.exempt_command("schedule", "its answer does not say how much can be taken out")
bank_left.exempt_command("cancel_payment", "its answer does not say how much can be taken out")
bank_left.exempt_command("payments", "its answer does not say how much can be taken out")


bank_left.exempt_command("rename", "its answer does not say how much can be taken out")
bank_left.exempt_command("set_owner", "its answer does not say how much can be taken out")
bank_left.exempt_command("set_minimum", "its answer does not say how much can be taken out")


SPLIT = {"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 100}


@bank_left.case("split")
def split_from_the_bank_leaves_null(run):
    assert run([BOB, {**SPLIT, "from": "bank"}])[-1] == {"ok": True, "shares": [100], "left": None}

bank_left.exempt_command("summary", "it does not say how much can still be taken out")
