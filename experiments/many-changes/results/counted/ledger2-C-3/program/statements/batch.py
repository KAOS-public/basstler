"""Batches: several commands as one."""

from kit import standing, statement

from helpers import ANN, BOB, balance, deposit, done, split, split_done
from helpers import (ANN, BOB, OK, TOTAL, UNDO, accounts, audit, available, balance, batch, capture, close, deposit, done,
                     entry, freeze, history, hold, holds, held, refused, release, row, set_fee, set_limit, transfer,
                     unfreeze, withdraw, interest, paid, NEXT_DAY, daily_limit,
                     schedule, cancel, payments, planned_as, scheduled, rename)
from helpers import by, set_owner


def stopped(code, at):
    return {"ok": False, "error": code, "at": at}


batching = statement("batch", '`{"do": "batch", "commands": [command, ...]}` runs the commands in order, each seeing what '
                              'those before it did, and answers `{"ok": true, "results": [...]}`: for each command, in the '
                              "same order, exactly the answer it would get alone (with its `ok`). An empty list gives an "
                              "empty `results`. When one of them is refused, no later one is run, the whole batch is refused "
                              'and changes nothing (`refusals_change_nothing`), and the answer is `{"ok": false, "error": '
                              '"<its code>", "at": <its position, starting at 0>}`; a `do` that names no command is such a '
                              "refusal with `unknown_command`. A batch is one command, also when it is empty or all its "
                              "commands only read: it never counts as only reading, `audit` lists it once as `batch` and "
                              "not the commands in it (an `audit` inside it does not yet see it), and one `undo` takes all "
                              "of it back. The history entries are those of the commands in it, each with the `kind` it has "
                              "alone.")


@batching.case()
def answers_with_the_answers_of_its_commands(run):
    given = run([batch(ANN, deposit(5), withdraw(2), balance()), batch()])
    assert given == [done(OK, {"ok": True, "balance": 5}, {"ok": True, "balance": 3, "left": 3}, {"ok": True, "balance": 3}),
                     done()]


@batching.case()
def the_first_refusal_stops_it(run):
    given = run([ANN, batch(deposit(5), withdraw(9), deposit(0)), batch(deposit(1), {"do": "destroy"}), balance()])
    assert given[1:] == [stopped("insufficient", 1), stopped("unknown_command", 1), {"ok": True, "balance": 0}]


@batching.case()
def an_audit_inside_sees_only_what_came_before(run):
    given = run([ANN, batch(deposit(1), audit())])
    assert given[-1] == done({"ok": True, "balance": 1}, {"ok": True, "commands": ["open"]})


nesting = statement("bad_command", "A `batch` whose list holds a command with `do` `batch` or `undo`, wherever it stands, is "
                                   "refused as a whole with `bad_command`, without `at`: none of its commands is run, "
                                   "whatever else is wrong with them.")


@nesting.case()
def batch_and_undo_cannot_be_inside(run):
    given = run([ANN, batch(batch()), batch(deposit(1), UNDO), batch(withdraw(9), UNDO), balance()])
    assert given[1:] == [*[refused("bad_command")] * 3, {"ok": True, "balance": 0}]


inside = standing("in_batch", "Every command except `batch` and `undo`, also every later one, can be given in a `batch`, where "
                              "it does and answers what it would alone, and what it did is taken back when the batch is "
                              "refused.")


@inside.case("batch", "undo")
def these_two_cannot_be_inside(run):
    assert run([batch(batch()), batch(UNDO)]) == [refused("bad_command")] * 2


@inside.case("open", "deposit", "withdraw", "transfer", "balance", "history")
def money_commands_work_inside(run):
    given = run([batch(ANN, BOB, deposit(5), withdraw(1), transfer(2), balance(), history("bob"))])
    assert given == [done(OK, OK, {"ok": True, "balance": 5}, {"ok": True, "balance": 4, "left": 4}, {"ok": True, "left": 2},
                          {"ok": True, "balance": 2}, {"ok": True, "entries": [entry(4, "transfer", 2, 2)]})]


@inside.case("freeze", "unfreeze", "set_limit", "set_fee", "close")
def settings_work_inside_and_are_taken_back(run):
    changes = [freeze(), unfreeze(), set_limit(3), set_fee(7), freeze(), close()]
    given = run([ANN, batch(*changes, deposit(1)), batch(*changes)])
    assert given[1] == stopped("closed", 6)
    assert given[2] == done(OK, OK, {"ok": True, "before": 0}, {"ok": True, "before": 0}, OK, OK)


