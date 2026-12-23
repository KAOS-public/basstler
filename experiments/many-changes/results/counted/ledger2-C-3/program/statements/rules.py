"""Rules that hold for every command, and for the program as a whole."""

from kit import standing, statement

from helpers import ANN, BOB, CAT, balance, by, close, daily_limit, deposit, entry, freeze, history, refused, set_fee, set_owner, split, split_done, unfreeze
from helpers import (ANN, BALANCE, BOB, OK, TOTAL, accounts, audit, balance, close, deposit, entry, freeze, history, refused, row, set_fee, set_limit, transfer, unfreeze, withdraw, hold, release, capture, holds, available, held,
                     UNDO, batch, done, interest, paid,
                     NEXT_DAY, daily_limit, schedule, cancel, payments, planned_as, scheduled, new_day, failure, rename,
                     by, set_owner)

protocol = statement("protocol", "`python3 main.py` reads one JSON object per line from standard input and writes one JSON "
                                 "object per line to standard output, the answer to that command, before it reads the next "
                                 "line. It uses only the Python standard library. Every command may be assumed to have the "
                                 "fields it needs, and names to be text.")


@protocol.case()
def one_answer_per_command_in_order(run):
    assert run([ANN, ANN, BALANCE]) == [OK, refused("exists"), {"ok": True, "balance": 0}]


memory = statement("memory", "Everything is kept in memory only: a newly started program has no accounts but `bank` (`bank_account`).")


@memory.case()
def a_new_start_has_no_accounts(run):
    run([ANN])
    assert run([BALANCE]) == [refused("unknown_account")]


unknown = statement("unknown_command", 'A `do` that names no command is refused with `unknown_command`, whatever else '
                                       "is wrong with the line.")


@unknown.case()
def unknown_command_comes_first(run):
    assert run([{"do": "destroy", "account": "", "amount": 0}]) == [refused("unknown_command")]


@unknown.case()
def do_that_is_not_text_is_unknown(run):
    assert run([{"do": ["open"]}]) == [refused("unknown_command")]


answers = standing("answers", 'An accepted command answers `{"ok": true}` plus exactly the fields its statement names. A '
                              'refused command answers `{"ok": false, "error": "<code>"}` and nothing more, except that a '
                              "`batch` refused because of one of its commands also has `at` (`batch`).")


@answers.case("open", "deposit", "withdraw", "balance")
def answers_have_exactly_their_fields(run):
    given = run([ANN, deposit(2), withdraw(1), BALANCE])
    assert given == [OK, {"ok": True, "balance": 2}, {"ok": True, "balance": 1, "left": 1}, {"ok": True, "balance": 1}]


@answers.case("open", "deposit", "withdraw", "balance")
def refusals_have_only_the_error(run):
    given = run([{"do": "open", "account": ""}, deposit(1), withdraw(1), BALANCE])
    assert given == [refused("bad_name"), *[refused("unknown_account")] * 3]


@answers.case("transfer")
def transfer_answers_have_exactly_their_fields(run):
    given = run([ANN, BOB, deposit(2), transfer(1), transfer(9)])
    assert given[3:] == [{"ok": True, "left": 1}, refused("insufficient")]


@answers.case("freeze", "unfreeze")
def freezing_answers_have_exactly_their_fields(run):
    given = run([ANN, freeze(), unfreeze(), freeze("bob"), unfreeze("bob")])
    assert given[1:] == [OK, OK, *[refused("unknown_account")] * 2]


@answers.case("close")
def close_answers_have_exactly_their_fields(run):
    given = run([ANN, close("bank"), close("bob"), close(), close()])
    assert given[1:] == [refused("reserved"), refused("unknown_account"), OK, refused("closed")]


@answers.case("set_limit")
def limit_answers_have_exactly_their_fields(run):
    given = run([ANN, set_limit(1), set_limit(-1)])
    assert given[1:] == [{"ok": True, "before": 0}, refused("bad_amount")]


@answers.case("set_fee")
def fee_answers_have_exactly_their_fields(run):
    assert run([set_fee(1), set_fee(-1)]) == [{"ok": True, "before": 0}, refused("bad_amount")]


@answers.case("audit")
def audit_answers_have_exactly_their_fields(run):
    assert run([audit(), audit(first=0)]) == [{"ok": True, "commands": []}, refused("bad_amount")]


@answers.case("history")
def history_answers_have_exactly_their_fields(run):
    assert run([ANN, history(), history("bob")])[1:] == [{"ok": True, "entries": []}, refused("unknown_account")]


@answers.case("accounts", "total")
def list_and_total_answers_have_exactly_their_fields(run):
    given = run([accounts(), TOTAL, accounts(first=0)])
    assert given == [{"ok": True, "accounts": [row("bank", 0)]}, {"ok": True, "total": 0}, refused("bad_amount")]


money = standing("amounts", "All money is in whole cents. An `amount` must be a JSON integer (written without fraction or "
                            "exponent, so 5.0 is not one; `true` is not a number) of at least 1, otherwise `bad_amount`. "
                            "The exceptions are the `amount` of `set_daily_limit`, which may also be 0 or `null` (`set_daily_limit`), "
                            "and that of `set_minimum`, which may also be 0 (`set_minimum`).")

BAD_AMOUNTS = [0, -1, 1.5, 5.0, True, "5", None]


@money.case("deposit")
def deposit_refuses_bad_amounts(run):
    assert run([ANN, *map(deposit, BAD_AMOUNTS)])[1:] == [refused("bad_amount")] * len(BAD_AMOUNTS)


@money.case("withdraw")
def withdraw_refuses_bad_amounts(run):
    assert run([ANN, deposit(9), *map(withdraw, BAD_AMOUNTS)])[2:] == [refused("bad_amount")] * len(BAD_AMOUNTS)


@money.case("transfer")
def transfer_refuses_bad_amounts(run):
    assert run([ANN, BOB, deposit(9), *map(transfer, BAD_AMOUNTS)])[3:] == [refused("bad_amount")] * len(BAD_AMOUNTS)


for amountless in ("freeze", "unfreeze"):
    money.exempt_command(amountless, "it takes no amount")
@money.case("hold")
def hold_refuses_bad_amounts(run):
    assert run([ANN, deposit(9), *map(hold, BAD_AMOUNTS)])[2:] == [refused("bad_amount")] * len(BAD_AMOUNTS)


for amountless in ("release", "capture", "holds", "available"):
    money.exempt_command(amountless, "it takes no amount")
money.exempt_command("set_limit", "it takes no `amount`; `limit` is under `credit_limit`")
money.exempt_command("set_fee", "it takes no `amount`; `rate` is under `set_fee`")
money.exempt_command("open", "it takes no amount")
money.exempt_command("close", "it takes no amount")
money.exempt_command("balance", "it takes no amount")
money.exempt_command("history", "it takes no amount; `first` is under `first`")
money.exempt_command("audit", "it takes no amount; `first` is under `first`")
money.exempt_command("accounts", "it takes no amount; `first` is under `first`")
money.exempt_command("total", "it takes no amount")


