"""The history of the accounts, and the rules about lists."""

from kit import standing, statement

from helpers import ANN, BOB, CAT, deposit, entry, history, split
from helpers import (ANN, BOB, OK, accounts, audit, balance, deposit, entry, freeze, history, refused, row, transfer, withdraw, hold, release, capture, holds, held, batch, interest,
                     NEXT_DAY, schedule, payments, planned_as)

listing = statement("history", '`{"do": "history", "account": name}` answers `{"ok": true, "entries": [...]}`: the entries '
                               "of that account as `recorded` says, oldest (lowest number) first, each "
                               '`{"number": n, "kind": text, "amount": cents, "balance": cents, "day": d}` (`day` as `entry_day` says) and nothing more. An '
                               "account without entries has an empty list. It only looks up the account and only reads.")


@listing.case()
def lists_the_entries_oldest_first(run):
    given = run([ANN, deposit(500), withdraw(200), history()])
    assert given[-1] == {"ok": True, "entries": [entry(1, "deposit", 500, 500), entry(2, "withdraw", -200, 300)]}


@listing.case()
def reading_records_nothing(run):
    given = run([ANN, history(), history(), deposit(1), history()])
    assert given[1:3] == [{"ok": True, "entries": []}] * 2
    assert given[-1]["entries"] == [entry(1, "deposit", 1, 1)]


recorded = standing("recorded", "Every change of a balance is recorded as one entry of that account, whatever command caused "
                                "it, except `undo`, which records nothing: the entries of the command it takes back are gone (`undo`). `amount` is the change in cents, negative when money leaves; `balance` is the balance "
                                "after the change; `kind` is the name of the command, unless another statement says "
                                "otherwise; `number` counts 1, 2, 3, ... over all accounts together. A command that changes "
                                "several balances writes one entry per account: first for the account the money leaves, then "
                                "for the account or accounts it reaches; a fee adds its own entries after these (`fee`). A change of zero cents is not recorded.")


@recorded.case("deposit", "withdraw")
def numbers_count_over_all_accounts(run):
    given = run([ANN, BOB, deposit(5), deposit(7, "bob"), withdraw(2), history(), history("bob")])
    assert given[-2]["entries"] == [entry(1, "deposit", 5, 5), entry(3, "withdraw", -2, 3)]
    assert given[-1]["entries"] == [entry(2, "deposit", 7, 7)]


@recorded.case("transfer")
def transfer_records_the_sender_first(run):
    given = run([BOB, ANN, deposit(9), transfer(4), history(), history("bob")])
    assert given[-2]["entries"][1:] == [entry(2, "transfer", -4, 5)]
    assert given[-1]["entries"] == [entry(3, "transfer", 4, 4)]


@recorded.case("open")
def opening_with_zero_records_nothing(run):
    given = run([ANN, history(), BOB, deposit(1, "bob"), history("bob")])
    assert given[1] == {"ok": True, "entries": []}
    assert given[-1]["entries"] == [entry(1, "deposit", 1, 1)]


@recorded.case("capture", "hold", "release")
def only_capture_records_an_entry(run):
    given = run([ANN, deposit(9), hold(2), release(), hold(3), capture(2), history()])
    assert given[-1]["entries"] == [entry(1, "deposit", 9, 9), entry(2, "capture", -3, 6)]


for reading in ("holds", "available"):
    recorded.exempt_command(reading, "it changes no balance")
for reading in ("balance", "history", "freeze", "unfreeze", "set_limit", "set_fee", "audit", "accounts", "total", "close"):
    recorded.exempt_command(reading, "it changes no balance")


highest = standing("highest_number_first", "Every list of things that have a number begins with the highest number, except "
                                           "the `entries` of `history`, which begin with the lowest.")

@highest.case("holds", "hold")
def holds_begin_with_the_highest_number(run):
    given = run([ANN, deposit(9), hold(1), hold(2), holds()])
    assert given[-1] == {"ok": True, "holds": [held(2, 2), held(1, 1)]}


for unlisted in ("hold", "release", "capture", "available"):
    highest.exempt_command(unlisted, "its answer has no list")
for unlisted in ("open", "deposit", "withdraw", "balance", "transfer", "freeze", "unfreeze", "set_limit", "set_fee", "close"):
    highest.exempt_command(unlisted, "its answer has no list")
