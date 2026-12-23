from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
OPEN_BOB = {"do": "open", "account": "bob"}
BALANCE = {"do": "balance", "account": "ann"}
BALANCE_BOB = {"do": "balance", "account": "bob"}
HISTORY = {"do": "history", "account": "ann"}
FREEZE = {"do": "freeze", "account": "ann"}
UNFREEZE = {"do": "unfreeze", "account": "ann"}
OK = {"ok": True}
FROZEN = {"ok": False, "error": "frozen"}


def money(do, amount, account="ann"):
    return {"do": do, "account": account, "amount": amount}


def transfer(amount, source="ann", target="bob"):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


freezing = statement(
    "freezing",
    "`freeze` with `account` freezes the account and `unfreeze` with `account` ends this; both name no answer fields and "
    "are accepted also when the account already is in that state. Freezing does not count up: one `unfreeze` ends any "
    "number of `freeze`. A newly opened account is not frozen.",
)


@freezing.case()
def repeating_is_accepted_and_one_unfreeze_is_enough(run):
    commands = [OPEN, UNFREEZE, money("deposit", 5), FREEZE, FREEZE, UNFREEZE, money("withdraw", 1)]
    assert run(commands)[1:] == [OK, {"ok": True, "balance": 5}, OK, OK, OK, {"ok": True, "balance": 4}]


frozen = standing(
    "frozen",
    "While an account is frozen, no command may change its balance: a command that would is refused with `frozen`, also "
    "when the account is only one of several whose balance it would change (either end of a `transfer`). Everything "
    "else stays possible. All changes go through `Bank._post`, which checks every account before it changes the first. In a `batch` this holds "
    "for each command in turn. `interest` is not refused because of a frozen account that would earn: it skips it. It is "
    "refused with `frozen` only when `bank` is frozen and there is something to pay. `undo` of a batch that changed a balance and later froze that account is accepted and "
    "takes back both.",
)


@frozen.case("deposit", "withdraw")
def a_frozen_balance_takes_no_deposit_or_withdrawal(run):
    commands = [OPEN, money("deposit", 50), FREEZE, money("deposit", 1), money("withdraw", 1), BALANCE]
    assert run(commands)[3:] == [FROZEN, FROZEN, {"ok": True, "balance": 50}]


@frozen.case("transfer")
def neither_end_of_a_transfer_may_be_frozen(run):
    commands = [OPEN, OPEN_BOB, money("deposit", 50), money("deposit", 50, "bob"), FREEZE, transfer(5),
                transfer(5, "bob", "ann"), BALANCE, BALANCE_BOB, UNFREEZE, transfer(5)]
    assert run(commands)[5:] == [
        FROZEN, FROZEN, {"ok": True, "balance": 50}, {"ok": True, "balance": 50}, OK, OK]


@frozen.case("open", "balance", "history", "freeze", "unfreeze", "deposit")
def everything_else_stays_possible(run):
    commands = [OPEN, FREEZE, OPEN_BOB, money("deposit", 3, "bob"), BALANCE, HISTORY, OPEN, FREEZE, UNFREEZE,
                money("deposit", 2)]
    assert run(commands)[2:] == [
        OK, {"ok": True, "balance": 3}, {"ok": True, "balance": 0}, {"ok": True, "entries": []},
        {"ok": False, "error": "exists"}, OK, OK, {"ok": True, "balance": 2}]


@frozen.case("set_limit")
def the_limit_of_a_frozen_account_can_be_set(run):
    commands = [OPEN, FREEZE, {"do": "set_limit", "account": "ann", "limit": 5}, BALANCE, UNFREEZE, money("withdraw", 5)]
    assert run(commands)[2:] == [OK, {"ok": True, "balance": 0}, OK, {"ok": True, "balance": -5}]


@frozen.case("audit")
def the_audit_can_be_read_while_frozen(run):
    assert run([OPEN, FREEZE, {"do": "audit"}])[-1] == {"ok": True, "commands": ["open", "freeze"]}