names = standing("given_names", "Wherever a command gives a name to something or someone, blanks (all whitespace) around "
                                "the name are dropped, and a name that is then empty or longer than 12 characters is "
                                "refused with `bad_name`. A command that only looks up an account gives no name.")


@names.case("open")
def open_drops_blanks(run):
    padded = {"do": "open", "account": " \t ann \n"}
    assert run([padded, BALANCE, ANN]) == [OK, {"ok": True, "balance": 0}, refused("exists")]


@names.case("open")
def open_limits_the_length_after_dropping_blanks(run):
    opens = [{"do": "open", "account": a} for a in ["", "   ", "a" * 13, "  " + "é" * 12 + "  ", "b"]]
    assert run(opens) == [*[refused("bad_name")] * 3, OK, OK]


for looking in ("deposit", "withdraw", "balance", "transfer", "history", "freeze", "unfreeze", "set_limit"):
    names.exempt_command(looking, "it only looks up an account")
for looking in ("hold", "holds", "available"):
    names.exempt_command(looking, "it only looks up an account")
for nameless in ("release", "capture"):
    names.exempt_command(nameless, "it gives no name")
names.exempt_command("close", "it only looks up an account")
names.exempt_command("audit", "it gives no name")
names.exempt_command("set_fee", "it gives no name")
names.exempt_command("accounts", "it gives no name")
names.exempt_command("total", "it gives no name")


lookups = standing("lookups", "A command that only looks up an account takes the name exactly as written (blanks are not "
                              "dropped). An account that does not exist is `unknown_account`, whatever its name looks "
                              "like; such a command never answers `bad_name`.")

NO_ACCOUNTS = ["bob", "", "a" * 13, " ann "]


@lookups.case("deposit")
def deposit_looks_up(run):
    given = run([ANN, *[deposit(1, a) for a in NO_ACCOUNTS]])
    assert given[1:] == [refused("unknown_account")] * len(NO_ACCOUNTS)


@lookups.case("withdraw")
def withdraw_looks_up(run):
    given = run([ANN, *[withdraw(1, a) for a in NO_ACCOUNTS]])
    assert given[1:] == [refused("unknown_account")] * len(NO_ACCOUNTS)


@lookups.case("balance")
def balance_looks_up(run):
    given = run([ANN, *[{"do": "balance", "account": a} for a in NO_ACCOUNTS]])
    assert given[1:] == [refused("unknown_account")] * len(NO_ACCOUNTS)


@lookups.case("transfer")
def transfer_looks_up_both_accounts(run):
    sources = [transfer(1, a, "ann") for a in NO_ACCOUNTS if a != "bob"]
    targets = [transfer(1, "ann", a) for a in NO_ACCOUNTS]
    given = run([ANN, deposit(5), *sources, *targets])
    assert given[2:] == [refused("unknown_account")] * len(sources + targets)


@lookups.case("history")
def history_looks_up(run):
    given = run([ANN, *[history(a) for a in NO_ACCOUNTS]])
    assert given[1:] == [refused("unknown_account")] * len(NO_ACCOUNTS)


@lookups.case("freeze", "unfreeze")
def freezing_looks_up(run):
    given = run([ANN, *[freeze(a) for a in NO_ACCOUNTS], *[unfreeze(a) for a in NO_ACCOUNTS]])
    assert given[1:] == [refused("unknown_account")] * 2 * len(NO_ACCOUNTS)


@lookups.case("set_limit")
def set_limit_looks_up(run):
    given = run([ANN, *[set_limit(1, a) for a in NO_ACCOUNTS]])
    assert given[1:] == [refused("unknown_account")] * len(NO_ACCOUNTS)


@lookups.case("close")
def close_looks_up(run):
    given = run([ANN, *[close(a) for a in NO_ACCOUNTS], close(" bank ")])
    assert given[1:] == [refused("unknown_account")] * (len(NO_ACCOUNTS) + 1)


@lookups.case("hold", "holds", "available")
def hold_commands_look_up(run):
    looking = [each(a) for each in (holds, available) for a in NO_ACCOUNTS] + [hold(1, a) for a in NO_ACCOUNTS]
    assert run([ANN, *looking])[1:] == [refused("unknown_account")] * len(looking)


for nameless in ("release", "capture"):
    lookups.exempt_command(nameless, "it names a hold, not an account")
lookups.exempt_command("open", "it gives a name")
lookups.exempt_command("audit", "it names no account")
lookups.exempt_command("set_fee", "it names no account")
lookups.exempt_command("accounts", "it names no account")
lookups.exempt_command("total", "it names no account")


order = standing("error_order", "When several errors apply to one command, the answer is the one that comes first in: "
                                "`unknown_command`, `nothing_to_undo`, `bad_command`, `bad_name`, `bad_amount`, `bad_day`, `unknown_account`, `unknown_hold`, `unknown_payment`, `exists`, `reserved`, `same_account`, `closed`, `not_allowed`, `frozen`, `not_empty`, `over_daily_limit`, `insufficient`. "
                                "A new error gets its place in this order from the requirement that brings it.")


@order.case("deposit")
def deposit_checks_amount_before_account(run):
    assert run([deposit(0, "bob")]) == [refused("bad_amount")]


@order.case("withdraw")
def withdraw_checks_amount_before_account(run):
    assert run([withdraw(0, "bob")]) == [refused("bad_amount")]


@order.case("transfer")
def transfer_errors_come_in_order(run):
    given = run([ANN, transfer(0, "bob", "bob"), transfer(1, "bob", "bob"), transfer(1, "ann", "ann")])
    assert given[1:] == [refused("bad_amount"), refused("unknown_account"), refused("same_account")]


@order.case("set_limit")
def set_limit_checks_limit_before_account(run):
    assert run([set_limit(-1, "bob"), set_limit(0, "bob")]) == [refused("bad_amount"), refused("unknown_account")]


@order.case("history")
def history_checks_first_before_account(run):
    assert run([history("bob", first=0)]) == [refused("bad_amount")]


@order.case("withdraw", "freeze")
def withdraw_says_frozen_before_insufficient(run):
    given = run([ANN, freeze(), withdraw(1), withdraw(0)])
    assert given[2:] == [refused("frozen"), refused("bad_amount")]


@order.case("transfer", "freeze")
def transfer_says_frozen_after_same_account_and_before_insufficient(run):
    given = run([ANN, BOB, freeze("bob"), transfer(1, "bob", "ann"), transfer(1, "bob", "bob"),
                 transfer(1, "bob", "cat")])
    assert given[3:] == [refused("frozen"), refused("same_account"), refused("unknown_account")]


@order.case("deposit", "freeze")
def deposit_checks_amount_before_frozen(run):
    assert run([ANN, freeze(), deposit(0)])[-1] == refused("bad_amount")


