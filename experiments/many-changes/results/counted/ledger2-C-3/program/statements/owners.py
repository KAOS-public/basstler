"""Owners of accounts, and who may give which command."""

from kit import standing, statement

from helpers import ANN, BOB, CAT, by, deposit, refused, set_owner, split, split_done
from helpers import (ANN, BOB, NEXT_DAY, OK, TOTAL, UNDO, accounts, audit, available, balance, batch, by, cancel, capture,
                     close, daily_limit, deposit, done, entry, freeze, history, hold, holds, held, interest, new_day, paid,
                     payments, planned_as, refused, release, rename, row, schedule, scheduled, set_fee, set_limit,
                     set_owner, transfer, unfreeze, withdraw)

NO = refused("not_allowed")

# Ann's account has money, a hold (1) and a planned payment to bob (1), and then gets the owner.
OWNED = [ANN, BOB, deposit(20), hold(2), schedule(1), set_owner()]


def before(value):
    return {"ok": True, "before": value}


def refused_to_others(run, command):
    """The answers to the command from nobody, another person and the owner, after checking the first two."""
    given = run([*OWNED, command, by(command, "Bob"), by(command, "ann lee"), by(command)])[len(OWNED):]
    assert given[:3] == [NO] * 3
    return given[3]


owning = statement("set_owner", '`{"do": "set_owner", "account": name, "owner": person}` gives the account the owner `person`, '
                                'a given name (`given_names`), in place of any it had; `"owner": null` removes the owner. It '
                                'answers `{"ok": true, "before": as `before` says}`, the owner until then, `null` if it had '
                                "none, which is so at the start for every account, `bank` included. It only looks up the "
                                "account; `bank` can have an owner too. A closed account is `closed`, a frozen one can get "
                                "one. An account with an owner needs that owner's permission for it (`owner_only`), one "
                                "without can be given an owner by anyone. It changes no balance and is no entry of a history.")


@owning.case()
def an_owner_can_be_given_changed_and_removed(run):
    given = run([ANN, set_owner(None), set_owner("  Ann Lee "), by(set_owner("Cy")), by(set_owner(None)),
                 by(set_owner(None), "Cy"), withdraw(1), set_owner("Cy"), history()])
    assert given[1:] == [before(None), before(None), before("Ann Lee"), NO, before("Cy"),
                         refused("insufficient"), before(None),
                         {"ok": True, "entries": []}]


@owning.case()
def bank_can_have_an_owner(run):
    given = run([set_owner(account="bank"), withdraw(1, "bank"), by(withdraw(1, "bank")), rename("x", "bank")])
    assert given[1:] == [NO, {"ok": True, "balance": -1, "left": None}, refused("reserved")]


owned = standing("owner_only", "When an account has an owner (`set_owner`), every command, also those added later, that takes "
                               "money out of it, sets its money aside, or changes anything else about it (its settings, its "
                               "name, its owner, its holds, its planned payments from it, closing it) must have `by` equal to "
                               "the owner: the same text after blanks around both are dropped (`given_by`), upper and lower "
                               "case counting. Otherwise, also without `by` (or with `null`), it is refused with "
                               "`not_allowed`. Putting money into the account and reading need no permission, so neither does "
                               "a transfer or a planned payment to it, from another account. Commands about the whole program "
                               "(`set_fee`, `interest`, `next_day`, `undo`) need none either, and planned payments need none "
                               "when their day comes, whoever owns the account then. In a `batch` each command carries its "
                               "own `by`; the `by` of the batch itself gives no permission.")


@owned.case("withdraw", "set_owner")
def only_the_owner_withdraws(run):
    assert refused_to_others(run, withdraw(1)) == {"ok": True, "balance": 19, "left": 17}


@owned.case("transfer", "set_owner")
def only_the_owner_sends(run):
    assert refused_to_others(run, transfer(1)) == {"ok": True, "left": 17}


