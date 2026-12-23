"""Holds: money set aside."""

from kit import standing, statement

from helpers import ANN, BOB, deposit, hold, refused, split, split_done
from helpers import (ANN, BOB, OK, TOTAL, accounts, audit, available, balance, capture, close, deposit, entry, freeze, held,
                     history, hold, holds, refused, release, set_fee, set_limit, transfer, unfreeze, withdraw, batch,
                     NEXT_DAY, schedule, new_day, failure)


def free(cents):
    return {"ok": True, "available": cents}


def numbered(number):
    return {"ok": True, "hold": number}


making = statement("hold", 
    '`{"do": "hold", "account": name, "amount": n}` sets n cents of the account aside and answers `{"ok": true, '
    '"hold": number}`. Holds are numbered 1, 2, 3, ... over all accounts together; only accepted holds use a '
    'number, and no number is used again after its hold ended (a hold taken back by `undo` was never made). It '
    'only looks up the account. More than balance plus credit limit minus all holds of the account (with a minimum '
    'above 0: balance minus minimum minus holds, `minimum_stays`) is refused with `insufficient`, exactly that '
    'much is accepted; there is no fee to cover, and `bank` has no such bound (`bank_is_unlimited`). It takes no '
    'money out, changes no balance and is no entry of a history; a frozen account can get holds.')


@making.case()
def holds_are_numbered_over_all_accounts(run):
    given = run([ANN, BOB, deposit(5), deposit(5, "bob"), hold(1), hold(1, "bob"), release(2), hold(1)])
    assert [given[4], given[5], given[7]] == [numbered(1), numbered(2), numbered(3)]


@making.case()
def at_most_what_is_available_can_be_held(run):
    given = run([ANN, deposit(5), set_limit(2), hold(8), hold(7), hold(1)])
    assert given[3:] == [refused("insufficient"), numbered(1), refused("insufficient")]


@making.case()
def the_balance_stays(run):
    given = run([ANN, deposit(5), hold(5), balance(), history()])
    assert given[-2:] == [{"ok": True, "balance": 5}, {"ok": True, "entries": [entry(1, "deposit", 5, 5)]}]


releasing = statement("release", '`{"do": "release", "hold": number}` ends the hold and answers `{"ok": true}`: its money '
                                 "can be used again. It changes no balance, so it also works while the account is frozen.")


@releasing.case()
def released_money_can_be_used_again(run):
    given = run([ANN, deposit(5), hold(5), withdraw(1), release(), withdraw(5)])
    assert given[3:] == [refused("insufficient"), OK, {"ok": True, "balance": 0, "left": 0}]


capturing = statement("capture", '`{"do": "capture", "hold": number}` ends the hold, takes its amount out of its account '
                                 'and answers `{"ok": true, "left": as `left` says}`. There is no fee. The entry of the '
                                 "history has the kind `capture`. The money was set aside, so it is never refused with "
                                 "`insufficient`; a frozen account refuses it (`frozen`) and the hold stays.")


@capturing.case()
def capture_takes_the_held_money(run):
    given = run([ANN, deposit(5), hold(3), capture(), balance(), holds(), available()])
    assert given[3:] == [{"ok": True, "left": 2}, {"ok": True, "balance": 2}, {"ok": True, "holds": []}, free(2)]


@capturing.case()
def capture_can_use_all_of_the_credit(run):
    given = run([ANN, set_limit(5), hold(2), hold(3), capture(), capture(2), balance()])
    assert given[-3:] == [{"ok": True, "left": 0}, {"ok": True, "left": 0}, {"ok": True, "balance": -5}]


listing = statement("holds", '`{"do": "holds", "account": name}` answers `{"ok": true, "holds": [...]}`: one '
                             '`{"hold": number, "amount": cents}` and nothing more for each hold of that account that has '
                             "not ended, highest number first (`highest_number_first`). It only looks up the account, only "
                             "reads and can carry `first` (`first`).")


@listing.case()
def lists_only_the_open_holds_of_the_account(run):
    given = run([ANN, BOB, deposit(9), deposit(9, "bob"), hold(1), hold(2, "bob"), hold(3), hold(4), release(3), holds()])
    assert given[-1] == {"ok": True, "holds": [held(4, 4), held(1, 1)]}


asking = statement("available", 
    '`{"do": "available", "account": name}` answers `{"ok": true, "available": cents}`: the amount that can still '
    'be taken out, which is the balance plus the credit limit minus all holds of the account that have not ended '
    '(with a minimum above 0: balance minus minimum minus holds, `minimum_stays`); `null` for `bank` '
    '(`bank_is_unlimited`). It only looks up the account and only reads.')


@asking.case()
def counts_balance_limit_and_holds(run):
    given = run([ANN, available(), deposit(10), set_limit(5), hold(3), hold(4), available()])
    assert [given[1], given[-1]] == [free(0), free(8)]


gone = standing("holds_count_as_gone", "Money on hold cannot be used for anything else: wherever the program decides whether "
                                       "an account has enough money, also in commands added later, the amounts of its holds "
                                       "that have not ended count as already gone. An account with such a hold cannot be "
                                       "closed (`not_empty`). Only ending the hold itself (`release`, `capture`) uses "
                                       "its money.")