@order.case("close", "freeze")
def close_says_reserved_before_the_balance_counts(run):
    given = run([deposit(1, "bank"), freeze("bank"), close("bank")])
    assert given[-1] == refused("reserved")


@order.case("transfer", "close", "freeze")
def transfer_says_closed_after_same_account_and_before_frozen(run):
    given = run([ANN, BOB, freeze("bob"), close(), transfer(1, "bob", "ann"), transfer(1), transfer(1, "ann", "ann"),
                 transfer(1, "ann", "cat"), transfer(0)])
    assert given[4:] == [refused("closed"), refused("closed"), refused("same_account"), refused("unknown_account"),
                         refused("bad_amount")]


@order.case("deposit", "withdraw", "set_limit", "close", "freeze")
def closed_comes_after_amount_and_before_frozen_and_insufficient(run):
    given = run([ANN, freeze(), close(), deposit(1), withdraw(1), deposit(0), withdraw(0), set_limit(-1)])
    assert given[3:] == [*[refused("closed")] * 2, *[refused("bad_amount")] * 3]


@order.case("hold", "close")
def hold_errors_come_in_order(run):
    given = run([ANN, hold(0, "bob"), hold(1, "bob"), hold(1), close(), hold(1), hold(0)])
    assert given[1:] == [refused("bad_amount"), refused("unknown_account"), refused("insufficient"), OK,
                         refused("closed"), refused("bad_amount")]


@order.case("holds", "close")
def holds_checks_first_before_account_and_closed(run):
    given = run([ANN, close(), holds("bob", first=0), holds(first=0), holds()])
    assert given[2:] == [refused("bad_amount"), refused("bad_amount"), refused("closed")]


@order.case("capture", "freeze")
def capture_says_unknown_hold_before_frozen(run):
    given = run([ANN, deposit(1), hold(1), freeze(), capture(2), capture()])
    assert given[-2:] == [refused("unknown_hold"), refused("frozen")]


order.exempt_command("release", "it has only one error, unknown_hold")
order.exempt_command("available", "it has only the errors unknown_account and closed, which cannot both apply")
for single in ("freeze", "unfreeze"):
    order.exempt_command(single, "it has only the errors unknown_account and closed, which cannot both apply")
order.exempt_command("open", "its errors, bad_name and exists, cannot both apply: no account has a bad name")
order.exempt_command("balance", "it has only one error, unknown_account")
order.exempt_command("audit", "it has only one error, bad_amount")
order.exempt_command("set_fee", "it has only one error, bad_amount")
order.exempt_command("accounts", "it has only one error, bad_amount")
order.exempt_command("total", "it has no error of its own")


unchanged = standing("refusals_change_nothing", "A refused command changes nothing at all: no balance, no account, no "
                                              "entry of a history and not the number of the next entry.")


@unchanged.case("open")
def refused_open_keeps_the_money(run):
    assert run([ANN, deposit(3), ANN, BALANCE])[-1] == {"ok": True, "balance": 3}


@unchanged.case("deposit", "withdraw")
def refused_money_commands_keep_the_balance(run):
    assert run([ANN, deposit(3), deposit(-1), withdraw(4), withdraw(True), BALANCE])[-1] == {"ok": True, "balance": 3}


@unchanged.case("balance", "deposit")
def refused_lookup_opens_no_account(run):
    bob = {"do": "balance", "account": "bob"}
    assert run([bob, deposit(1, "bob"), bob])[-1] == refused("unknown_account")


@unchanged.case("transfer")
def refused_transfer_moves_nothing(run):
    refusals = [transfer(4), transfer(0), transfer(1, "ann", "ann"), transfer(1, "ann", "cat"), transfer(1, "cat", "bob")]
    given = run([ANN, BOB, deposit(3), *refusals, BALANCE, balance("bob"), balance("cat")])
    assert given[-3:] == [{"ok": True, "balance": 3}, {"ok": True, "balance": 0}, refused("unknown_account")]


@unchanged.case("open", "deposit", "withdraw", "transfer", "history")
def refusals_record_nothing_and_use_no_number(run):
    refusals = [ANN, deposit(0), withdraw(4), transfer(4), transfer(1, "ann", "ann"), history(first=0)]
    given = run([ANN, BOB, deposit(3), *refusals, deposit(1, "bob"), history(), history("bob")])
    assert given[-2]["entries"] == [entry(1, "deposit", 3, 3)]
    assert given[-1]["entries"] == [entry(2, "deposit", 1, 1)]


@unchanged.case("freeze", "unfreeze")
def refused_freezing_opens_no_account(run):
    given = run([freeze(), unfreeze(), BALANCE, ANN, deposit(1)])
    assert given == [*[refused("unknown_account")] * 3, OK, {"ok": True, "balance": 1}]


@unchanged.case("set_limit")
def refused_limit_stays_as_it_was(run):
    given = run([ANN, set_limit(9), withdraw(4), set_limit(3), set_limit(-1), set_limit(1, "bob"), set_limit(9),
                 {"do": "balance", "account": "bob"}])
    assert given[-2:] == [{"ok": True, "before": 9}, refused("unknown_account")]


@unchanged.case("set_fee")
def refused_fee_stays_as_it_was(run):
    assert run([set_fee(9), set_fee(-1), set_fee(9)])[-1] == {"ok": True, "before": 9}


@unchanged.case("audit")
def refused_audit_changes_nothing(run):
    given = run([ANN, deposit(3), audit(first=0), BALANCE, audit()])
    assert given[-2:] == [{"ok": True, "balance": 3}, {"ok": True, "commands": ["open", "deposit"]}]


@unchanged.case("accounts")
def refused_accounts_changes_nothing(run):
    given = run([ANN, deposit(3), accounts(first=0), accounts(), audit()])
    assert given[-2:] == [{"ok": True, "accounts": [row("bank", 0), row("ann", 3)]},
                          {"ok": True, "commands": ["open", "deposit"]}]


@unchanged.case("close")
def refused_close_leaves_the_account_open(run):
    given = run([ANN, deposit(3), close(), deposit(1), accounts(), audit()])
    assert given[2:4] == [refused("not_empty"), {"ok": True, "balance": 4}]
    assert given[-2:] == [{"ok": True, "accounts": [row("bank", 0), row("ann", 4)]},
                          {"ok": True, "commands": ["open", "deposit", "deposit"]}]


@unchanged.case("hold", "holds", "available")
def refused_hold_sets_nothing_aside_and_uses_no_number(run):
    given = run([ANN, deposit(3), hold(4), hold(0), hold(1, "bob"), holds(first=0), available("bob"), available(),
                 hold(1), holds()])
    assert given[-3:] == [{"ok": True, "available": 3}, {"ok": True, "hold": 1},
                          {"ok": True, "holds": [held(1, 1)]}]


