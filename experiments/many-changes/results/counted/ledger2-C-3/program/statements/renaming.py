"""Renaming accounts."""

from kit import standing, statement

from helpers import ANN, BOB, balance, deposit, refused, rename, split, split_done
from helpers import (ANN, BOB, NEXT_DAY, OK, UNDO, accounts, audit, available, balance, batch, cancel, capture, close,
                     daily_limit, deposit, done, entry, freeze, history, hold, holds, held, interest, new_day, paid,
                     payments, planned_as, refused, release, rename, row, schedule, set_fee, set_limit, transfer,
                     unfreeze, withdraw, TOTAL)
from helpers import by, set_owner

renaming = statement("rename", '`{"do": "rename", "account": name, "name": new}` gives the account `account` the name `new` '
                               'and answers `{"ok": true}`. `account` is only looked up (`unknown_account`); `new` is a given '
                               "name (`given_names`). If an account of the new name exists, also a closed one or the renamed "
                               "account itself, it is refused with `exists`; names are compared exactly, so changing only "
                               "upper and lower case is accepted. `bank` cannot be renamed: `reserved`. A closed account "
                               "cannot be renamed (`closed`), a frozen one can. It changes no balance and is no entry of a "
                               "history. What goes with the account is under `renamed_is_the_same_account`.")


@renaming.case()
def the_account_has_only_the_new_name(run):
    given = run([ANN, deposit(5), rename(" anna\t"), balance("anna"), balance(), accounts()])
    assert given[2:] == [OK, {"ok": True, "balance": 5}, refused("unknown_account"),
                         {"ok": True, "accounts": [row("bank", 0), row("anna", 5)]}]


@renaming.case()
def a_taken_name_is_refused_also_the_own_one(run):
    given = run([ANN, BOB, rename("bob"), rename("ann"), rename(" ann "), rename("bank"), close("bob"), rename("bob"),
                 rename("Ann")])
    assert given[2:6] == [refused("exists")] * 4
    assert given[-2:] == [refused("exists"), OK]


@renaming.case()
def bank_keeps_its_name(run):
    given = run([rename("vault", "bank"), balance("bank"), balance("vault")])
    assert given == [refused("reserved"), {"ok": True, "balance": 0}, refused("unknown_account")]


same = standing("renamed_is_the_same_account",
                "A renamed account (`rename`) stays the same account: everything that belongs to it stays with it unchanged "
                "(balance, history, credit limit, frozen or not, holds, daily limit and what has left today, planned "
                "payments from and to it, and whatever commands added later keep for it), and everything that refers to "
                "it, in answers and in what is still to happen, uses the new name. The old name is then as if it had never "
                "been used: it is `unknown_account`, and `open` or `rename` can give it to an account that has nothing of "
                "the renamed one.")


@same.case("rename", "open", "history", "deposit")
def the_old_name_can_be_opened_as_a_new_account(run):
    given = run([ANN, deposit(5), set_limit(3), freeze(), daily_limit(0), rename(), ANN, balance(), history(),
                 set_limit(0), daily_limit(None), deposit(1), withdraw(1), history("anna")])
    assert given[6:9] == [OK, {"ok": True, "balance": 0}, {"ok": True, "entries": []}]
    assert given[9:11] == [{"ok": True, "before": 0}, {"ok": True, "before": None}]
    assert given[12] == {"ok": True, "balance": 0, "left": 0}
    assert given[-1]["entries"] == [entry(1, "deposit", 5, 5)]


@same.case("rename")
def it_can_be_renamed_again_and_back(run):
    given = run([ANN, deposit(5), rename(), rename("cat", "anna"), rename("ann", "cat"), balance(), accounts()])
    assert given[-2:] == [{"ok": True, "balance": 5}, {"ok": True, "accounts": [row("bank", 0), row("ann", 5)]}]


@same.case("freeze", "unfreeze", "withdraw")
def it_stays_frozen(run):
    given = run([ANN, deposit(5), freeze(), rename(), withdraw(1, "anna"), unfreeze("anna"), withdraw(1, "anna")])
    assert given[-3:] == [refused("frozen"), OK, {"ok": True, "balance": 4, "left": 4}]


@same.case("set_limit", "available")
def it_keeps_its_credit_limit(run):
    given = run([ANN, set_limit(7), rename(), available("anna"), set_limit(9, "anna")])
    assert given[-2:] == [{"ok": True, "available": 7}, {"ok": True, "before": 7}]


@same.case("set_daily_limit", "withdraw", "transfer", "next_day")
def it_keeps_its_daily_limit_and_what_has_left_today(run):
    given = run([ANN, BOB, deposit(20), daily_limit(5), withdraw(3), rename(), withdraw(3, "anna"),
                 transfer(2, "anna"), transfer(1, "anna"), NEXT_DAY, withdraw(5, "anna")])
    assert given[6:9] == [refused("over_daily_limit"), {"ok": True, "left": 15}, refused("over_daily_limit")]
    assert given[-1] == {"ok": True, "balance": 10, "left": 10}