@gone.case("withdraw", "transfer", "hold")
def held_money_cannot_be_taken_or_held_again(run):
    given = run([ANN, BOB, deposit(10), hold(8), withdraw(3), transfer(3), hold(3), transfer(2)])
    assert given[4:] == [*[refused("insufficient")] * 3, {"ok": True, "left": 0}]


@gone.case("set_limit", "hold")
def a_limit_cannot_cut_into_held_money(run):
    given = run([ANN, deposit(5), set_limit(5), hold(8), set_limit(2), set_limit(3)])
    assert given[-2:] == [refused("insufficient"), {"ok": True, "before": 5}]


@gone.case("close", "hold")
def an_account_with_a_hold_stays_open(run):
    assert run([ANN, set_limit(1), hold(1), close()])[-1] == refused("not_empty")


@gone.case("available", "hold")
def available_leaves_out_held_money(run):
    assert run([ANN, deposit(5), hold(2), available()])[-1] == free(3)


@gone.case("capture", "release", "hold")
def ending_a_hold_uses_only_its_own_money(run):
    given = run([ANN, deposit(5), hold(2), hold(3), capture(), available(), release(2), available()])
    assert [given[-3], given[-1]] == [free(0), free(3)]


for other in ("open", "deposit", "balance", "history", "holds", "freeze", "unfreeze", "set_fee", "audit", "accounts", "total"):
    gone.exempt_command(other, "it does not decide whether an account has enough money")


ended = standing("unknown_hold", "A command that names a hold with `hold` is refused with `unknown_hold` when no hold of "
                                 "that number exists or it has ended (by `release` or `capture`). Only a JSON integer names "
                                 "a hold: `true`, 1.0 or \"1\" name none.")

NO_HOLDS = [0, -1, 2, 1.0, True, "1", None, [1]]


@ended.case("release", "hold")
def release_needs_an_open_hold(run):
    given = run([ANN, deposit(5), hold(1), *map(release, NO_HOLDS), release(), release(), capture()])
    assert given[3:] == [*[refused("unknown_hold")] * len(NO_HOLDS), OK, *[refused("unknown_hold")] * 2]


@ended.case("capture", "hold")
def capture_needs_an_open_hold(run):
    given = run([ANN, deposit(5), hold(1), *map(capture, NO_HOLDS), capture(), capture(), release()])
    assert given[3:] == [*[refused("unknown_hold")] * len(NO_HOLDS), {"ok": True, "left": 4},
                         *[refused("unknown_hold")] * 2]


for other in ("open", "deposit", "withdraw", "balance", "transfer", "history", "freeze", "unfreeze", "set_limit", "set_fee",
              "audit", "accounts", "total", "close", "holds", "available"):
    ended.exempt_command(other, "it names no hold")
ended.exempt_command("hold", "it makes a hold and names none")


gone.exempt_command("undo", "it only restores an earlier state and decides nothing about money")


ended.exempt_command("undo", "it names no hold")


@gone.case("batch", "hold", "withdraw")
def money_held_in_a_batch_is_gone_for_its_later_commands(run):
    given = run([ANN, deposit(5), batch(hold(4), withdraw(2))])
    assert given[-1] == {"ok": False, "error": "insufficient", "at": 1}


@ended.case("batch", "release", "hold")
def a_hold_ended_in_a_batch_is_unknown_to_its_later_commands(run):
    given = run([ANN, deposit(5), hold(1), batch(release(), release()), release()])
    assert given[-2:] == [{"ok": False, "error": "unknown_hold", "at": 1}, OK]


gone.exempt_command("interest", "`bank`, which pays, has no bound; holds do not lower the balance that earns interest (`interest`)")
ended.exempt_command("interest", "it names no hold")


gone.exempt_command("set_daily_limit", "it does not decide whether an account has enough money")


ended.exempt_command("next_day", "it names no hold")
ended.exempt_command("set_daily_limit", "it names no hold")


@gone.case("next_day", "schedule", "hold")
def a_planned_payment_cannot_use_held_money(run):
    given = run([ANN, BOB, deposit(5), schedule(3), hold(3), NEXT_DAY, balance()])
    assert given[-2:] == [new_day(2, failure(1, "insufficient")), {"ok": True, "balance": 5}]


for other in ("schedule", "cancel_payment", "payments"):
    gone.exempt_command(other, "it does not decide whether an account has enough money")
    ended.exempt_command(other, "it names no hold")


gone.exempt_command("rename", "it does not decide whether an account has enough money")
ended.exempt_command("rename", "it names no hold")

gone.exempt_command("set_owner", "it does not decide whether an account has enough money")

ended.exempt_command("set_owner", "it names no hold")


from helpers import set_minimum


@gone.case("set_minimum", "hold")
def money_on_hold_cannot_be_kept_as_minimum(run):
    assert run([ANN, deposit(5), hold(1), set_minimum(5)])[-1] == refused("insufficient")


ended.exempt_command("set_minimum", "it names no hold")


@gone.case("split", "hold")
def money_on_hold_cannot_be_split(run):
    given = run([ANN, BOB, deposit(10), hold(4), split(7, ("bob", 1)), split(6, ("bob", 1))])
    assert given[-2:] == [refused("insufficient"), split_done([6], 0)]


ended.exempt_command("split", "it names no hold")


from helpers import summary


gone.exempt_command("summary", "it does not decide whether an account has enough money")


ended.exempt_command("summary", "it names no hold")