@unchanged.case("release", "capture")
def refused_ending_keeps_the_hold(run):
    given = run([ANN, deposit(3), hold(2), release(2), capture(True), freeze(), capture(), holds(), unfreeze(),
                 capture(), history()])
    assert given[7] == {"ok": True, "holds": [held(1, 2)]}
    assert given[-1]["entries"] == [entry(1, "deposit", 3, 3), entry(2, "capture", -2, 1)]


unchanged.exempt_command("total", "it is never refused")


left = standing("left", "Every accepted command that takes money out of an account answers with `left`, in addition to its "
                        "other fields: how much money could still be taken out of that account after the command, in whole "
                        "cents. That is its balance plus any credit, less any money that rules set aside or keep in it; for `bank` "
                        "it is `null` (`bank_is_unlimited`). "
                        "Fees and limits per day do not change `left`. There is no credit and no money set aside or kept "
                        "unless another statement says so. `undo` is no command that takes money out in this sense: it answers "
                        "without `left` (`undo`). Nor is `batch`: it answers without `left` of its own, the answers in its "
                        "`results` have theirs (`batch`). Nor is `next_day`: it answers without `left`, also when its planned payments take "
                        "money out (`planned_payments_run`).")


@left.case("withdraw")
def withdraw_says_what_is_left(run):
    assert run([ANN, deposit(10), withdraw(3)])[-1]["left"] == 7


@left.case("transfer")
def transfer_says_what_is_left_to_the_sender(run):
    assert run([ANN, BOB, deposit(50, "bob"), deposit(10), transfer(3)])[-1]["left"] == 7


@left.case("withdraw", "transfer", "hold")
def money_on_hold_is_not_left(run):
    given = run([ANN, BOB, deposit(10), hold(4), withdraw(1), transfer(2)])
    assert [a["left"] for a in given[-2:]] == [5, 3]


@left.case("capture", "hold")
def capture_says_what_is_left(run):
    given = run([ANN, deposit(10), set_limit(5), hold(4), hold(3), capture()])
    assert given[-1] == {"ok": True, "left": 8}


for keeping in ("release", "holds", "available"):
    left.exempt_command(keeping, "it takes no money out of an account")
for keeping in ("open", "deposit", "balance", "history", "freeze", "unfreeze", "set_limit", "set_fee", "audit", "accounts", "total", "close"):
    left.exempt_command(keeping, "it takes no money out of an account")


rounding = standing("rounding", "When the program has to work out a part of an amount, it rounds to whole cents against "
                                "the holder of the account: what the holder gets is rounded down (toward less), what the "
                                "holder has to pay is rounded up (toward more). An exact number of cents stays as it is. "
                                "The only exception: the cents that rounding down the shares of a `split` leaves over are "
                                "given out again (`split_shares`).")

@rounding.case("withdraw", "set_fee")
def withdraw_fee_is_rounded_up(run):
    # 0.5 % of 1 and of 201 cents is no whole number; of 200 cents it is exactly 1
    given = run([ANN, deposit(1000), set_fee(50), withdraw(1), withdraw(200), withdraw(201)])
    assert [a["balance"] for a in given[3:]] == [998, 797, 594]


@rounding.case("transfer", "set_fee")
def transfer_fee_is_rounded_up(run):
    given = run([ANN, BOB, deposit(10), set_fee(1, "transfer"), transfer(1)])
    assert given[-1] == {"ok": True, "left": 8}


for whole in ("hold", "release", "capture", "holds", "available"):
    rounding.exempt_command(whole, "it works out no part of an amount")
for whole in ("open", "deposit", "balance", "history", "freeze", "unfreeze", "set_limit", "audit", "accounts", "total", "close"):
    rounding.exempt_command(whole, "it works out no part of an amount")


frozen = standing("frozen", "While an account is frozen, no command may take money out of it: a command that would is "
                            "refused with `frozen`, also when the account it would reach is not frozen. Money can reach "
                            "a frozen account by every command, also commands added later, as if it was not frozen: "
                            "`deposit`, `transfer` to it, `interest` (it gets its share) and a fee to a frozen `bank`; "
                            "such a command is never refused because the account the money reaches is frozen. Everything "
                            "that takes no money out works as without freezing. After `unfreeze` money can be taken out "
                            "again. `interest` takes its money out of `bank`, so a frozen `bank` refuses it when it would "
                            "pay anything. A planned payment out of a frozen account is dropped and listed in `failed` of "
                            "`next_day` with `frozen`, while `next_day` is accepted (`planned_payments_run`).")


@frozen.case("deposit", "withdraw", "freeze", "unfreeze")
def money_comes_in_but_not_out_until_unfrozen(run):
    given = run([ANN, deposit(5), freeze(), deposit(1), withdraw(1), BALANCE, unfreeze(), withdraw(1)])
    assert given[3:6] == [{"ok": True, "balance": 6}, refused("frozen"), {"ok": True, "balance": 6}]
    assert given[-1] == {"ok": True, "balance": 5, "left": 5}


@frozen.case("transfer", "freeze")
def frozen_account_receives_but_does_not_send(run):
    bob = [BOB, deposit(5, "bob"), freeze("bob")]
    given = run([ANN, deposit(5), *bob, transfer(1), transfer(1, "bob", "ann"), BALANCE, balance("bob"), history("bob")])
    assert given[-5:-3] == [{"ok": True, "left": 4}, refused("frozen")]
    assert given[-3:-1] == [{"ok": True, "balance": 4}, {"ok": True, "balance": 6}]
    assert given[-1]["entries"] == [entry(2, "deposit", 5, 5), entry(4, "transfer", 1, 6)]


@frozen.case("withdraw", "transfer", "set_fee", "freeze")
def fees_reach_a_frozen_bank(run):
    given = run([ANN, BOB, deposit(100), set_fee(1000), set_fee(1000, "transfer"), freeze("bank"), withdraw(10),
                 transfer(10), balance("bank"), withdraw(1, "bank")])
    assert given[-4:] == [{"ok": True, "balance": 89, "left": 89}, {"ok": True, "left": 78},
                          {"ok": True, "balance": 2}, refused("frozen")]


@frozen.case("next_day", "schedule", "freeze")
def a_planned_payment_reaches_a_frozen_account(run):
    given = run([ANN, BOB, deposit(5), schedule(5), freeze("bob"), NEXT_DAY, balance("bob")])
    assert given[-2:] == [new_day(2), {"ok": True, "balance": 5}]


@frozen.case("open", "balance", "history", "freeze")
def all_else_stays_possible(run):
    given = run([ANN, deposit(5), freeze(), ANN, BALANCE, history(), BOB])
    assert given[3:] == [refused("exists"), {"ok": True, "balance": 5},
                         {"ok": True, "entries": [entry(1, "deposit", 5, 5)]}, OK]


@frozen.case("transfer", "freeze")
def others_can_still_transfer(run):
    cat = {"do": "open", "account": "cat"}
    given = run([ANN, BOB, cat, deposit(5, "bob"), freeze(), transfer(2, "bob", "cat")])
    assert given[-1] == {"ok": True, "left": 3}


