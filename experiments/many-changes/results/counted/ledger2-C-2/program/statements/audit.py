from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
BOB = {"do": "open", "account": "bob"}
DEPOSIT = {"do": "deposit", "account": "ann", "amount": 500}
WITHDRAW = {"do": "withdraw", "account": "ann", "amount": 200}
MOVE = {"do": "transfer", "from": "ann", "to": "bob", "amount": 100}
FREEZE = {"do": "freeze", "account": "ann"}
UNFREEZE = {"do": "unfreeze", "account": "ann"}
LIMIT = {"do": "set_limit", "account": "ann", "limit": 300}
BALANCE = {"do": "balance", "account": "ann"}
HISTORY = {"do": "history", "account": "ann"}
AUDIT = {"do": "audit"}


def audited(*names):
    return {"ok": True, "commands": list(names)}


listing = statement(
    "audit",
    "`audit` answers `commands`, the list of the names (the `do`) of the commands of all accounts together that "
    "`audited_commands` counts, oldest first. It needs no other field. Before any such command the list is empty.",
)


@listing.case()
def audit_lists_names_oldest_first(run):
    got = run([AUDIT, OPEN, BOB, DEPOSIT, MOVE, WITHDRAW, AUDIT])
    assert got[0] == audited()
    assert got[-1] == audited("open", "open", "deposit", "transfer", "withdraw")


noted = standing(
    "audited_commands",
    "Every accepted command that does not only read is listed by `audit` (see `audit`), once for each time it was "
    "accepted and not taken back by `undo` since (`undo` itself is never listed), also when it changed nothing (such as freezing a frozen account). A command that only reads (`balance`, "
    "`history`, `audit` and every later one that only reads) is not listed, and neither is a refused command. Design: "
    "`commands.Session.carry_out` notes every accepted command but `undo` whose name is not in `commands.READING`.",
)


def lists(run, commands, *names):
    assert run([*commands, AUDIT])[-1] == audited(*names)


@noted.case("open")
def open_is_listed_unless_refused(run):
    lists(run, [OPEN, OPEN, {"do": "open", "account": ""}], "open")


@noted.case("deposit")
def deposit_is_listed_unless_refused(run):
    lists(run, [DEPOSIT, OPEN, {**DEPOSIT, "amount": 0}, DEPOSIT], "open", "deposit")


@noted.case("withdraw")
def withdraw_is_listed_unless_refused(run):
    lists(run, [OPEN, WITHDRAW, DEPOSIT, WITHDRAW], "open", "deposit", "withdraw")


@noted.case("transfer")
def transfer_is_listed_once(run):
    lists(run, [OPEN, BOB, MOVE, DEPOSIT, MOVE], "open", "open", "deposit", "transfer")


@noted.case("freeze")
def freeze_is_listed_each_time(run):
    lists(run, [FREEZE, OPEN, FREEZE, FREEZE], "open", "freeze", "freeze")


@noted.case("unfreeze")
def unfreeze_is_listed_also_when_not_frozen(run):
    lists(run, [UNFREEZE, OPEN, UNFREEZE], "open", "unfreeze")


@noted.case("set_limit")
def set_limit_is_listed_unless_refused(run):
    lists(run, [OPEN, {**LIMIT, "limit": -1}, LIMIT, LIMIT], "open", "set_limit", "set_limit")


@noted.case("set_fee")
def set_fee_is_listed_unless_refused(run):
    fee = {"do": "set_fee", "kind": "withdraw", "rate": 5}
    lists(run, [{**fee, "rate": -1}, {**fee, "kind": "open"}, fee, fee], "set_fee", "set_fee")


@noted.case("accounts", "total")
def lists_of_accounts_are_not_listed(run):
    lists(run, [OPEN, {"do": "accounts"}, {"do": "total"}], "open")


@noted.case("balance", "history", "audit")
def reading_is_not_listed(run):
    lists(run, [OPEN, BALANCE, HISTORY, AUDIT], "open")


@noted.case("close")
def close_is_listed_unless_refused(run):
    close = {"do": "close", "account": "ann"}
    lists(run, [close, OPEN, close, close], "open", "close")


@noted.case("hold", "release", "capture", "holds", "available")
def changes_of_holds_are_listed_unless_refused(run):
    hold = {"do": "hold", "account": "ann", "amount": 1}
    end = {"do": "release", "hold": 1}
    lists(run, [OPEN, hold, DEPOSIT, hold, hold, {"do": "holds", "account": "ann"},
                {"do": "available", "account": "ann"}, end, end, {"do": "capture", "hold": 2}],
          "open", "deposit", "hold", "hold", "release", "capture")


@noted.case("undo")
def undone_commands_and_undo_are_not_listed(run):
    lists(run, [OPEN, DEPOSIT, {"do": "undo"}], "open")
    lists(run, [{"do": "undo"}, OPEN, {"do": "undo"}])


@noted.case("batch")
def a_batch_is_listed_once_unless_refused(run):
    batch = {"do": "batch", "commands": [OPEN, DEPOSIT]}
    lists(run, [batch, batch], "batch")


@noted.case("interest")
def interest_is_listed_unless_refused(run):
    pay = {"do": "interest", "rate": 5}
    lists(run, [{**pay, "rate": 0}, pay], "interest")


@noted.case("next_day", "set_daily_limit")
def days_and_daily_limits_are_listed_unless_refused(run):
    limit = {"do": "set_daily_limit", "account": "ann", "amount": 5}
    lists(run, [limit, OPEN, limit, {"do": "next_day"}], "open", "set_daily_limit", "next_day")


@noted.case("schedule", "cancel_payment", "payments", "next_day")
def payment_commands_are_listed_but_not_the_payments_run(run):
    plan = {"do": "schedule", "from": "ann", "to": "bob", "amount": 5, "day": 2}
    cancel = {"do": "cancel_payment", "payment": 1}
    lists(run, [OPEN, BOB, DEPOSIT, plan, plan, {**plan, "day": 1}, cancel, cancel, {"do": "payments"},
                {"do": "next_day"}],
          "open", "open", "deposit", "schedule", "schedule", "cancel_payment", "next_day")


@noted.case("rename")
def rename_is_listed_unless_refused(run):
    rename = {"do": "rename", "account": "ann", "name": "anna"}
    lists(run, [rename, OPEN, rename, rename], "open", "rename")


@noted.case("set_owner")
def set_owner_is_listed_unless_refused(run):
    own = {"do": "set_owner", "account": "ann", "owner": "Cy"}
    lists(run, [own, OPEN, own, own, {**own, "by": "Cy"}], "open", "set_owner", "set_owner")


@noted.case("set_minimum")
def set_minimum_is_listed_unless_refused(run):
    keep = {"do": "set_minimum", "account": "ann", "amount": 0}
    lists(run, [keep, OPEN, {**keep, "amount": 1}, keep], "open", "set_minimum")


SPLIT = {"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 100}


@noted.case("split")
def split_is_listed_once_unless_refused(run):
    lists(run, [OPEN, BOB, SPLIT, DEPOSIT, SPLIT], "open", "open", "deposit", "split")


@noted.case("summary", "audit")
def summary_is_not_listed(run):
    got = run([{"do": "summary", "day": 1}, {"do": "audit"}])
    assert got[-1] == {"ok": True, "commands": []}
