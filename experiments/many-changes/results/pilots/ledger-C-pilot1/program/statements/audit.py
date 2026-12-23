from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
OPEN_BOB = {"do": "open", "account": "bob"}
BALANCE = {"do": "balance", "account": "ann"}
HISTORY = {"do": "history", "account": "ann"}
FREEZE = {"do": "freeze", "account": "ann"}
UNFREEZE = {"do": "unfreeze", "account": "ann"}
AUDIT = {"do": "audit"}


def money(do, amount):
    return {"do": do, "account": "ann", "amount": amount}


def transfer(amount):
    return {"do": "transfer", "from": "ann", "to": "bob", "amount": amount}


def set_limit(limit):
    return {"do": "set_limit", "account": "ann", "limit": limit}


def listed(run, commands):
    return run([*commands, AUDIT])[-1]["commands"]


auditing = statement(
    "auditing",
    "`audit`, which needs no field besides `do`, answers `commands`: the list of the `do` names (text only, no other "
    "fields of the commands) of all accepted commands so far that do not only read, except `undo` and the commands it has taken back, over all "
    "accounts together, oldest first. The commands inside a `batch` are not in it, only `batch` itself. A newly started program answers an empty list.",
)


@auditing.case()
def starts_empty_and_keeps_order_and_repeats(run):
    commands = [AUDIT, OPEN, OPEN_BOB, money("deposit", 5), money("deposit", 5), FREEZE, UNFREEZE, AUDIT]
    answers = run(commands)
    assert answers[0] == {"ok": True, "commands": []}
    assert answers[-1] == {"ok": True, "commands": ["open", "open", "deposit", "deposit", "freeze", "unfreeze"]}


audited = standing(
    "audited",
    "Every accepted command that does not only read is listed in `audit` once per time it was accepted, also when it "
    "changed nothing (such as freezing a frozen account), and once also when it changed several accounts. The exceptions "
    "are `undo`, which is never listed, and a command that `undo` has taken back, which is no longer listed. The commands "
    "that only read, `balance`, `history`, `audit` and every later one that only reads, are never listed. A refused "
    "command is never listed. An accepted `batch` is listed once, as `batch`, whatever it contains (also when it is empty "
    "or only reads); the commands inside it are not listed.",
)


@audited.case("open", "deposit", "withdraw")
def opening_and_moving_money_are_listed_unless_refused(run):
    commands = [OPEN, OPEN, money("deposit", 5), money("deposit", 0), money("withdraw", 6), money("withdraw", 5)]
    assert listed(run, commands) == ["open", "deposit", "withdraw"]


@audited.case("transfer")
def a_transfer_is_listed_once_unless_refused(run):
    commands = [OPEN, OPEN_BOB, money("deposit", 5), transfer(6), transfer(5)]
    assert listed(run, commands) == ["open", "open", "deposit", "transfer"]


@audited.case("freeze", "unfreeze", "set_limit")
def commands_without_effect_are_listed_too(run):
    commands = [FREEZE, UNFREEZE, set_limit(1), OPEN, UNFREEZE, FREEZE, FREEZE, set_limit(0), set_limit(0),
                set_limit(-1)]
    assert listed(run, commands) == ["open", "unfreeze", "freeze", "freeze", "set_limit", "set_limit"]


@audited.case("balance", "history", "audit")
def reading_is_not_listed(run):
    assert listed(run, [OPEN, BALANCE, HISTORY, AUDIT]) == ["open"]


@audited.case()
def unknown_commands_are_not_listed(run):
    assert listed(run, [{"do": "delete"}, {"do": 1}]) == []


@audited.case("set_fee")
def setting_a_fee_is_listed_unless_refused(run):
    def fee(amount):
        return {"do": "set_fee", "kind": "withdraw", "amount": amount}

    assert listed(run, [fee(0), fee(0), fee(-1)]) == ["set_fee", "set_fee"]


@audited.case("accounts", "total")
def listing_and_totalling_are_not_listed(run):
    assert listed(run, [OPEN, {"do": "accounts"}, {"do": "total"}]) == ["open"]


@audited.case("close")
def closing_is_listed_unless_refused(run):
    close = {"do": "close", "account": "ann"}
    assert listed(run, [close, OPEN, close, close]) == ["open", "close"]


@audited.case("hold", "release", "capture", "available")
def holds_are_listed_but_not_what_is_available(run):
    release = {"do": "release", "hold": 1}
    capture = {"do": "capture", "hold": 2}
    commands = [OPEN, money("deposit", 5), money("hold", 1), money("hold", 1), money("hold", 9),
                {"do": "available", "account": "ann"}, release, release, capture, capture]
    assert listed(run, commands) == ["open", "deposit", "hold", "hold", "release", "capture"]


@audited.case("undo")
def undo_is_not_listed_and_takes_its_command_off_the_list(run):
    undo = {"do": "undo"}
    assert listed(run, [undo, OPEN, money("deposit", 5), undo]) == ["open"]


@audited.case("batch")
def a_batch_is_listed_once_unless_refused(run):
    def batch(*commands):
        return {"do": "batch", "commands": list(commands)}

    commands = [batch(OPEN, money("deposit", 5)), batch(money("deposit", 1), OPEN), batch(FREEZE, {"do": "undo"})]
    assert listed(run, commands) == ["batch"]


@audited.case("interest")
def interest_is_listed_unless_refused_also_when_it_pays_nothing(run):
    commands = [{"do": "interest", "rate": 0}, {"do": "interest", "rate": 5}]
    assert listed(run, commands) == ["interest"]
