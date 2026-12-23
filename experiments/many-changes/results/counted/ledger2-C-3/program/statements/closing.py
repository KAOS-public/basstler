"""Closing accounts."""

from kit import standing, statement

from helpers import ANN, BOB, CAT, close, refused, split
from helpers import (ANN, BOB, OK, TOTAL, accounts, audit, balance, close, deposit, entry, freeze, history, refused, row, set_limit, transfer, unfreeze, withdraw, hold, release, capture, holds, available, batch, interest, paid, daily_limit,
                     NEXT_DAY, UNDO, schedule, cancel, payments, planned_as, new_day, rename)
from helpers import set_owner

closing = statement("close", 
    '`{"do": "close", "account": name}` closes the account and answers `{"ok": true}`. It only looks up the '
    'account. The balance must be exactly 0 (money owed counts too) and the account must have no hold that has not '
    'ended and no minimum above 0 (`set_minimum`), otherwise `not_empty`; a credit limit does not matter, and a '
    'frozen account can be closed. `bank` cannot be closed: it is refused with `reserved`, whatever its balance. A '
    'closed account cannot be closed again (`closed`) and never becomes open again, unless `undo` takes the '
    'closing back. What else closing means is under `closed`, `closed_not_listed` and '
    '`closing_ends_what_is_planned`.')


@closing.case()
def an_empty_account_can_be_closed(run):
    assert run([ANN, deposit(5), withdraw(5), close()])[-1] == OK


@closing.case()
def money_in_or_owed_keeps_it_open(run):
    given = run([ANN, deposit(1), close(), withdraw(1), set_limit(5), withdraw(2), close()])
    assert [given[2], given[-1]] == [refused("not_empty")] * 2


@closing.case()
def a_hold_keeps_it_open(run):
    given = run([ANN, set_limit(5), hold(1), close(), release(), close()])
    assert given[-3:] == [refused("not_empty"), OK, OK]


@closing.case()
def a_credit_limit_does_not_matter(run):
    assert run([ANN, set_limit(5), close()])[-1] == OK


@closing.case()
def bank_stays(run):
    given = run([close("bank"), deposit(1, "bank"), close("bank")])
    assert [given[0], given[-1]] == [refused("reserved")] * 2


closed = standing("closed", "A closed account still answers `balance` and `history`. Every other command that names it, also "
                            "every later one, is refused with `closed`, on whichever side it is named, and changes nothing. "
                            "Its name stays taken: `open` with that name (blanks around it dropped) is refused with "
                            "`exists`.")


@closed.case("balance", "history", "close")
def reading_still_works(run):
    given = run([ANN, deposit(2), withdraw(2), close(), balance(), history()])
    assert given[-2:] == [{"ok": True, "balance": 0},
                          {"ok": True, "entries": [entry(1, "deposit", 2, 2), entry(2, "withdraw", -2, 0)]}]


@closed.case("deposit", "withdraw", "freeze", "unfreeze", "set_limit", "close")
def every_other_command_on_it_is_refused(run):
    given = run([ANN, close(), deposit(1), withdraw(1), freeze(), unfreeze(), set_limit(1), close()])
    assert given[2:] == [refused("closed")] * 6


@closed.case("transfer", "close")
def it_neither_sends_nor_receives(run):
    given = run([ANN, BOB, deposit(5, "bob"), close(), transfer(1), transfer(1, "bob", "ann"), balance("bob")])
    assert given[-3:] == [refused("closed"), refused("closed"), {"ok": True, "balance": 5}]


@closed.case("open", "close")
def its_name_stays_taken(run):
    assert run([ANN, close(), {"do": "open", "account": " ann "}])[-1] == refused("exists")


@closed.case("hold", "holds", "available", "close")
def holds_of_it_cannot_be_made_or_read(run):
    assert run([ANN, close(), hold(1), holds(), available()])[2:] == [refused("closed")] * 3