@owned.case("hold", "set_owner")
def only_the_owner_sets_money_aside(run):
    assert refused_to_others(run, hold(1)) == {"ok": True, "hold": 2}


@owned.case("release", "set_owner")
def only_the_owner_releases(run):
    assert refused_to_others(run, release()) == OK


@owned.case("capture", "set_owner")
def only_the_owner_captures(run):
    assert refused_to_others(run, capture()) == {"ok": True, "left": 18}


@owned.case("freeze", "set_owner")
def only_the_owner_freezes(run):
    assert refused_to_others(run, freeze()) == OK


@owned.case("unfreeze", "set_owner")
def only_the_owner_unfreezes(run):
    assert refused_to_others(run, unfreeze()) == OK


@owned.case("set_limit", "set_owner")
def only_the_owner_sets_the_limit(run):
    assert refused_to_others(run, set_limit(5)) == before(0)


@owned.case("set_daily_limit", "set_owner")
def only_the_owner_sets_the_daily_limit(run):
    assert refused_to_others(run, daily_limit(5)) == before(None)


@owned.case("set_owner")
def only_the_owner_changes_the_owner(run):
    assert refused_to_others(run, set_owner("Bob")) == before("Ann Lee")


@owned.case("rename", "set_owner")
def only_the_owner_renames(run):
    assert refused_to_others(run, rename()) == OK


@owned.case("close", "set_owner")
def only_the_owner_closes(run):
    given = run([ANN, set_owner(), close(), by(close(), "Bob"), by(close())])
    assert given[2:] == [NO, NO, OK]


@owned.case("schedule", "set_owner")
def only_the_owner_plans_payments_from_it(run):
    assert refused_to_others(run, schedule(1)) == scheduled(2)


@owned.case("schedule", "set_owner")
def anyone_may_plan_a_payment_to_it(run):
    assert run([*OWNED, schedule(1, source="bob", target="ann")])[-1] == scheduled(2)


@owned.case("cancel_payment", "set_owner")
def only_the_owner_cancels_its_payments(run):
    assert refused_to_others(run, cancel()) == OK


@owned.case("cancel_payment", "schedule", "set_owner")
def the_owner_of_the_receiver_has_no_say_over_a_payment(run):
    given = run([ANN, BOB, set_owner(account="bob"), schedule(1), cancel()])
    assert given[-2:] == [scheduled(1), OK]


@owned.case("open", "deposit", "transfer", "set_owner")
def anyone_may_put_money_in(run):
    given = run([*OWNED, ANN, deposit(1), deposit(5, "bob"), transfer(1, "bob", "ann")])
    assert given[len(OWNED):] == [refused("exists"), {"ok": True, "balance": 21}, {"ok": True, "balance": 5},
                                  {"ok": True, "left": 4}]


@owned.case("balance", "history", "holds", "available", "payments", "accounts", "total", "audit", "set_owner")
def anyone_may_read(run):
    given = run([*OWNED, balance(), history(), holds(), available(), payments(), accounts(), TOTAL, audit()])
    assert all(answer["ok"] for answer in given[len(OWNED):])


@owned.case("set_fee", "interest", "next_day", "undo", "set_owner")
def the_whole_program_needs_no_permission(run):
    given = run([ANN, BOB, deposit(100, "bank"), set_owner(account="bank"), deposit(100), set_owner(), set_fee(1),
                 interest(100), NEXT_DAY, UNDO])
    assert given[-4:] == [before(0), paid(1), new_day(2), OK]


@owned.case("next_day", "schedule", "set_owner")
def planned_payments_run_without_permission(run):
    given = run([ANN, BOB, deposit(5), schedule(5), set_owner("Cy"), NEXT_DAY, balance("bob")])
    assert given[-2:] == [new_day(2), {"ok": True, "balance": 5}]


