from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
BOB = {"do": "open", "account": "bob"}
DEPOSIT = {"do": "deposit", "account": "ann", "amount": 500}
RENAME = {"do": "rename", "account": "ann", "name": "anna"}
DONE = {"ok": True}


def error(code):
    return {"ok": False, "error": code}


renaming = statement(
    "rename",
    "`rename` gives the account `account` the new name `name` and answers no field of its own. It stays the same "
    "account (see `renamed_accounts`). `account` is only looked up (see `account_lookup`), `name` is a name that is "
    "given (see `given_names`, `bad_name`). An account that does not exist is `unknown_account`. A `name` that is the "
    "name of any account, a closed one and the account's own included, is refused with `exists`; names that differ "
    "only in the case of letters are different names. `bank` cannot be renamed: `reserved`. A closed account is "
    "refused with `closed` (see `closed_accounts`); a frozen one can be renamed. When several apply, `error_order` "
    "says which is answered.",
)


@renaming.case()
def a_taken_name_is_refused_also_the_own_one(run):
    got = run([OPEN, BOB, {**RENAME, "name": "bob"}, {**RENAME, "name": "ann"}, {**RENAME, "name": " ann "},
               {**RENAME, "name": "bank"}, {"do": "close", "account": "bob"}, {**RENAME, "name": "bob"},
               {**RENAME, "name": "Ann"}])
    assert got[2:6] == [error("exists")] * 4
    assert got[7:] == [error("exists"), DONE]


@renaming.case()
def bank_cannot_be_renamed(run):
    got = run([{**RENAME, "account": "bank"}, {"do": "balance", "account": "bank"}, {"do": "balance", "account": "anna"}])
    assert got == [error("reserved"), {"ok": True, "balance": 0}, error("unknown_account")]


renamed = standing(
    "renamed_accounts",
    "A renamed account stays the same account with everything that belongs to it: balance, entries, credit limit, "
    "daily limit and what has left it today, frozen state, holds and planned payments, and whatever commands added "
    "later give it. Everything that refers to it uses the new name. The old name is then as if it had never been "
    "used: it is unknown to every command and can be given again, to a new account that has nothing of the renamed "
    "one. Design: `Bank.rename` moves all that is kept under the name of an account.",
)

SETUP = [OPEN, BOB, DEPOSIT, {"do": "set_limit", "account": "ann", "limit": 50},
         {"do": "set_daily_limit", "account": "ann", "amount": 300},
         {"do": "withdraw", "account": "ann", "amount": 100},
         {"do": "hold", "account": "ann", "amount": 20},
         {"do": "schedule", "from": "ann", "to": "bob", "amount": 30, "day": 2},
         {"do": "schedule", "from": "bob", "to": "ann", "amount": 10, "day": 3}]


def with_name(value, old, new):
    """The commands or answers with every text `old` replaced by `new`."""
    if isinstance(value, dict):
        return {key: with_name(item, old, new) for key, item in value.items()}
    if isinstance(value, list):
        return [with_name(item, old, new) for item in value]
    return new if value == old else value


def follows_the_new_name(run, *commands, before=()):
    """The commands do with the new name what they do without a rename, and with the old one as with a name never used."""
    setup = [*SETUP, *before]
    plain = run([*setup, *commands])[len(setup):]
    got = run([*setup, RENAME, *with_name(list(commands), "ann", "anna")])[len(setup):]
    assert got == [DONE, *with_name(plain, "ann", "anna")]
    old = run([*setup, RENAME, *commands])[len(setup) + 1:]
    never = run([*setup, RENAME, *with_name(list(commands), "ann", "zed")])[len(setup) + 1:]
    assert old == with_name(never, "zed", "ann")


def on_ann(do, **fields):
    return {"do": do, "account": "ann", **fields}


@renamed.case("balance", "history", "holds", "available")
def what_belongs_to_it_is_read_under_the_new_name(run):
    for do in ["balance", "history", "holds", "available"]:
        follows_the_new_name(run, on_ann(do))


@renamed.case("deposit", "withdraw", "transfer", "hold", "set_limit", "set_daily_limit")
def its_money_and_limits_stay(run):
    move = {"do": "transfer", "from": "ann", "to": "bob", "amount": 201}
    for command in [on_ann("deposit", amount=5), on_ann("withdraw", amount=200), on_ann("withdraw", amount=201), move,
                    {**move, "from": "bob", "to": "ann", "amount": 1}, on_ann("hold", amount=10**6),
                    on_ann("set_limit", limit=7), on_ann("set_daily_limit", amount=7)]:
        follows_the_new_name(run, command)


@renamed.case("freeze", "unfreeze", "close")
def it_stays_frozen_and_as_full_as_it_was(run):
    take = on_ann("withdraw", amount=1)
    follows_the_new_name(run, take, on_ann("unfreeze"), take, before=[on_ann("freeze")])
    follows_the_new_name(run, on_ann("freeze"), take)
    follows_the_new_name(run, on_ann("close"))