for nameless in ("release", "capture"):
    closed.exempt_command(nameless, "it names a hold, and a closed account has none: `close` refuses while there is one")
closed.exempt_command("set_fee", "it names no account")
closed.exempt_command("audit", "it names no account")
closed.exempt_command("accounts", "it names no account; see `closed_not_listed`")
closed.exempt_command("total", "it names no account; a closed account has nothing to add")


unlisted = standing("closed_not_listed", "A closed account appears in no list of accounts, also not in lists of commands "
                                         "added later. `first` counts only the accounts that are listed.")


@unlisted.case("accounts", "close")
def accounts_leaves_out_closed_ones(run):
    given = run([ANN, BOB, close(), accounts(), accounts(first=1)])
    assert given[-2:] == [{"ok": True, "accounts": [row("bank", 0), row("bob", 0)]},
                          {"ok": True, "accounts": [row("bank", 0)]}]


for other in ("hold", "release", "capture", "holds", "available"):
    unlisted.exempt_command(other, "its answer has no list of accounts")
for other in ("open", "deposit", "withdraw", "balance", "transfer", "history", "freeze", "unfreeze", "set_limit", "set_fee",
              "audit", "total", "close"):
    unlisted.exempt_command(other, "its answer has no list of accounts")


planned = standing("closing_ends_what_is_planned", "Whatever is still planned for a later time with an account, on either "
                                                   "side (the account may be the one money would leave or the one it would "
                                                   "reach, or take any other part), ends when that account is closed, "
                                                   "without having happened: it moves no money, records nothing and never "
                                                   "happens later. This holds for everything added later that is planned "
                                                   "for a later time.")

for other in ("open", "deposit", "withdraw", "balance", "transfer", "history", "freeze", "unfreeze", "set_limit", "set_fee",
              "audit", "accounts", "total"):
    planned.exempt_command(other, "it plans nothing for a later time")
for other in ("hold", "release", "capture", "holds", "available"):
    planned.exempt_command(other, "it plans nothing for a later time: a hold waits for a command, not for a time")


closed.exempt_command("undo", "it names no account; it can take back the `close` itself (`undo`)")


unlisted.exempt_command("undo", "its answer has no list of accounts")


planned.exempt_command("undo", "it plans nothing for a later time")


@closed.case("batch", "close", "deposit")
def a_batch_cannot_use_a_closed_account(run):
    given = run([ANN, batch(close(), deposit(1)), deposit(1), close("bank")])
    assert given[1] == {"ok": False, "error": "closed", "at": 1}
    assert given[2] == {"ok": True, "balance": 1}


unlisted.exempt_command("batch", "its `results` are no list of accounts; lists in them are as alone (`in_batch`)")
planned.exempt_command("batch", "it plans nothing for a later time")


@closed.case("interest", "close")
def closed_accounts_get_no_interest(run):
    given = run([ANN, close(), interest(10000), history()])
    assert given[-2:] == [paid(0), {"ok": True, "entries": []}]


unlisted.exempt_command("interest", "its answer has no list of accounts")
planned.exempt_command("interest", "it pays at once and plans nothing for a later time")


unlisted.exempt_command("next_day", "its answer has no list of accounts")
unlisted.exempt_command("set_daily_limit", "its answer has no list of accounts")


planned.exempt_command("next_day", "it plans nothing for a later time")
planned.exempt_command("set_daily_limit", "it plans nothing for a later time")




@closed.case("set_daily_limit", "close")
def it_gets_no_daily_limit(run):
    assert run([ANN, close(), daily_limit(1), daily_limit(None)])[2:] == [refused("closed")] * 2