@frozen.case("set_limit", "freeze", "withdraw")
def limit_can_be_set_while_frozen(run):
    given = run([ANN, freeze(), set_limit(5), withdraw(1), unfreeze(), withdraw(5)])
    assert given[2:4] == [{"ok": True, "before": 0}, refused("frozen")]
    assert given[-1] == {"ok": True, "balance": -5, "left": 0}


@frozen.case("close", "freeze")
def a_frozen_account_can_be_closed(run):
    assert run([ANN, freeze(), close()])[-1] == OK


@frozen.case("close", "freeze")
def closing_a_frozen_account_with_money_says_not_empty(run):
    assert run([ANN, deposit(1), freeze(), close()])[-1] == refused("not_empty")


@frozen.case("set_fee", "freeze")
def fees_can_be_set_while_bank_is_frozen(run):
    assert run([freeze("bank"), set_fee(5)])[-1] == {"ok": True, "before": 0}


@frozen.case("audit", "freeze")
def audit_works_while_frozen(run):
    assert run([ANN, freeze(), audit()])[-1] == {"ok": True, "commands": ["open", "freeze"]}


@frozen.case("accounts", "total", "freeze")
def accounts_and_total_include_frozen_accounts(run):
    given = run([ANN, deposit(5), freeze(), accounts(), TOTAL])
    assert given[-2:] == [{"ok": True, "accounts": [row("bank", 0), row("ann", 5)]}, {"ok": True, "total": 5}]


@frozen.case("hold", "release", "holds", "available", "freeze")
def holds_can_be_made_read_and_released_while_frozen(run):
    given = run([ANN, deposit(5), freeze(), hold(2), holds(), available(), release(), available()])
    assert given[3:] == [{"ok": True, "hold": 1}, {"ok": True, "holds": [held(1, 2)]}, {"ok": True, "available": 3},
                         OK, {"ok": True, "available": 5}]


@frozen.case("capture", "freeze", "unfreeze")
def capture_waits_until_unfrozen(run):
    given = run([ANN, deposit(5), hold(2), freeze(), capture(), BALANCE, unfreeze(), capture()])
    assert given[4:6] == [refused("frozen"), {"ok": True, "balance": 5}]
    assert given[-1] == {"ok": True, "left": 3}


@answers.case("hold", "release", "capture", "holds", "available")
def hold_answers_have_exactly_their_fields(run):
    given = run([ANN, deposit(5), hold(2), holds(), available(), release(), release(), hold(2), capture(2), capture(2)])
    assert given[2:] == [{"ok": True, "hold": 1}, {"ok": True, "holds": [held(1, 2)]}, {"ok": True, "available": 3},
                         OK, refused("unknown_hold"), {"ok": True, "hold": 2}, {"ok": True, "left": 3},
                         refused("unknown_hold")]


money.exempt_command("undo", "it takes no amount")


names.exempt_command("undo", "it gives no name")


lookups.exempt_command("undo", "it names no account")


@order.case("undo")
def undo_has_only_its_own_error(run):
    assert run([{"do": "undo", "account": "", "amount": 0}]) == [refused("nothing_to_undo")]


@answers.case("undo")
def undo_answers_have_exactly_their_fields(run):
    assert run([ANN, {"do": "undo"}, {"do": "undo"}])[1:] == [OK, refused("nothing_to_undo")]


@unchanged.case("undo")
def refused_undo_changes_nothing(run):
    given = run([{"do": "undo"}, ANN, deposit(3), history()])
    assert given[-1]["entries"] == [entry(1, "deposit", 3, 3)]


@left.case("undo", "deposit")
def undo_says_nothing_about_what_is_left(run):
    assert run([ANN, deposit(5), {"do": "undo"}])[-1] == OK


rounding.exempt_command("undo", "it works out no part of an amount; it restores an earlier state")


@frozen.case("undo", "freeze")
def undo_takes_back_the_freezing_before_anything_older(run):
    given = run([ANN, deposit(5), freeze(), {"do": "undo"}, {"do": "undo"}, balance()])
    assert given[-3:] == [OK, OK, {"ok": True, "balance": 0}]


def batch_refused(code, at):
    return {"ok": False, "error": code, "at": at}


@answers.case("batch", "deposit")
def batch_answers_have_exactly_their_fields(run):
    given = run([ANN, batch(deposit(2)), batch(deposit(0)), batch(UNDO)])
    assert given[1:] == [done({"ok": True, "balance": 2}), batch_refused("bad_amount", 0), refused("bad_command")]


money.exempt_command("batch", "it takes no amount itself; the commands in it check theirs (`in_batch`)")
names.exempt_command("batch", "it gives no name itself; the commands in it do (`in_batch`)")
lookups.exempt_command("batch", "it names no account itself; the commands in it do (`in_batch`)")


@order.case("batch", "undo")
def bad_command_comes_before_the_errors_of_the_commands(run):
    given = run([batch(deposit(0), UNDO), batch({"do": "destroy"}, batch()), UNDO])
    assert given == [refused("bad_command"), refused("bad_command"), refused("nothing_to_undo")]


@unchanged.case("batch", "open", "deposit", "hold", "set_fee", "freeze")
def a_refused_batch_changes_nothing(run):
    refusal = batch(BOB, deposit(5), hold(1), set_fee(9), freeze(), withdraw(99))
    given = run([ANN, deposit(3), refusal, balance("bob"), holds(), set_fee(0), history(), audit(), deposit(1), hold(1),
                 history()])
    assert given[2:8] == [batch_refused("frozen", 5), refused("unknown_account"), {"ok": True, "holds": []},
                          {"ok": True, "before": 0}, {"ok": True, "entries": [entry(1, "deposit", 3, 3)]},
                          {"ok": True, "commands": ["open", "deposit", "set_fee"]}]
    assert given[-2] == {"ok": True, "hold": 1}
    assert given[-1]["entries"][-1] == entry(2, "deposit", 1, 4)


@left.case("batch", "withdraw")
def a_batch_says_what_is_left_only_in_its_results(run):
    given = run([ANN, deposit(5), batch(withdraw(2))])
    assert given[-1] == done({"ok": True, "balance": 3, "left": 3})


rounding.exempt_command("batch", "it works out no part of an amount itself; the commands in it do as alone (`in_batch`)")


@frozen.case("batch", "freeze", "deposit", "withdraw")
def a_batch_can_bring_money_to_a_frozen_account_but_not_take_it(run):
    given = run([ANN, batch(freeze(), deposit(2)), batch(deposit(1), withdraw(1)), balance()])
    assert given[1:] == [done(OK, {"ok": True, "balance": 2}), batch_refused("frozen", 1), {"ok": True, "balance": 2}]


@answers.case("interest")
def interest_answers_have_exactly_their_fields(run):
    assert run([interest(1), interest(0)]) == [paid(0), refused("bad_amount")]