@same.case("hold", "holds", "available", "release", "capture")
def its_holds_stay_with_it(run):
    given = run([ANN, deposit(9), hold(2), hold(3), rename(), holds("anna"), available("anna"), ANN, holds(),
                 release(1), capture(2), balance("anna"), balance()])
    assert given[5:7] == [{"ok": True, "holds": [held(2, 3), held(1, 2)]}, {"ok": True, "available": 4}]
    assert given[8] == {"ok": True, "holds": []}
    assert given[-3:] == [{"ok": True, "left": 6}, {"ok": True, "balance": 6}, {"ok": True, "balance": 0}]


@same.case("schedule", "payments", "next_day")
def planned_payments_use_the_new_name_on_both_sides(run):
    given = run([ANN, BOB, deposit(5), deposit(5, "bob"), schedule(2), schedule(1, source="bob", target="ann"),
                 rename(), ANN, payments(), NEXT_DAY, balance("anna"), balance()])
    assert given[8]["payments"] == [planned_as(2, 1, source="bob", target="anna"), planned_as(1, 2, source="anna")]
    assert given[-3:] == [new_day(2), {"ok": True, "balance": 4}, {"ok": True, "balance": 0}]


@same.case("cancel_payment", "schedule", "payments")
def its_payments_can_still_be_cancelled(run):
    given = run([ANN, BOB, schedule(1), rename(), cancel(), payments()])
    assert given[-2:] == [OK, {"ok": True, "payments": []}]


@same.case("close", "schedule", "payments")
def closing_it_ends_its_payments(run):
    given = run([ANN, BOB, schedule(1), schedule(1, source="bob", target="ann"), rename(), close("anna"), payments()])
    assert given[-2:] == [OK, {"ok": True, "payments": []}]


@same.case("interest", "history")
def it_gets_interest_under_its_new_name_in_list_order(run):
    given = run([ANN, BOB, deposit(100), deposit(100, "bob"), rename("cat"), interest(100), history("cat"), history("bob")])
    assert given[5] == paid(2)
    assert given[6]["entries"][-1] == entry(5, "interest", 1, 101)
    assert given[7]["entries"][-1] == entry(4, "interest", 1, 101)


@same.case("accounts", "total", "audit", "balance")
def lists_and_sums_count_it_once(run):
    given = run([ANN, deposit(5), rename(), accounts(), TOTAL, audit(), balance("anna")])
    assert given[-4:] == [{"ok": True, "accounts": [row("bank", 0), row("anna", 5)]}, {"ok": True, "total": 5},
                          {"ok": True, "commands": ["open", "deposit", "rename"]}, {"ok": True, "balance": 5}]


@same.case("batch", "rename")
def later_commands_of_a_batch_use_the_new_name(run):
    given = run([ANN, batch(rename(), deposit(1, "anna"), ANN), batch(rename("cat", "anna"), balance("anna")),
                 balance("anna")])
    assert given[1] == done(OK, {"ok": True, "balance": 1}, OK)
    assert given[2:] == [{"ok": False, "error": "unknown_account", "at": 1}, {"ok": True, "balance": 1}]


@same.case("undo", "rename", "payments", "holds")
def undo_gives_everything_the_old_name_again(run):
    given = run([ANN, BOB, deposit(5), hold(2), schedule(1), rename(), UNDO, holds(), payments(), balance("anna")])
    assert given[-3:] == [{"ok": True, "holds": [held(1, 2)]}, {"ok": True, "payments": [planned_as(1, 1)]},
                          refused("unknown_account")]


@same.case("set_fee", "transfer")
def a_fee_rate_belongs_to_no_account(run):
    given = run([ANN, BOB, deposit(20), set_fee(1000, "transfer"), rename(), transfer(10, "anna")])
    assert given[-1] == {"ok": True, "left": 9}

@same.case("set_owner")
def the_owner_stays_with_a_renamed_account(run):
    given = run([ANN, set_owner(), by(rename()), withdraw(1, "anna"), ANN, set_owner("Cy"), by(set_owner(None, "anna"))])
    assert given[3:] == [refused("not_allowed"), OK, {"ok": True, "before": None}, {"ok": True, "before": "Ann Lee"}]


from helpers import set_minimum


@same.case("set_minimum", "rename")
def the_minimum_goes_with_it(run):
    assert run([ANN, deposit(2), set_minimum(2), rename(), set_minimum(0, "anna")])[-1] == {"ok": True, "before": 2}


@same.case("split", "rename")
def a_split_knows_only_the_new_name(run):
    given = run([ANN, BOB, deposit(2), rename(), split(1, ("bob", 1)), split(1, ("bob", 1), source="anna"),
                 split(1, ("anna", 1), source="bob"), balance("anna")])
    assert given[4:] == [refused("unknown_account"), split_done([1], 1), split_done([1], 0), {"ok": True, "balance": 2}]


from helpers import ANN, NEXT_DAY, deposit, rename, line, summary, told


@same.case("summary")
def summary_uses_the_new_name_also_for_earlier_days(run):
    given = run([ANN, deposit(5), NEXT_DAY, rename(), ANN, summary(1)])
    assert given[-1] == told(line("bank"), line("ann"), line("anna", came_in=5, end=5))