highest.exempt_command("history", "its list is the one exception: oldest first")
highest.exempt_command("audit", "its list holds names of commands, which have no number; oldest first")
highest.exempt_command("accounts", "its list holds accounts, which have no number; see `account_order`")
highest.exempt_command("total", "its answer has no list")


first = standing("first", "Every command that only reads and whose answer has a list can carry `first`, a JSON integer (5.0 "
                          "and `true` are not) of at least 1, otherwise `bad_amount`, also when it is `null`. The list in the "
                          "answer then holds only its first so many entries, in the order the list has without `first`; a "
                          "shorter list is given whole. All else stays the same. Without `first` the whole list is given.")


@first.case("history")
def history_gives_only_the_first_entries(run):
    given = run([ANN, deposit(1), deposit(2), deposit(3), history(first=2), history(first=9)])
    every = [entry(1, "deposit", 1, 1), entry(2, "deposit", 2, 3), entry(3, "deposit", 3, 6)]
    assert given[-2:] == [{"ok": True, "entries": every[:2]}, {"ok": True, "entries": every}]


@first.case("history")
def history_refuses_bad_first(run):
    bad = [0, -1, 1.5, 2.0, True, "1", None]
    assert run([ANN, *[history(first=n) for n in bad]])[1:] == [refused("bad_amount")] * len(bad)


@first.case("audit")
def audit_gives_only_the_first_commands(run):
    given = run([ANN, deposit(1), freeze(), audit(first=2), audit(first=9)])
    assert given[-2:] == [{"ok": True, "commands": ["open", "deposit"]},
                          {"ok": True, "commands": ["open", "deposit", "freeze"]}]


@first.case("accounts")
def accounts_gives_only_the_first_accounts(run):
    given = run([BOB, ANN, accounts(first=2), accounts(first=9)])
    every = [row("bank", 0), row("ann", 0), row("bob", 0)]
    assert given[-2:] == [{"ok": True, "accounts": every[:2]}, {"ok": True, "accounts": every}]


@first.case("accounts")
def accounts_refuses_bad_first(run):
    bad = [0, -1, 1.5, 2.0, True, "1", None]
    assert run([accounts(first=n) for n in bad]) == [refused("bad_amount")] * len(bad)


@first.case("audit")
def audit_refuses_bad_first(run):
    bad = [0, -1, 1.5, 2.0, True, "1", None]
    assert run([audit(first=n) for n in bad]) == [refused("bad_amount")] * len(bad)


@first.case("holds")
def holds_gives_only_the_first_holds(run):
    given = run([ANN, deposit(9), hold(1), hold(2), hold(3), holds(first=2), holds(first=9)])
    every = [held(3, 3), held(2, 2), held(1, 1)]
    assert given[-2:] == [{"ok": True, "holds": every[:2]}, {"ok": True, "holds": every}]


@first.case("holds")
def holds_refuses_bad_first(run):
    bad = [0, -1, 1.5, 2.0, True, "1", None]
    assert run([ANN, *[holds(first=n) for n in bad]])[1:] == [refused("bad_amount")] * len(bad)


for listless in ("hold", "release", "capture"):
    first.exempt_command(listless, "it does not only read")
first.exempt_command("available", "its answer has no list")
for listless in ("open", "deposit", "withdraw", "transfer", "freeze", "unfreeze", "set_limit", "set_fee", "close"):
    first.exempt_command(listless, "it does not only read")
first.exempt_command("balance", "its answer has no list")
first.exempt_command("total", "its answer has no list")


highest.exempt_command("undo", "its answer has no list")


first.exempt_command("undo", "it does not only read")


@recorded.case("undo", "deposit")
def undo_records_nothing(run):
    given = run([ANN, deposit(5), deposit(2), {"do": "undo"}, history(), deposit(1), history()])
    assert given[-3]["entries"] == [entry(1, "deposit", 5, 5)]
    assert given[-1]["entries"] == [entry(1, "deposit", 5, 5), entry(2, "deposit", 1, 6)]


@recorded.case("batch", "deposit", "transfer")
def a_batch_records_the_entries_of_its_commands(run):
    given = run([ANN, BOB, batch(deposit(9), transfer(4)), history()])
    assert given[-1]["entries"] == [entry(1, "deposit", 9, 9), entry(2, "transfer", -4, 5)]