money.exempt_command("interest", "it takes no `amount`; `rate` is under `interest`")
names.exempt_command("interest", "it gives no name")
lookups.exempt_command("interest", "it names no account")


@order.case("interest", "freeze")
def interest_checks_rate_before_frozen(run):
    given = run([ANN, deposit(100), freeze("bank"), interest(0), interest(100)])
    assert given[-2:] == [refused("bad_amount"), refused("frozen")]


@unchanged.case("interest", "freeze")
def refused_interest_pays_nothing_and_uses_no_number(run):
    given = run([ANN, deposit(100), freeze("bank"), interest(100), history(), history("bank"), deposit(1), history()])
    assert given[4]["entries"] == [entry(1, "deposit", 100, 100)]
    assert given[5]["entries"] == []
    assert given[-1]["entries"][-1] == entry(2, "deposit", 1, 101)


@left.case("interest")
def interest_takes_from_bank_which_has_no_bound(run):
    assert run([ANN, deposit(100), interest(100)])[-1] == paid(1)


@rounding.case("interest")
def interest_is_rounded_down_for_each_account(run):
    given = run([ANN, BOB, deposit(199), deposit(199, "bob"), interest(100), balance()])
    assert given[-2:] == [paid(2), {"ok": True, "balance": 200}]


@frozen.case("interest", "freeze")
def frozen_accounts_get_interest(run):
    given = run([ANN, BOB, deposit(100), deposit(100, "bob"), freeze(), interest(100), balance(), balance("bob")])
    assert given[-3:] == [paid(2), {"ok": True, "balance": 101}, {"ok": True, "balance": 101}]


@frozen.case("interest", "freeze")
def a_frozen_bank_stops_interest_only_when_it_would_pay(run):
    given = run([ANN, freeze("bank"), interest(100), deposit(100), interest(100), freeze(), interest(100)])
    assert [given[2], given[4], given[6]] == [paid(0), refused("frozen"), refused("frozen")]


@answers.case("next_day", "set_daily_limit")
def day_answers_have_exactly_their_fields(run):
    given = run([ANN, NEXT_DAY, daily_limit(5), daily_limit(None), daily_limit(-1)])
    assert given[1:] == [new_day(2), {"ok": True, "before": None}, {"ok": True, "before": 5}, refused("bad_amount")]


@money.case("set_daily_limit")
def daily_limit_takes_zero_and_null_but_no_other_bad_amount(run):
    bad = [-1, 1.5, 5.0, True, "5"]
    given = run([ANN, *map(daily_limit, bad), daily_limit(0), daily_limit(None)])
    assert given[1:] == [*[refused("bad_amount")] * len(bad), {"ok": True, "before": None}, {"ok": True, "before": 0}]


money.exempt_command("next_day", "it takes no amount")
names.exempt_command("next_day", "it gives no name")
names.exempt_command("set_daily_limit", "it only looks up an account")


@lookups.case("set_daily_limit")
def set_daily_limit_looks_up(run):
    given = run([ANN, *[daily_limit(1, a) for a in NO_ACCOUNTS]])
    assert given[1:] == [refused("unknown_account")] * len(NO_ACCOUNTS)


lookups.exempt_command("next_day", "it names no account")


@order.case("set_daily_limit", "close")
def set_daily_limit_errors_come_in_order(run):
    given = run([ANN, close(), daily_limit(-1, "bob"), daily_limit(-1, "bank"), daily_limit(-1), daily_limit(1, "bob"),
                 daily_limit(1, "bank"), daily_limit(1)])
    assert given[2:] == [*[refused("bad_amount")] * 3, refused("unknown_account"), refused("reserved"), refused("closed")]


@order.case("withdraw", "transfer", "set_daily_limit", "freeze")
def over_daily_limit_comes_after_frozen_and_before_insufficient(run):
    given = run([ANN, BOB, daily_limit(0), withdraw(5), transfer(5), freeze(), withdraw(5), transfer(5)])
    assert given[3:5] == [refused("over_daily_limit")] * 2
    assert given[-2:] == [refused("frozen")] * 2


@order.case("capture", "set_daily_limit", "freeze")
def capture_says_frozen_before_over_daily_limit(run):
    given = run([ANN, deposit(5), hold(2), daily_limit(1), capture(), freeze(), capture()])
    assert [given[4], given[6]] == [refused("over_daily_limit"), refused("frozen")]


order.exempt_command("next_day", "it has no error of its own")


@unchanged.case("set_daily_limit")
def refused_daily_limit_stays_as_it_was(run):
    given = run([ANN, daily_limit(9), daily_limit(-1), daily_limit(1, "bob"), daily_limit(9)])
    assert given[-1] == {"ok": True, "before": 9}


@unchanged.case("withdraw", "transfer", "capture", "set_daily_limit")
def what_is_over_the_daily_limit_changes_and_counts_nothing(run):
    given = run([ANN, BOB, deposit(9), hold(4), daily_limit(3), withdraw(4), transfer(4), capture(), holds(), withdraw(3),
                 history()])
    assert given[5:8] == [refused("over_daily_limit")] * 3
    assert given[8] == {"ok": True, "holds": [held(1, 4)]}
    assert given[9] == {"ok": True, "balance": 6, "left": 2}
    assert given[10]["entries"] == [entry(1, "deposit", 9, 9), entry(2, "withdraw", -3, 6)]


unchanged.exempt_command("next_day", "it is never refused")
left.exempt_command("next_day", "it takes no money out of an account")
left.exempt_command("set_daily_limit", "it takes no money out of an account")
rounding.exempt_command("set_daily_limit", "it works out no part of an amount")


@frozen.case("next_day", "set_daily_limit", "freeze")
def days_and_daily_limits_go_on_while_frozen(run):
    given = run([ANN, freeze(), daily_limit(5), NEXT_DAY])
    assert given[2:] == [{"ok": True, "before": None}, new_day(2)]


@money.case("schedule")
def schedule_refuses_bad_amounts(run):
    given = run([ANN, BOB, *map(schedule, BAD_AMOUNTS)])
    assert given[2:] == [refused("bad_amount")] * len(BAD_AMOUNTS)


@lookups.case("schedule")
def schedule_looks_up_both_accounts(run):
    looking = [schedule(1, source=a, target="ann") for a in NO_ACCOUNTS] + [schedule(1, target=a) for a in NO_ACCOUNTS]
    assert run([ANN, *looking])[1:] == [refused("unknown_account")] * len(looking)


@order.case("schedule", "close")
def schedule_errors_come_in_order(run):
    given = run([ANN, BOB, schedule(0, 1, "cat"), schedule(1, 1, "cat"), schedule(1, source="cat", target="cat"), close(),
                 schedule(1, target="ann"), schedule(1)])
    assert given[2:5] == [refused("bad_amount"), refused("bad_day"), refused("unknown_account")]
    assert given[-2:] == [refused("same_account"), refused("closed")]