@inside.case("hold", "release", "capture", "holds", "available")
def hold_commands_work_inside_and_are_taken_back(run):
    changes = [hold(2), hold(1), release(2), capture(), holds(), available()]
    given = run([ANN, deposit(5), batch(*changes, release()), batch(*changes)])
    assert given[2] == stopped("unknown_hold", 6)
    assert given[3] == done({"ok": True, "hold": 1}, {"ok": True, "hold": 2}, OK, {"ok": True, "left": 3},
                            {"ok": True, "holds": []}, {"ok": True, "available": 3})


@inside.case("audit", "accounts", "total")
def reading_commands_work_inside(run):
    given = run([batch(audit(), accounts(first=1), TOTAL)])
    assert given == [done({"ok": True, "commands": []}, {"ok": True, "accounts": [row("bank", 0)]}, {"ok": True, "total": 0})]


@inside.case("interest")
def interest_works_inside_and_is_taken_back(run):
    given = run([ANN, deposit(100), batch(interest(100), withdraw(999)), balance(), batch(interest(100), balance())])
    assert given[2:] == [stopped("insufficient", 1), {"ok": True, "balance": 100},
                         done(paid(1), {"ok": True, "balance": 101})]


@inside.case("next_day", "set_daily_limit")
def days_and_daily_limits_work_inside_and_are_taken_back(run):
    changes = [daily_limit(3), withdraw(3), NEXT_DAY, withdraw(3)]
    given = run([ANN, deposit(9), batch(*changes, withdraw(1)), batch(*changes), NEXT_DAY])
    assert given[2] == stopped("over_daily_limit", 4)
    assert given[3] == done({"ok": True, "before": None}, {"ok": True, "balance": 6, "left": 6}, {"ok": True, "day": 2, "failed": []},
                            {"ok": True, "balance": 3, "left": 3})
    assert given[4] == {"ok": True, "day": 3, "failed": []}


@inside.case("schedule", "cancel_payment", "payments")
def payment_commands_work_inside_and_are_taken_back(run):
    changes = [schedule(1), schedule(2), cancel(2), payments()]
    given = run([ANN, BOB, batch(*changes, cancel(2)), batch(*changes)])
    assert given[2] == stopped("unknown_payment", 4)
    assert given[3] == done(scheduled(1), scheduled(2), OK, {"ok": True, "payments": [planned_as(1, 1)]})


@inside.case("next_day", "schedule")
def a_day_with_payments_works_inside_and_is_taken_back(run):
    given = run([ANN, BOB, schedule(1), batch(NEXT_DAY, deposit(0)), batch(NEXT_DAY)])
    assert given[-1] == done({"ok": True, "day": 2, "failed": [{"payment": 1, "error": "insufficient"}]})


@inside.case("rename")
def renaming_works_inside_and_is_taken_back(run):
    given = run([ANN, batch(rename(), deposit(0, "anna")), batch(rename()), balance("anna")])
    assert given[1:] == [stopped("bad_amount", 1), done(OK), {"ok": True, "balance": 0}]

@inside.case("set_owner")
def an_owner_set_in_a_batch_is_taken_back_when_it_is_refused(run):
    given = run([ANN, batch(set_owner(), withdraw(1)), set_owner("Cy"), batch(by(set_owner(None), "Cy"))])
    assert given[1:] == [{"ok": False, "error": "not_allowed", "at": 1}, {"ok": True, "before": None},
                         done({"ok": True, "before": "Cy"})]


from helpers import set_minimum, batch, withdraw, deposit


@inside.case("set_minimum")
def set_minimum_in_a_batch(run):
    given = run([ANN, deposit(1), batch(set_minimum(1), withdraw(1)), batch(set_minimum(1))])
    assert given[2:] == [{"ok": False, "error": "insufficient", "at": 1}, {"ok": True, "results": [{"ok": True, "before": 0}]}]


@inside.case("split")
def a_split_works_inside_and_is_taken_back(run):
    given = run([ANN, BOB, deposit(5), batch(split(5, ("bob", 1)), split(1, ("bob", 1))), balance("bob"),
                 batch(split(5, ("bob", 1)))])
    assert given[3:] == [stopped("insufficient", 1), {"ok": True, "balance": 0}, done(split_done([5], 0))]


from helpers import batch, done, line, summary, told


@inside.case("summary")
def summary_works_in_a_batch(run):
    assert run([batch(summary())]) == [done(told(line("bank")))]