highest.exempt_command("batch", "its `results` have no number; they are in the order of the commands")
first.exempt_command("batch", "it does not count as only reading; the commands in it can carry `first`")


@recorded.case("interest")
def interest_records_bank_first_and_no_zero_entries(run):
    given = run([ANN, BOB, deposit(1), deposit(100, "bob"), interest(100), history(), history("bank"), history("bob")])
    assert given[-3]["entries"] == [entry(1, "deposit", 1, 1)]
    assert given[-2]["entries"] == [entry(3, "interest", -1, -1)]
    assert given[-1]["entries"][-1] == entry(4, "interest", 1, 101)


highest.exempt_command("interest", "its answer has no list")
first.exempt_command("interest", "it does not only read")


recorded.exempt_command("set_daily_limit", "it changes no balance")


highest.exempt_command("next_day", "its answer has no list")
highest.exempt_command("set_daily_limit", "its answer has no list")


first.exempt_command("next_day", "it does not only read")
first.exempt_command("set_daily_limit", "it does not only read")


@recorded.case("next_day", "schedule")
def a_planned_payment_records_like_a_transfer(run):
    given = run([BOB, ANN, deposit(9), schedule(4), history(), NEXT_DAY, history(), history("bob")])
    assert given[4]["entries"] == [entry(1, "deposit", 9, 9)]
    assert given[-2]["entries"][1:] == [entry(2, "transfer", -4, 5, day=2)]
    assert given[-1]["entries"] == [entry(3, "transfer", 4, 4, day=2)]


@highest.case("payments", "schedule")
def payments_begin_with_the_highest_number(run):
    given = run([ANN, BOB, schedule(1, 5), schedule(2, 3), payments()])
    assert given[-1] == {"ok": True, "payments": [planned_as(2, 2, 3), planned_as(1, 1, 5)]}


@first.case("payments")
def payments_gives_only_the_first_payments(run):
    given = run([ANN, BOB, schedule(1), schedule(2), schedule(3), payments(first=2), payments(first=9)])
    every = [planned_as(3, 3), planned_as(2, 2), planned_as(1, 1)]
    assert given[-2:] == [{"ok": True, "payments": every[:2]}, {"ok": True, "payments": every}]


@first.case("payments")
def payments_refuses_bad_first(run):
    bad = [0, -1, 1.5, 2.0, True, "1", None]
    assert run([payments(first=n) for n in bad]) == [refused("bad_amount")] * len(bad)


for other in ("schedule", "cancel_payment", "payments"):
    recorded.exempt_command(other, "it changes no balance")
for other in ("schedule", "cancel_payment"):
    highest.exempt_command(other, "its answer has no list")
    first.exempt_command(other, "it does not only read")


recorded.exempt_command("rename", "it changes no balance")
highest.exempt_command("rename", "its answer has no list")
first.exempt_command("rename", "it does not only read")

highest.exempt_command("set_owner", "its answer has no list")

first.exempt_command("set_owner", "its answer has no list")

recorded.exempt_command("set_owner", "it moves no money")


highest.exempt_command("set_minimum", "its answer has no list")


first.exempt_command("set_minimum", "its answer has no list")


recorded.exempt_command("set_minimum", "it moves no money")


@recorded.case("split")
def a_split_records_the_sender_first_then_in_the_order_of_to(run):
    given = run([ANN, BOB, CAT, deposit(3), split(3, ("cat", 1), ("bob", 2)), history(), history("cat"), history("bob")])
    assert [a["entries"][-1] for a in given[-3:]] == [entry(2, "split", -3, 0), entry(3, "split", 1, 1),
                                                      entry(4, "split", 2, 2)]


highest.exempt_command("split", "its `shares` are not numbered; they have the order of `to`")
first.exempt_command("split", "it does not only read")


from helpers import ANN, BOB, refused, line, summary, told


@first.case("summary")
def summary_gives_only_the_first_accounts(run):
    bad = [0, -1, 1.5, 2.0, True, "1", None]
    given = run([BOB, ANN, *[summary(first=n) for n in bad], summary(first=2), summary(first=9)])
    every = [line("bank"), line("ann"), line("bob")]
    assert given[2:] == [*[refused("bad_amount")] * len(bad), told(*every[:2]), told(*every)]


recorded.exempt_command("summary", "it changes no balance")


highest.exempt_command("summary", "its list holds accounts, which have no number; see `account_order`")