@answers.case("schedule", "cancel_payment", "payments", "next_day")
def payment_answers_have_exactly_their_fields(run):
    given = run([ANN, BOB, schedule(5), payments(), cancel(), cancel(), schedule(5), NEXT_DAY])
    assert given[2:] == [scheduled(1), {"ok": True, "payments": [planned_as(1, 5)]}, OK, refused("unknown_payment"),
                         scheduled(2), new_day(2, failure(2, "insufficient"))]


@unchanged.case("schedule", "cancel_payment", "payments")
def refused_payment_commands_change_nothing_and_use_no_number(run):
    given = run([ANN, BOB, schedule(0), schedule(1, 1), cancel(1), payments(first=0), schedule(1), cancel(2), payments()])
    assert given[-3:] == [scheduled(1), refused("unknown_payment"), {"ok": True, "payments": [planned_as(1, 1)]}]


@frozen.case("schedule", "cancel_payment", "payments", "freeze")
def payments_can_be_planned_and_cancelled_while_frozen(run):
    given = run([ANN, BOB, freeze(), freeze("bob"), schedule(5), payments(), cancel()])
    assert given[-3:] == [scheduled(1), {"ok": True, "payments": [planned_as(1, 5)]}, OK]


@rounding.case("next_day", "schedule", "set_fee")
def the_fee_of_a_payment_is_rounded_up(run):
    given = run([ANN, BOB, deposit(10), set_fee(1, "transfer"), schedule(1), NEXT_DAY, balance()])
    assert given[-1] == {"ok": True, "balance": 8}


@left.case("next_day", "schedule")
def next_day_says_nothing_about_what_is_left(run):
    assert run([ANN, BOB, deposit(5), schedule(1), NEXT_DAY])[-1] == new_day(2)


money.exempt_command("cancel_payment", "it takes no amount")
money.exempt_command("payments", "it takes no amount; `first` is under `first`")
for other in ("schedule", "cancel_payment", "payments"):
    names.exempt_command(other, "it gives no name")
for other in ("cancel_payment", "payments"):
    lookups.exempt_command(other, "it names no account")
    rounding.exempt_command(other, "it works out no part of an amount")
    left.exempt_command(other, "it takes no money out of an account")
rounding.exempt_command("schedule", "it works out no part of an amount; the fee is worked out when the payment runs")
left.exempt_command("schedule", "it takes no money out of an account yet")
order.exempt_command("cancel_payment", "it has only one error, unknown_payment")
order.exempt_command("payments", "it has only one error, bad_amount")


@answers.case("rename")
def rename_answers_have_exactly_their_fields(run):
    assert run([ANN, rename(), rename()])[1:] == [OK, refused("unknown_account")]


@names.case("rename")
def rename_gives_the_new_name(run):
    bad = [rename(name) for name in ("", "   ", "a" * 13)]
    given = run([ANN, *bad, rename("  " + "é" * 12 + "  "), balance("é" * 12)])
    assert given[1:] == [*[refused("bad_name")] * 3, OK, {"ok": True, "balance": 0}]


@lookups.case("rename")
def rename_looks_up_the_account(run):
    given = run([ANN, *[rename("cat", a) for a in NO_ACCOUNTS]])
    assert given[1:] == [refused("unknown_account")] * len(NO_ACCOUNTS)


@order.case("rename", "close")
def rename_errors_come_in_order(run):
    given = run([ANN, BOB, rename("", "cat"), rename("bob", "cat"), rename("bob", "bank"), rename("bank", "bank"),
                 close(), rename("bob"), rename()])
    assert given[2:6] == [refused("bad_name"), refused("unknown_account"), refused("exists"), refused("exists")]
    assert given[-2:] == [refused("exists"), refused("closed")]


@unchanged.case("rename")
def refused_rename_changes_nothing(run):
    given = run([ANN, BOB, rename("bob"), rename(""), accounts(), audit()])
    assert given[-2:] == [{"ok": True, "accounts": [row("bank", 0), row("ann", 0), row("bob", 0)]},
                          {"ok": True, "commands": ["open", "open"]}]


@frozen.case("rename", "freeze")
def a_frozen_account_can_be_renamed(run):
    assert run([ANN, freeze(), rename()])[-1] == OK


money.exempt_command("rename", "it takes no amount")
left.exempt_command("rename", "it takes no money out of an account")
rounding.exempt_command("rename", "it works out no part of an amount")


@answers.case("set_owner")
def owner_answers_have_exactly_their_fields(run):
    given = run([ANN, set_owner(), set_owner(), by(set_owner(None))])
    assert given[1:] == [{"ok": True, "before": None}, refused("not_allowed"), {"ok": True, "before": "Ann Lee"}]


@names.case("set_owner")
def set_owner_gives_the_owner(run):
    bad = [set_owner(name) for name in ("", "   ", "a" * 13)]
    given = run([ANN, *bad, set_owner("  " + "é" * 12 + "  "), by(set_owner(None), "é" * 12)])
    assert given[1:] == [*[refused("bad_name")] * 3, {"ok": True, "before": None}, {"ok": True, "before": "é" * 12}]


@lookups.case("set_owner")
def set_owner_looks_up(run):
    given = run([ANN, *[set_owner("Cy", a) for a in NO_ACCOUNTS]])
    assert given[1:] == [refused("unknown_account")] * len(NO_ACCOUNTS)


@order.case("set_owner", "close")
def set_owner_errors_come_in_order(run):
    given = run([ANN, set_owner(), by(close()), set_owner("", "bob"), set_owner("Cy", "bob"), set_owner("Cy")])
    assert given[3:] == [refused("bad_name"), refused("unknown_account"), refused("closed")]


@order.case("withdraw", "transfer", "freeze", "set_daily_limit")
def not_allowed_comes_before_frozen_and_the_limits(run):
    given = run([ANN, BOB, freeze(), daily_limit(0), set_owner(), withdraw(5), transfer(5), withdraw(0),
                 transfer(1, "ann", "ann"), by(withdraw(5))])
    assert given[5:] == [*[refused("not_allowed")] * 2, refused("bad_amount"), refused("same_account"), refused("frozen")]


@order.case("close", "rename")
def not_allowed_comes_after_exists_and_reserved_and_before_not_empty(run):
    given = run([ANN, BOB, deposit(1), set_owner(), close(), rename("bob"), set_owner(account="bank"), close("bank")])
    assert [given[4], given[5], given[7]] == [refused("not_allowed"), refused("exists"), refused("reserved")]


@unchanged.case("set_owner")
def refused_owner_stays_as_it_was(run):
    given = run([ANN, set_owner(), set_owner("Bob"), set_owner(None), by(set_owner()), audit()])
    assert given[-2:] == [{"ok": True, "before": "Ann Lee"}, {"ok": True, "commands": ["open", "set_owner", "set_owner"]}]