@renamed.case("release", "capture", "cancel_payment", "payments", "next_day", "schedule")
def holds_and_planned_payments_go_on(run):
    look = [on_ann("history"), on_ann("holds"), {"do": "payments"}]
    for do in ["release", "capture"]:
        follows_the_new_name(run, {"do": do, "hold": 1}, *look)
    follows_the_new_name(run, {"do": "cancel_payment", "payment": 1}, *look)
    plan = {"do": "schedule", "from": "ann", "to": "bob", "amount": 1, "day": 2}
    follows_the_new_name(run, plan, {"do": "next_day"}, {"do": "next_day"}, *look)


@renamed.case("accounts", "total", "interest")
def it_is_listed_and_counted_under_the_new_name(run):
    follows_the_new_name(run, {"do": "interest", "rate": 1000}, {"do": "accounts"}, {"do": "total"})


@renamed.case("open")
def the_old_name_opens_a_new_account(run):
    got = run([*SETUP, on_ann("freeze"), RENAME, OPEN, on_ann("balance"), on_ann("history"), on_ann("holds"),
               on_ann("available"), on_ann("set_limit", limit=0), on_ann("set_daily_limit", amount=None),
               on_ann("deposit", amount=400), on_ann("set_daily_limit", amount=300),
               on_ann("withdraw", amount=300), {"do": "payments"}])
    new = got[len(SETUP) + 2:]
    assert new[:7] == [DONE, {"ok": True, "balance": 0}, {"ok": True, "entries": []}, {"ok": True, "holds": []},
                       {"ok": True, "available": 0}, {"ok": True, "before": 0}, {"ok": True, "before": None}]
    assert new[9] == {"ok": True, "balance": 100, "left": 100}
    assert [(p["from"], p["to"]) for p in new[10]["payments"]] == [("bob", "anna"), ("anna", "bob")]


@renamed.case("rename")
def it_can_be_renamed_again_and_back(run):
    again = {**RENAME, "account": "anna", "name": "amy"}
    back = {**RENAME, "account": "amy", "name": "ann"}
    look = [on_ann("history"), on_ann("holds"), on_ann("available"), {"do": "payments"}]
    got = run([*SETUP, *look, RENAME, again, back, *look])
    start = len(SETUP)
    assert got[start + 4:start + 7] == [DONE] * 3
    assert got[start + 7:] == got[start:start + 4]


@renamed.case("batch")
def a_batch_sees_the_new_name_and_a_refused_one_renames_nothing(run):
    batch = {"do": "batch", "commands": [RENAME, {"do": "balance", "account": "anna"}]}
    failing = {"do": "batch", "commands": [RENAME, on_ann("balance")]}
    got = run([OPEN, failing, on_ann("balance"), batch])
    assert got[1:3] == [{**error("unknown_account"), "at": 1}, {"ok": True, "balance": 0}]
    assert got[3]["results"] == [DONE, {"ok": True, "balance": 0}]


@renamed.case("undo")
def undo_gives_the_old_name_back(run):
    look = [on_ann("history"), on_ann("holds"), on_ann("available"), {"do": "payments"}, {"do": "accounts"}]
    got = run([*SETUP, *look, RENAME, {"do": "undo"}, *look, {**OPEN, "account": "anna"}])
    start = len(SETUP)
    assert got[start + 7:-1] == got[start:start + 5]
    assert got[-1] == DONE


renamed.exempt_command("set_fee", "it concerns no account")
renamed.exempt_command("audit", "its list holds names of commands, not accounts")


@renamed.case("set_owner", "rename", "withdraw")
def the_owner_moves_with_the_account(run):
    own = on_ann("set_owner", owner="Cy")
    take = {"do": "withdraw", "account": "anna", "amount": 1}
    got = run([OPEN, DEPOSIT, own, {**RENAME, "by": "Cy"}, take, {**take, "by": "Cy"}, OPEN,
               on_ann("set_owner", owner=None)])
    assert got[4] == error("not_allowed")
    assert got[5]["ok"]
    assert got[-1] == {"ok": True, "before": None}


@renamed.case("set_minimum", "withdraw", "available")
def the_minimum_moves_with_the_account(run):
    keep = on_ann("set_minimum", amount=50)
    for command in [on_ann("available"), on_ann("withdraw", amount=351), {**keep, "amount": 0}]:
        follows_the_new_name(run, command, before=[keep])


@renamed.case("split")
def it_is_split_from_and_to_under_the_new_name(run):
    give = {"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 10}
    back = {**give, "from": "bob", "to": [{"account": "ann", "weight": 1}]}
    for command in [give, back]:
        follows_the_new_name(run, command, on_ann("history"))


@renamed.case("summary")
def its_days_are_summed_up_under_the_new_name(run):
    follows_the_new_name(run, {"do": "summary", "day": 1})