@planned.case("close", "schedule", "next_day", "payments", "cancel_payment")
def closing_either_side_ends_the_payment(run):
    cat = {"do": "open", "account": "cat"}
    given = run([ANN, BOB, cat, schedule(1), schedule(1, source="cat", target="ann"), schedule(1, source="cat"), close(),
                 payments(), cancel(1), deposit(1, "cat"), NEXT_DAY, history("bob")])
    assert given[7] == {"ok": True, "payments": [planned_as(3, 1, source="cat")]}
    assert given[8] == refused("unknown_payment")
    assert given[10] == new_day(2)
    assert [each["number"] for each in given[11]["entries"]] == [3]


@planned.case("undo", "close", "schedule")
def undoing_the_close_plans_the_payment_again(run):
    assert run([ANN, BOB, schedule(1), close(), UNDO, payments()])[-1] == {"ok": True, "payments": [planned_as(1, 1)]}


@closed.case("schedule", "close")
def nothing_can_be_planned_with_it(run):
    given = run([ANN, BOB, close(), schedule(1), schedule(1, source="bob", target="ann"), payments()])
    assert given[-3:] == [refused("closed"), refused("closed"), {"ok": True, "payments": []}]


@closed.case("next_day", "close", "schedule")
def its_payments_do_not_fail_later_but_are_gone(run):
    assert run([ANN, BOB, schedule(1), close(), NEXT_DAY])[-1] == new_day(2)


for nameless in ("cancel_payment", "payments"):
    closed.exempt_command(nameless, "it names no account; a closed account has no payments (`closing_ends_what_is_planned`)")
planned.exempt_command("cancel_payment", "it plans nothing; it ends a payment")
planned.exempt_command("payments", "it only reads")
for other in ("schedule", "cancel_payment"):
    unlisted.exempt_command(other, "its answer has no list of accounts")
unlisted.exempt_command("payments", "its list holds payments, not accounts; a closed account has none (`closing_ends_what_is_planned`)")


@closed.case("rename", "close")
def it_cannot_be_renamed(run):
    given = run([ANN, close(), rename(), balance(), balance("anna")])
    assert given[-3:] == [refused("closed"), {"ok": True, "balance": 0}, refused("unknown_account")]


unlisted.exempt_command("rename", "its answer has no list of accounts")
planned.exempt_command("rename", "it plans nothing for a later time; what is planned follows it (`renamed_is_the_same_account`)")

@closed.case("set_owner")
def a_closed_account_gets_no_owner(run):
    assert run([ANN, close(), set_owner(), set_owner(None)])[2:] == [refused("closed")] * 2

unlisted.exempt_command("set_owner", "its answer has no list of accounts")

planned.exempt_command("set_owner", "it plans nothing for a later time")


from helpers import set_minimum


@closed.case("set_minimum")
def a_closed_account_gets_no_minimum(run):
    assert run([ANN, close(), set_minimum(0), set_minimum(1)])[2:] == [refused("closed")] * 2


unlisted.exempt_command("set_minimum", "its answer has no list of accounts")


planned.exempt_command("set_minimum", "it plans nothing for a later time")


@closed.case("split", "close")
def a_split_from_or_to_a_closed_account_is_refused(run):
    given = run([ANN, BOB, CAT, close(), split(1, ("bob", 1)), split(1, ("cat", 1), ("ann", 1), source="bob")])
    assert given[-2:] == [refused("closed")] * 2


unlisted.exempt_command("split", "it answers with no list of accounts, only amounts for those the command names")
planned.exempt_command("split", "it happens at once; nothing is planned")


from helpers import ANN, BOB, NEXT_DAY, close, deposit, line, summary, told


@unlisted.case("summary")
def summary_leaves_out_closed_accounts(run):
    given = run([ANN, BOB, deposit(5), {"do": "withdraw", "account": "ann", "amount": 5}, NEXT_DAY, close(), summary(1),
                 summary(1, first=2)])
    assert given[-2:] == [told(line("bank"), line("bob"))] * 2


closed.exempt_command("summary", "it names no account; see `closed_not_listed`")


planned.exempt_command("summary", "it only reads")
