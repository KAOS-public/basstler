"""The audit: which commands were accepted."""

from kit import standing

from helpers import ANN, BOB, audit, deposit, split
from helpers import (ANN, BALANCE, BOB, TOTAL, accounts, audit, close, deposit, freeze, history, refused, set_fee, set_limit, transfer, unfreeze, withdraw, hold, release, capture, holds, available, balance, batch, interest, NEXT_DAY, daily_limit,
                     schedule, cancel, payments, rename)
from helpers import set_owner

audited = standing("audit", '`{"do": "audit"}` answers `{"ok": true, "commands": [...]}`: the names (`do`) of all accepted '
                            "commands so far that do not only read, oldest first, one for each such command, also when names "
                            "repeat and also when the command left everything as it was (as freezing a frozen account "
                            "does). Refused commands are not listed. `undo` is never listed, and a command that it took back is no longer listed (`undo`). The commands that only read are `balance`, `history`, "
                            "`audit` and every later command that only reads; they are never listed. Every other command, "
                            "also every later one, is listed, `undo` excepted. A newly started program has an empty list. The commands inside a `batch` are not listed; the batch is, once (`batch`). `audit` only reads.")


def listed(run, *commands):
    return run([*commands, audit()])[-1]


def names(*given):
    return {"ok": True, "commands": list(given)}


@audited.case("open")
def opening_is_listed_only_when_accepted(run):
    assert listed(run, ANN, ANN, BOB) == names("open", "open")


@audited.case("deposit", "withdraw")
def money_commands_are_listed_oldest_first(run):
    given = listed(run, ANN, deposit(5), withdraw(9), withdraw(2), deposit(0), deposit(1))
    assert given == names("open", "deposit", "withdraw", "deposit")


@audited.case("transfer")
def transfer_is_listed_once(run):
    assert listed(run, ANN, BOB, deposit(5), transfer(9), transfer(2)) == names("open", "open", "deposit", "transfer")


@audited.case("freeze", "unfreeze")
def freezing_is_listed_also_when_it_changes_nothing(run):
    given = listed(run, ANN, unfreeze(), freeze(), freeze(), freeze("bob"))
    assert given == names("open", "unfreeze", "freeze", "freeze")


@audited.case("close")
def closing_is_listed_only_when_accepted(run):
    assert listed(run, ANN, close(), close(), close("bank")) == names("open", "close")


@audited.case("set_limit")
def setting_a_limit_is_listed(run):
    assert listed(run, ANN, set_limit(0), set_limit(-1)) == names("open", "set_limit")


@audited.case("set_fee")
def setting_a_fee_is_listed(run):
    assert listed(run, set_fee(0), set_fee(-1)) == names("set_fee")


@audited.case("balance", "history", "audit")
def reading_is_not_listed(run):
    given = run([audit(), ANN, BALANCE, history(), audit(), audit()])
    assert given[0] == names()
    assert given[-2:] == [names("open")] * 2


@audited.case("audit")
def a_refused_audit_is_not_listed(run):
    assert run([audit(first=0), audit()]) == [refused("bad_amount"), names()]


@audited.case("accounts", "total")
def listing_accounts_and_adding_up_are_not_listed(run):
    assert listed(run, accounts(), TOTAL, accounts(first=1)) == names()


@audited.case("hold", "release", "capture")
def hold_commands_are_listed_only_when_accepted(run):
    given = listed(run, ANN, deposit(5), hold(1), hold(9), release(), release(), hold(1), capture(2), capture(2))
    assert given == names("open", "deposit", "hold", "release", "hold", "capture")


@audited.case("holds", "available")
def reading_holds_is_not_listed(run):
    assert listed(run, ANN, holds(), available()) == names("open")


@audited.case("undo")
def undo_is_not_listed_and_takes_its_command_off_the_list(run):
    assert listed(run, ANN, deposit(5), {"do": "undo"}) == names("open")


@audited.case("batch")
def a_batch_is_listed_once_and_only_when_accepted(run):
    given = listed(run, batch(ANN, deposit(5)), batch(deposit(0)), batch(balance()), batch())
    assert given == names("batch", "batch", "batch")


@audited.case("interest")
def interest_is_listed_only_when_accepted_also_if_it_pays_nothing(run):
    assert listed(run, interest(1), interest(0)) == names("interest")


@audited.case("next_day", "set_daily_limit")
def days_and_daily_limits_are_listed_only_when_accepted(run):
    given = listed(run, ANN, NEXT_DAY, daily_limit(1), daily_limit(-1))
    assert given == names("open", "next_day", "set_daily_limit")


@audited.case("schedule", "cancel_payment", "payments")
def payment_commands_are_listed_only_when_accepted_and_reading_is_not(run):
    given = listed(run, ANN, BOB, schedule(1), schedule(0), payments(), cancel(), cancel())
    assert given == names("open", "open", "schedule", "cancel_payment")


@audited.case("rename")
def renaming_is_listed_only_when_accepted(run):
    assert listed(run, ANN, rename(), rename()) == names("open", "rename")

@audited.case("set_owner")
def setting_an_owner_is_listed_only_when_accepted(run):
    given = run([ANN, set_owner(), set_owner(), audit()])
    assert given[-1] == {"ok": True, "commands": ["open", "set_owner"]}


from helpers import set_minimum


@audited.case("set_minimum")
def set_minimum_is_listed(run):
    assert run([ANN, set_minimum(0), set_minimum(1), audit()])[-1] == {"ok": True, "commands": ["open", "set_minimum"]}


@audited.case("split")
def a_split_is_listed_once(run):
    given = run([ANN, BOB, deposit(1), split(1, ("bob", 1)), audit()])
    assert given[-1] == {"ok": True, "commands": ["open", "open", "deposit", "split"]}


from helpers import audit, summary


@audited.case("summary")
def summary_is_not_listed(run):
    assert run([summary(), audit()])[-1] == {"ok": True, "commands": []}
