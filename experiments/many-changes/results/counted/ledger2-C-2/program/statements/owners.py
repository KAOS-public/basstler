from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
BOB = {"do": "open", "account": "bob"}
DEPOSIT = {"do": "deposit", "account": "ann", "amount": 500}
BALANCE = {"do": "balance", "account": "ann"}
OWN = {"do": "set_owner", "account": "ann", "owner": "Ann Lee"}
OWN_BOB = {"do": "set_owner", "account": "bob", "owner": "Bo"}
HOLD = {"do": "hold", "account": "ann", "amount": 100}
PLAN = {"do": "schedule", "from": "ann", "to": "bob", "amount": 100, "day": 2}
DONE = {"ok": True}
NO = {"ok": False, "error": "not_allowed"}
# What is not the owner: no `by`, another person, other letters or blanks, and values that are no text.
STRANGERS = [{}, *({"by": by} for by in ["Bo", "ann lee", " Ann Lee ", "ann", "", None, 5, ["Ann Lee"]])]


def as_owner(command, by="Ann Lee"):
    return {**command, "by": by}


setting = statement(
    "set_owner",
    "`set_owner` gives the account `account` the owner `owner`, the name of a person (see `given_names`), or with "
    "`null` removes its owner; its only field of its own is `before` (see `set_answers_before`), the owner until now, "
    "`null` for none. A new account has no owner. It changes something about the account, so an account that has an "
    "owner gets another or none only `by` that owner (see `owner_permission`); one without takes any. It is possible "
    "while the account is frozen, and for `bank` too. A closed account is refused with `closed`. Any person can own "
    "several accounts.",
)


@setting.case()
def the_owner_is_given_changed_and_removed(run):
    other = {**OWN, "owner": " Cy "}
    got = run([OPEN, OWN, other, as_owner(other), OWN, as_owner({**OWN, "owner": None}, "Cy"), OWN])
    assert got[1:] == [{"ok": True, "before": None}, NO, {"ok": True, "before": "Ann Lee"}, NO,
                       {"ok": True, "before": "Cy"}, {"ok": True, "before": None}]


@setting.case()
def bank_and_frozen_accounts_can_have_an_owner(run):
    bank = {**OWN, "account": "bank"}
    take = {"do": "withdraw", "account": "bank", "amount": 1}
    got = run([bank, take, as_owner(take), OPEN, {"do": "freeze", "account": "ann"}, OWN])
    assert got[1] == NO
    assert got[2]["ok"] and got[5]["ok"]


permission = standing(
    "owner_permission",
    "Every command can carry `by`, the name of the person who gives it; it is compared with the owner of an account "
    "(see `set_owner`) as it stands, without dropping blanks and with case of letters counting, and is never refused "
    "for its form. When an account has an owner, every command, also those added later, that takes money out of it, "
    "sets its money aside, or changes anything else about it (its settings, its name, its owner, its holds, its "
    "planned payments from it, closing it) must have `by` equal to the owner, also when it would change nothing; "
    "otherwise it is refused with `not_allowed` (see `error_order`). `close` also ends the planned payments to the "
    "closed account (see `closing_ends_plans`), which changes the planned payments of their payers: so `by` must "
    "also be the owner of every payer of such a payment that has an owner. `rename` needs no permission of those "
    "payers, as their payments stay payments to the same account. Putting money into an account and reading need no "
    "permission, neither do the commands about the whole program (`set_fee`, `interest`, `next_day`, `undo`), even "
    "when they take money from `bank`, nor planned payments when their day comes, whoever owns the account by then. "
    "Where no permission is needed, `by` changes nothing. In a batch each command carries its own `by`; that of the "
    "`batch` counts for none. Design: `Bank._require_allowed` (or `Owners.require`) is asked for the account.",
)


def only_the_owner(run, command, *before):
    """With an owner the command is refused to all others, changing nothing, and accepted from the owner."""
    setup = [OPEN, BOB, DEPOSIT, *before, OWN]
    look = [BALANCE, {"do": "history", "account": "ann"}, {"do": "holds", "account": "ann"}, {"do": "payments"},
            {"do": "audit"}]
    tries = [{**command, **stranger} for stranger in STRANGERS]
    got = run([*setup, *look, *tries, *look, as_owner(command)])[len(setup):]
    assert got[len(look):-len(look) - 1] == [NO] * len(tries), got
    assert got[-len(look) - 1:-1] == got[:len(look)]
    assert got[-1]["ok"], got[-1]


