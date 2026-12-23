"""Taking commands back."""

from kit import standing

from helpers import ANN, BOB, UNDO, balance, deposit, history, split
from helpers import (ANN, BOB, OK, TOTAL, UNDO, accounts, audit, available, balance, capture, close, deposit, entry, freeze,
                     held, history, hold, holds, refused, release, row, set_fee, set_limit, transfer, unfreeze, withdraw, batch, interest,
                     NEXT_DAY, daily_limit,
                     schedule, cancel, payments, planned_as, scheduled, rename)
from helpers import by, set_owner

undoing = standing("undo", '`{"do": "undo"}` takes back the last accepted command that does not only read (`audit` says '
                           "which only read) and has not been taken back yet, whatever command it is, also every later one, "
                           'and answers `{"ok": true}`. Afterwards everything is exactly as if that command had never been '
                           "given: all balances, accounts, histories, holds, settings and whatever else is kept, all lists "
                           "(also `audit`), all answers and the numbers given out next. Commands that only read and refused "
                           "commands are passed over. `undo` can be repeated to go further back, to the very start. `undo` "
                           "itself is never taken back and there is no way to redo. When nothing is left to take back, it "
                           "is refused with `nothing_to_undo`.")


def money(cents):
    return {"ok": True, "balance": cents}


@undoing.case("undo")
def there_is_nothing_to_undo_at_the_start(run):
    assert run([UNDO, accounts(), UNDO]) == [refused("nothing_to_undo"), {"ok": True, "accounts": [row("bank", 0)]},
                                             refused("nothing_to_undo")]


@undoing.case("undo", "open", "deposit")
def undo_goes_back_to_the_very_start(run):
    given = run([ANN, deposit(5), UNDO, UNDO, UNDO, balance(), audit(), ANN, balance()])
    assert given[2:] == [OK, OK, refused("nothing_to_undo"), refused("unknown_account"), {"ok": True, "commands": []},
                         OK, money(0)]


@undoing.case("undo", "open", "deposit")
def undone_commands_are_not_brought_back(run):
    given = run([ANN, deposit(5), UNDO, deposit(2), UNDO, balance()])
    assert given[-1] == money(0)


@undoing.case("withdraw", "set_fee")
def a_withdrawal_and_its_fee_are_taken_back(run):
    given = run([ANN, deposit(100), set_fee(1000), withdraw(50), UNDO, history(), history("bank"), withdraw(10), history()])
    assert given[5:7] == [{"ok": True, "entries": [entry(1, "deposit", 100, 100)]}, {"ok": True, "entries": []}]
    assert given[-1]["entries"][1:] == [entry(2, "withdraw", -10, 90), entry(3, "fee", -1, 89)]


@undoing.case("transfer")
def a_transfer_is_taken_back_on_both_sides(run):
    given = run([ANN, BOB, deposit(9), transfer(4), UNDO, balance(), balance("bob"), history("bob")])
    assert given[-3:] == [money(9), money(0), {"ok": True, "entries": []}]


@undoing.case("freeze")
def undoing_a_repeated_freeze_keeps_the_account_frozen(run):
    given = run([ANN, deposit(1), freeze(), freeze(), UNDO, withdraw(1), UNDO, withdraw(1)])
    assert given[-3:] == [refused("frozen"), OK, {"ok": True, "balance": 0, "left": 0}]


@undoing.case("unfreeze")
def undoing_unfreeze_freezes_again(run):
    assert run([ANN, freeze(), unfreeze(), UNDO, withdraw(1)])[-1] == refused("frozen")


@undoing.case("set_limit")
def undoing_a_limit_restores_the_one_before(run):
    given = run([ANN, set_limit(3), set_limit(8), UNDO, set_limit(0)])
    assert given[-1] == {"ok": True, "before": 3}


@undoing.case("set_fee")
def undoing_a_fee_restores_the_one_before(run):
    assert run([set_fee(3), set_fee(8), UNDO, set_fee(0)])[-1] == {"ok": True, "before": 3}


@undoing.case("close")
def undoing_close_opens_the_account_again(run):
    given = run([ANN, close(), UNDO, deposit(1), accounts()])
    assert given[-2:] == [money(1), {"ok": True, "accounts": [row("bank", 0), row("ann", 1)]}]


@undoing.case("hold")
def an_undone_hold_gives_its_number_again(run):
    given = run([ANN, deposit(5), hold(5), UNDO, available(), hold(2)])
    assert given[-2:] == [{"ok": True, "available": 5}, {"ok": True, "hold": 1}]


@undoing.case("release")
def undoing_release_sets_the_money_aside_again(run):
    given = run([ANN, deposit(5), hold(5), release(), UNDO, holds()])
    assert given[-1] == {"ok": True, "holds": [held(1, 5)]}