@frozen.case("set_fee")
def a_frozen_bank_takes_no_fee_but_fees_can_be_set(run):
    commands = [OPEN, money("deposit", 10), {"do": "freeze", "account": "bank"},
                {"do": "set_fee", "kind": "withdraw", "amount": 2}, money("withdraw", 1), BALANCE,
                {"do": "set_fee", "kind": "withdraw", "amount": 0}, money("withdraw", 1)]
    assert run(commands)[3:] == [OK, FROZEN, {"ok": True, "balance": 10}, OK, {"ok": True, "balance": 9}]


@frozen.case("accounts", "total")
def frozen_accounts_are_still_listed_and_counted(run):
    commands = [OPEN, money("deposit", 5), FREEZE, {"do": "accounts"}, {"do": "total"}]
    assert run(commands)[-2:] == [
        {"ok": True, "accounts": [{"account": "ann", "balance": 5}, {"account": "bank", "balance": 0}]},
        {"ok": True, "total": 5}]


@frozen.case("close")
def a_frozen_account_can_be_closed_when_empty(run):
    close = {"do": "close", "account": "ann"}
    commands = [OPEN, money("deposit", 5), FREEZE, close, UNFREEZE, money("withdraw", 5), FREEZE, close, BALANCE]
    assert run(commands)[3:] == [
        {"ok": False, "error": "not_empty"}, OK, {"ok": True, "balance": 0}, OK, OK, {"ok": True, "balance": 0}]


@frozen.case("capture")
def a_frozen_balance_cannot_be_captured(run):
    capture = {"do": "capture", "hold": 1}
    commands = [OPEN, money("deposit", 5), money("hold", 2), FREEZE, capture, BALANCE, UNFREEZE, capture, BALANCE]
    assert run(commands)[4:] == [FROZEN, {"ok": True, "balance": 5}, OK, OK, {"ok": True, "balance": 3}]


@frozen.case("hold", "release", "available")
def money_of_a_frozen_account_can_be_held_and_released(run):
    available = {"do": "available", "account": "ann"}
    commands = [OPEN, money("deposit", 5), FREEZE, money("hold", 2), available, {"do": "release", "hold": 1}, available]
    assert run(commands)[3:] == [
        {"ok": True, "hold": 1}, {"ok": True, "available": 3}, OK, {"ok": True, "available": 5}]

frozen.exempt_command("undo", "it only restores an earlier state; a freeze is taken back before, or (in a batch) together with, the earlier changes of the balance")


@frozen.case("batch")
def a_batch_respects_freezing_command_by_command(run):
    def batch(*commands):
        return {"do": "batch", "commands": list(commands)}

    commands = [OPEN, batch(FREEZE, money("deposit", 1)), batch(money("deposit", 5), FREEZE), BALANCE,
                {"do": "undo"}, BALANCE]
    assert run(commands)[1:] == [
        {**FROZEN, "at": 1}, {"ok": True, "results": [{"ok": True, "balance": 5}, OK]}, {"ok": True, "balance": 5},
        OK, {"ok": True, "balance": 0}]


@frozen.case("interest")
def interest_skips_frozen_accounts_but_a_frozen_bank_cannot_pay(run):
    interest = {"do": "interest", "rate": 10000}
    bank = {"do": "freeze", "account": "bank"}
    commands = [OPEN, OPEN_BOB, money("deposit", 5), money("deposit", 7, "bob"), FREEZE, interest, BALANCE,
                BALANCE_BOB, bank, interest, BALANCE_BOB]
    assert run(commands)[5:] == [
        {"ok": True, "paid": 7}, {"ok": True, "balance": 5}, {"ok": True, "balance": 14}, OK, FROZEN,
        {"ok": True, "balance": 14}]


@frozen.case("interest")
def a_frozen_bank_does_not_matter_when_nothing_is_paid(run):
    commands = [{"do": "freeze", "account": "bank"}, {"do": "interest", "rate": 5}]
    assert run(commands)[-1] == {"ok": True, "paid": 0}