@permission.case("withdraw", "transfer", "hold")
def taking_and_setting_aside_need_the_owner(run):
    only_the_owner(run, {"do": "withdraw", "account": "ann", "amount": 1})
    only_the_owner(run, {"do": "transfer", "from": "ann", "to": "bob", "amount": 1})
    only_the_owner(run, HOLD)


@permission.case("release", "capture")
def ending_holds_needs_the_owner(run):
    for do in ["release", "capture"]:
        only_the_owner(run, {"do": do, "hold": 1}, HOLD)


@permission.case("set_limit", "set_daily_limit", "freeze", "unfreeze", "rename", "set_owner", "close")
def changing_the_account_needs_the_owner(run):
    for command in [{"do": "set_limit", "limit": 5}, {"do": "set_daily_limit", "amount": 5}, {"do": "freeze"},
                    {"do": "unfreeze"}, {"do": "rename", "name": "anna"}, {"do": "set_owner", "owner": None}]:
        only_the_owner(run, {**command, "account": "ann"})
    only_the_owner(run, {"do": "close", "account": "ann"}, {"do": "withdraw", "account": "ann", "amount": 500})


@permission.case("schedule", "cancel_payment")
def planned_payments_from_it_need_the_owner(run):
    only_the_owner(run, PLAN)
    only_the_owner(run, {"do": "cancel_payment", "payment": 1}, PLAN)


@permission.case("close", "schedule")
def closing_cannot_end_the_payments_of_another_owner(run):
    close = {"do": "close", "account": "bob"}
    got = run([OPEN, BOB, PLAN, OWN, close, as_owner(close, "Bo"), {"do": "payments"}, as_owner(close)])
    assert got[4:6] == [NO, NO]
    assert len(got[6]["payments"]) == 1
    assert got[7] == DONE
    both = run([OPEN, BOB, PLAN, OWN, OWN_BOB, as_owner(close), as_owner(close, "Bo")])
    assert both[5:] == [NO, NO]


@permission.case("rename")
def renaming_a_receiver_needs_no_permission_of_the_payer(run):
    got = run([OPEN, BOB, PLAN, OWN, {"do": "rename", "account": "bob", "name": "cy"}])
    assert got[-1] == DONE


@permission.case("open", "deposit", "transfer", "balance", "history", "holds", "available", "accounts", "total",
                 "audit", "payments")
def putting_in_and_reading_need_none(run):
    bank_to_ann = {"do": "transfer", "from": "bank", "to": "ann", "amount": 1}
    commands = [DEPOSIT, bank_to_ann, {"do": "open", "account": "cy"},
                *({"do": do, "account": "ann"} for do in ["balance", "history", "holds", "available"]),
                *({"do": do} for do in ["accounts", "total", "audit", "payments"])]
    got = run([OPEN, OWN, *commands, *({**command, "by": "Bo", "account": command.get("account", "ann")}
                                       for command in commands if command["do"] not in ["open", "audit"])])
    assert all(answer["ok"] for answer in got), got


@permission.case("set_fee", "interest", "next_day", "undo", "schedule")
def the_whole_program_and_payments_on_their_day_need_none(run):
    bank = {**OWN, "account": "bank"}
    got = run([OPEN, BOB, DEPOSIT, PLAN, OWN, bank, {"do": "set_fee", "kind": "transfer", "rate": 100},
               {"do": "interest", "rate": 100}, {"do": "next_day", "by": "x"}, BALANCE, {"do": "undo"}])
    assert got[7]["paid"] == 5
    assert got[8] == {"ok": True, "day": 2, "failed": []}
    assert got[9] == {"ok": True, "balance": 404}
    assert got[10] == DONE


@permission.case("batch", "withdraw")
def each_command_in_a_batch_carries_its_own(run):
    take = {"do": "withdraw", "account": "ann", "amount": 1}
    batch = {"do": "batch", "commands": [as_owner(take), take], "by": "Ann Lee"}
    got = run([OPEN, DEPOSIT, OWN, batch, BALANCE, {"do": "batch", "commands": [as_owner(take)]}])
    assert got[3:5] == [{**NO, "at": 1}, {"ok": True, "balance": 500}]
    assert got[5]["ok"]




@permission.case("set_minimum")
def setting_the_minimum_needs_the_owner(run):
    only_the_owner(run, {"do": "set_minimum", "account": "ann", "amount": 5})
    only_the_owner(run, {"do": "set_minimum", "account": "ann", "amount": 0})


SPLIT = {"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 100}


@permission.case("split")
def splitting_from_it_needs_the_owner(run):
    only_the_owner(run, SPLIT)

permission.exempt_command("summary", "it only reads, which anyone may")