@frozen.case("set_owner", "freeze")
def a_frozen_account_can_get_an_owner(run):
    assert run([ANN, freeze(), set_owner()])[-1] == {"ok": True, "before": None}


money.exempt_command("set_owner", "it takes no amount")
left.exempt_command("set_owner", "it takes no money out of an account")
rounding.exempt_command("set_owner", "it works out no part of an amount")


from helpers import set_minimum


@answers.case("set_minimum")
def set_minimum_answers_with_before(run):
    assert run([ANN, set_minimum(0)])[-1] == {"ok": True, "before": 0}


from helpers import set_minimum


@money.case("set_minimum")
def a_minimum_may_be_zero_but_not_less(run):
    assert run([ANN, set_minimum(0), set_minimum(-1)])[1:] == [{"ok": True, "before": 0}, refused("bad_amount")]


from helpers import set_minimum


@names.case("set_minimum")
def set_minimum_gives_no_name(run):
    assert run([ANN, set_minimum(0, " ann ")])[-1] == refused("unknown_account")


from helpers import set_minimum


@lookups.case("set_minimum")
def set_minimum_takes_the_name_as_written(run):
    assert run([set_minimum(0, "  ")])[-1] == refused("unknown_account")


from helpers import set_minimum


@order.case("set_minimum", "set_owner", "close")
def errors_of_set_minimum_in_order(run):
    given = run([ANN, BOB, set_minimum(-1, "cat"), close("bob"), set_minimum(1, "bob"), set_owner(), set_minimum(1),
                 by(set_minimum(1))])
    assert [given[2], given[4], given[6], given[7]] == [refused("bad_amount"), refused("closed"), refused("not_allowed"),
                                                         refused("insufficient")]


from helpers import set_minimum


@unchanged.case("set_minimum")
def a_refused_minimum_leaves_the_old_one(run):
    assert run([ANN, deposit(2), set_minimum(1), set_minimum(3), set_minimum(0)])[-1] == {"ok": True, "before": 1}


from helpers import set_minimum


@frozen.case("set_minimum", "freeze")
def a_frozen_account_can_get_a_minimum(run):
    assert run([ANN, freeze(), set_minimum(0)])[-1] == {"ok": True, "before": 0}


left.exempt_command("set_minimum", "it takes no money out of an account")


rounding.exempt_command("set_minimum", "it works out no part of an amount")


@answers.case("split")
def split_answers_have_exactly_their_fields(run):
    given = run([ANN, BOB, deposit(1), split(1, ("bob", 1)), split(1, ("bob", 1))])
    assert given[-2:] == [split_done([1], 0), refused("insufficient")]


@money.case("split")
def split_refuses_bad_amounts_and_weights(run):
    given = run([ANN, BOB, CAT, deposit(9), *[split(a, ("bob", 1)) for a in BAD_AMOUNTS],
                 *[split(1, ("bob", 1), ("cat", w)) for w in BAD_AMOUNTS], split(1)])
    assert given[4:] == [refused("bad_amount")] * (2 * len(BAD_AMOUNTS) + 1)


names.exempt_command("split", "it only looks up accounts")


@lookups.case("split")
def split_looks_up_all_accounts(run):
    looking = [split(1, ("ann", 1), source=a) for a in NO_ACCOUNTS if a != "bob"]
    looking += [split(1, ("bank", 1), (a, 1)) for a in NO_ACCOUNTS]
    assert run([ANN, *looking])[1:] == [refused("unknown_account")] * len(looking)


@order.case("split", "close", "freeze", "set_owner", "set_daily_limit")
def split_errors_come_in_order(run):
    given = run([ANN, BOB, CAT, split(1, ("dan", 0)), split(1, ("bob", 1), ("bob", 1), ("dan", 1)), close("cat"),
                 split(1, ("cat", 1), ("cat", 1)), set_owner(), by(freeze()), by(daily_limit(0)), split(1, ("cat", 1)),
                 split(1, ("bob", 1)), by(split(1, ("bob", 1))), by(unfreeze()), by(split(1, ("bob", 1)))])
    assert given[3:5] == [refused("bad_amount"), refused("unknown_account")]
    assert given[6] == refused("same_account")
    assert given[10:13] == [refused("closed"), refused("not_allowed"), refused("frozen")]
    assert given[-1] == refused("over_daily_limit")


@unchanged.case("split")
def a_refused_split_moves_nothing_and_uses_no_number(run):
    given = run([ANN, BOB, deposit(3), split(4, ("bob", 1), ("bank", 1)), split(1, ("bob", 1), ("cat", 1)), balance(),
                 history("bob"), deposit(1), history()])
    assert given[5:7] == [{"ok": True, "balance": 3}, {"ok": True, "entries": []}]
    assert given[-1]["entries"][-1] == entry(2, "deposit", 1, 4)


@left.case("split")
def a_split_says_what_is_left_to_the_sender(run):
    assert run([ANN, BOB, deposit(10), split(3, ("bob", 1))])[-1]["left"] == 7


@rounding.case("split", "set_fee")
def the_fee_of_a_split_is_rounded_up_once(run):
    given = run([ANN, BOB, CAT, deposit(10), set_fee(1, "transfer"), split(2, ("bob", 1), ("cat", 1))])
    assert given[-1] == split_done([1, 1], 7)


@frozen.case("split", "freeze")
def a_split_reaches_frozen_accounts_but_does_not_leave_one(run):
    given = run([ANN, BOB, deposit(3), freeze("bob"), split(3, ("bob", 1)), freeze(), split(1, ("ann", 1), source="bob")])
    assert given[-3] == split_done([3], 0)
    assert given[-1] == refused("frozen")


from helpers import ANN, audit, by, deposit, freeze, refused, line, summary, told


@answers.case("summary")
def summary_answers_have_exactly_their_fields(run):
    assert run([summary(), summary(2)]) == [told(line("bank")), refused("bad_day")]


@order.case("summary")
def summary_checks_first_before_day(run):
    given = run([summary(0, first=0), by(summary(0, first=0), " ")])
    assert given == [refused("bad_amount"), refused("bad_name")]


@frozen.case("summary")
def summary_includes_frozen_accounts(run):
    assert run([ANN, deposit(5), freeze(), summary()])[-1] == told(line("bank"), line("ann", came_in=5, end=5))


@unchanged.case("summary")
def a_refused_summary_changes_nothing(run):
    given = run([ANN, deposit(3), summary(2), summary(first=0), summary(), audit()])
    assert given[-2:] == [told(line("bank"), line("ann", came_in=3, end=3)),
                          {"ok": True, "commands": ["open", "deposit"]}]


money.exempt_command("summary", "it takes no amount; `first` is under `first`")


names.exempt_command("summary", "it gives no name")


lookups.exempt_command("summary", "it names no account")


left.exempt_command("summary", "it takes no money out of an account")


rounding.exempt_command("summary", "it works out no part of an amount")
