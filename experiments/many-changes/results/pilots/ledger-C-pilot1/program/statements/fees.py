from kit import statement

OPEN = {"do": "open", "account": "ann"}
OPEN_BOB = {"do": "open", "account": "bob"}
OK = {"ok": True}


def money(do, amount, account="ann"):
    return {"do": do, "account": account, "amount": amount}


def transfer(amount, source="ann", target="bob"):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


def set_fee(kind, amount):
    return {"do": "set_fee", "kind": kind, "amount": amount}


def balance(account):
    return {"do": "balance", "account": account}


def history(account):
    return {"do": "history", "account": account}


def at(amount):
    return {"ok": True, "balance": amount}


def refused(error):
    return {"ok": False, "error": error}


def entry(number, kind, amount, after):
    return {"number": number, "kind": kind, "amount": amount, "balance": after}


bank_account = statement(
    "bank_account",
    "There is always an account named `bank`, from the start, with balance 0 and no entries; opening it is refused "
    "with `exists`. It always has enough money: `withdraw` and `transfer` from it may take its balance below zero "
    "without any limit. `set_limit` on it is accepted with every valid limit and changes nothing about this. It cannot "
    "be closed (see `closing`). It gets no interest (see `interest`). In all else it is an account like the others; it can for instance be frozen.",
)


@bank_account.case()
def exists_from_the_start(run):
    commands = [balance("bank"), history("bank"), {"do": "open", "account": "bank"}]
    assert run(commands) == [at(0), {"ok": True, "entries": []}, refused("exists")]


@bank_account.case()
def has_no_lower_bound(run):
    big = 10**30
    commands = [OPEN, money("withdraw", big, "bank"), transfer(5, "bank", "ann"),
                {"do": "set_limit", "account": "bank", "limit": 0}, money("withdraw", 1, "bank")]
    assert run(commands)[1:] == [at(-big), OK, OK, at(-big - 6)]


fee_setting = statement(
    "fee_setting",
    "`set_fee` with `kind` and `amount` sets the fee of the command named by `kind`, which is `withdraw` or `transfer`; "
    "any other `kind` is refused with `bad_kind`. It names no answer fields. A new fee replaces the old one; 0 ends it. "
    "Each of the two commands has its own fee, and at the start both are 0.",
)


@fee_setting.case()
def each_kind_has_its_own_fee_that_is_replaced(run):
    commands = [OPEN, OPEN_BOB, money("deposit", 100), set_fee("withdraw", 9), set_fee("withdraw", 5),
                money("withdraw", 10), transfer(10), balance("ann"), set_fee("transfer", 2), set_fee("withdraw", 0),
                money("withdraw", 10), transfer(10), balance("ann")]
    answers = run(commands)
    assert [answers[i] for i in (5, 7, 10, 12)] == [at(85), at(75), at(65), at(53)]


@fee_setting.case()
def only_the_two_kinds_have_a_fee(run):
    kinds = ["deposit", "Withdraw", "fee", None, 1, ["withdraw"]]
    assert run([set_fee(kind, 1) for kind in kinds]) == [refused("bad_kind")] * len(kinds)


fee_charged = statement(
    "fee_charged",
    "Each `withdraw` and `transfer` also takes the fee of that command from the account the money leaves and gives it "
    "to `bank`, also when `bank` receives the transfer. The account needs enough money (balance plus credit limit minus holds) for "
    "amount and fee together, otherwise `insufficient`. The `balance` that `withdraw` answers is the one after the fee. "
    "When the money leaves `bank`, there is no fee. No other command costs a fee.",
)


@fee_charged.case()
def amount_and_fee_must_both_be_covered(run):
    commands = [OPEN, OPEN_BOB, money("deposit", 100), set_fee("withdraw", 25), set_fee("transfer", 10),
                money("withdraw", 76), transfer(91), money("withdraw", 25), transfer(41), transfer(40), balance("ann"),
                balance("bob"), balance("bank")]
    assert run(commands)[5:] == [
        refused("insufficient"), refused("insufficient"), at(50), refused("insufficient"), OK, at(0), at(40), at(35)]


@fee_charged.case()
def the_credit_limit_covers_the_fee_too(run):
    commands = [OPEN, {"do": "set_limit", "account": "ann", "limit": 30}, set_fee("withdraw", 10),
                money("withdraw", 21), money("withdraw", 20)]
    assert run(commands)[3:] == [refused("insufficient"), at(-30)]


@fee_charged.case()
def a_transfer_to_the_bank_costs_the_fee(run):
    commands = [OPEN, money("deposit", 15), set_fee("transfer", 5), transfer(11, "ann", "bank"),
                transfer(10, "ann", "bank"), balance("ann"), balance("bank")]
    assert run(commands)[3:] == [refused("insufficient"), OK, at(0), at(15)]


@fee_charged.case()
def the_bank_pays_no_fee_and_deposits_cost_none(run):
    commands = [OPEN, set_fee("withdraw", 5), set_fee("transfer", 5), money("withdraw", 10, "bank"),
                transfer(10, "bank", "ann"), money("deposit", 1), balance("bank"), balance("ann")]
    assert run(commands)[3:] == [at(-10), OK, at(11), at(-20), at(11)]


fee_entries = statement(
    "fee_entries",
    "A fee is recorded after the entries of the command itself, as two entries of the kind `fee`: first for the account "
    "that pays, then for `bank`. A fee of 0 and a fee not charged write no entry. The audit lists only the command.",
)


@fee_entries.case()
def the_fee_follows_the_command(run):
    commands = [OPEN, OPEN_BOB, money("deposit", 100), set_fee("transfer", 3), transfer(10), money("withdraw", 1),
                history("ann"), history("bob"), history("bank"), {"do": "audit"}]
    answers = run(commands)
    assert [a["entries"] for a in answers[-4:-1]] == [
        [entry(1, "deposit", 100, 100), entry(2, "transfer", -10, 90), entry(4, "fee", -3, 87),
         entry(6, "withdraw", -1, 86)],
        [entry(3, "transfer", 10, 10)],
        [entry(5, "fee", 3, 3)]]
    assert answers[-1]["commands"] == ["open", "open", "deposit", "set_fee", "transfer", "withdraw"]


@fee_entries.case()
def a_transfer_to_the_bank_writes_the_fee_last(run):
    commands = [OPEN, money("deposit", 20), set_fee("transfer", 5), transfer(10, "ann", "bank"), history("bank")]
    assert run(commands)[-1]["entries"] == [entry(3, "transfer", 10, 10), entry(5, "fee", 5, 15)]