@owned.case("batch", "withdraw", "set_owner")
def in_a_batch_each_command_carries_its_own(run):
    given = run([ANN, deposit(9), set_owner(), batch(by(withdraw(1)), withdraw(1)), by(batch(withdraw(1))),
                 batch(by(withdraw(1))), batch(set_owner("Cy", "ann"))])
    assert given[3:5] == [{"ok": False, "error": "not_allowed", "at": 1}, {"ok": False, "error": "not_allowed", "at": 0}]
    assert given[5] == done({"ok": True, "balance": 8, "left": 8})
    assert given[6] == {"ok": False, "error": "not_allowed", "at": 0}


giver = standing("given_by", "Every command, also every later one, can carry the field `by`, the name of the person who gives "
                             "it. It is a given name (`given_names`): blanks around it are dropped, and if it is then empty or "
                             "longer than 12 characters the command is refused with `bad_name`, also when it needs no "
                             "permission. `null` is as no `by`. The `bad_name` of a `by` comes in the place of `bad_name` in "
                             "`error_order`; a `batch` refused for its own `by` has no `at`.")

EVERY = [ANN, deposit(1), withdraw(1), balance(), transfer(1), history(), freeze(), unfreeze(), set_limit(1), set_fee(1),
         audit(), accounts(), TOTAL, close(), hold(1), release(), capture(), holds(), available(), batch(), interest(1),
         NEXT_DAY, daily_limit(1), schedule(1), cancel(), payments(), rename(), set_owner(), UNDO]


@giver.case(*[command["do"] for command in EVERY])
def every_command_refuses_a_bad_name(run):
    given = run([BOB, *[by(command, "  ") for command in EVERY], *[by(command, "a" * 13) for command in EVERY]])
    assert given[1:] == [refused("bad_name")] * 2 * len(EVERY)


@giver.case("withdraw", "balance", "set_owner")
def blanks_are_dropped(run):
    given = run([ANN, set_owner(), by(withdraw(1), " \tAnn Lee\n"), by(balance(), "a" * 12), by(balance(), None)])
    assert given[2:] == [refused("insufficient"), {"ok": True, "balance": 0}, {"ok": True, "balance": 0}]


@giver.case("batch", "undo")
def bad_command_and_nothing_to_undo_come_first(run):
    given = run([by(UNDO, ""), by(batch(UNDO), ""), by(batch(), "")])
    assert given == [refused("nothing_to_undo"), refused("bad_command"), refused("bad_name")]


from helpers import set_minimum


@owned.case("set_minimum", "set_owner")
def only_the_owner_sets_the_minimum(run):
    given = run([ANN, set_owner(), set_minimum(0), by(set_minimum(0))])
    assert given[-2:] == [refused("not_allowed"), {"ok": True, "before": 0}]


from helpers import set_minimum


@giver.case("set_minimum")
def set_minimum_takes_a_name(run):
    assert run([ANN, by(set_minimum(0), " ")])[-1] == refused("bad_name")


@owned.case("split", "set_owner")
def only_the_owner_of_the_sender_can_split(run):
    given = run([ANN, BOB, deposit(2), set_owner(), set_owner("Cy", "bob"), split(1, ("bob", 1)),
                 by(split(1, ("bob", 1)), "Cy"), by(split(1, ("bob", 1)))])
    assert given[-3:] == [refused("not_allowed"), refused("not_allowed"), split_done([1], 1)]


@giver.case("split")
def a_split_checks_the_name_of_by(run):
    assert run([by(split(0, ("bob", 0)), " ")]) == [refused("bad_name")]


from helpers import ANN, by, refused, set_owner, line, summary, told


@owned.case("summary")
def summary_needs_no_permission(run):
    assert run([ANN, set_owner(), summary()])[-1] == told(line("bank"), line("ann"))


@giver.case("summary")
def summary_checks_the_name_of_by(run):
    given = run([by(summary(), " "), by(summary(), "a" * 13), by(summary())])
    assert given == [refused("bad_name"), refused("bad_name"), told(line("bank"))]