@undoing.case("capture")
def undoing_capture_restores_money_and_hold(run):
    given = run([ANN, deposit(5), hold(3), capture(), UNDO, balance(), holds(), history()])
    assert given[-3:] == [money(5), {"ok": True, "holds": [held(1, 3)]}, {"ok": True, "entries": [entry(1, "deposit", 5, 5)]}]


@undoing.case("balance", "history", "audit", "accounts", "total", "holds", "available")
def reading_is_passed_over(run):
    given = run([ANN, deposit(5), balance(), history(), audit(), accounts(), TOTAL, holds(), available(), UNDO, balance()])
    assert given[-2:] == [OK, money(0)]


@undoing.case("undo", "open")
def refused_commands_are_passed_over(run):
    given = run([ANN, BOB, deposit(0), withdraw(1), BOB, UNDO, balance("bob"), balance()])
    assert given[-3:] == [OK, refused("unknown_account"), money(0)]


@undoing.case("batch")
def one_undo_takes_back_a_whole_batch(run):
    given = run([ANN, BOB, deposit(9), batch(transfer(4), deposit(1), hold(2)), UNDO, balance(), balance("bob"), holds(), audit()])
    assert given[-4:] == [money(9), money(0), {"ok": True, "holds": []},
                          {"ok": True, "commands": ["open", "open", "deposit"]}]


@undoing.case("batch")
def a_refused_batch_is_passed_over(run):
    assert run([ANN, batch(deposit(5), deposit(0)), UNDO, balance()])[-2:] == [OK, refused("unknown_account")]


@undoing.case("interest")
def undoing_interest_takes_it_back_everywhere(run):
    given = run([ANN, deposit(100), interest(100), UNDO, balance(), balance("bank"), history("bank")])
    assert given[-3:] == [money(100), money(0), {"ok": True, "entries": []}]


@undoing.case("next_day", "deposit")
def undoing_next_day_goes_back_a_day(run):
    given = run([NEXT_DAY, UNDO, ANN, deposit(1), history(), NEXT_DAY])
    assert given[-2:] == [{"ok": True, "entries": [entry(1, "deposit", 1, 1)]}, {"ok": True, "day": 2, "failed": []}]


@undoing.case("set_daily_limit", "withdraw", "next_day")
def undo_restores_the_daily_limit_and_what_has_left(run):
    given = run([ANN, deposit(20), daily_limit(5), daily_limit(9), UNDO, withdraw(5), UNDO, withdraw(5), NEXT_DAY, UNDO,
                 withdraw(1), daily_limit(None)])
    assert given[7] == {"ok": True, "balance": 15, "left": 15}
    assert given[-2:] == [refused("over_daily_limit"), {"ok": True, "before": 5}]


@undoing.case("schedule")
def an_undone_payment_gives_its_number_again(run):
    given = run([ANN, BOB, schedule(1), UNDO, payments(), schedule(2)])
    assert given[-2:] == [{"ok": True, "payments": []}, scheduled(1)]


@undoing.case("cancel_payment")
def undoing_a_cancel_plans_the_payment_again(run):
    given = run([ANN, BOB, schedule(1), cancel(), UNDO, payments()])
    assert given[-1] == {"ok": True, "payments": [planned_as(1, 1)]}


@undoing.case("payments")
def reading_payments_is_passed_over(run):
    assert run([ANN, payments(), UNDO, balance()])[-2:] == [OK, refused("unknown_account")]


@undoing.case("rename")
def undoing_rename_restores_the_old_name(run):
    given = run([ANN, rename(), UNDO, balance("anna"), balance(), {"do": "open", "account": "anna"}])
    assert given[-3:] == [refused("unknown_account"), money(0), OK]

@undoing.case("set_owner")
def undo_gives_the_earlier_owner_again(run):
    given = run([ANN, BOB, set_owner("Cy"), by(set_owner(None), "Cy"), UNDO, withdraw(1), UNDO, set_owner(), balance()])
    assert given[-4:] == [refused("not_allowed"), OK, {"ok": True, "before": None}, {"ok": True, "balance": 0}]


from helpers import set_minimum, UNDO, withdraw, deposit


@undoing.case("set_minimum", "undo")
def undo_takes_back_a_minimum(run):
    given = run([ANN, deposit(1), set_minimum(1), UNDO, withdraw(1)])
    assert given[-1] == {"ok": True, "balance": 0, "left": 0}


@undoing.case("split")
def undo_takes_back_all_of_a_split(run):
    given = run([ANN, BOB, deposit(5), split(5, ("bob", 1), ("bank", 1)), UNDO, balance(), balance("bob"), history("bank")])
    assert given[-3:] == [{"ok": True, "balance": 5}, {"ok": True, "balance": 0}, {"ok": True, "entries": []}]


from helpers import ANN, UNDO, line, summary, told


@undoing.case("summary")
def undo_passes_over_summary(run):
    assert run([ANN, summary(), UNDO, summary()])[-1] == told(line("bank"))
