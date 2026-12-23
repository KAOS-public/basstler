from kit import standing, statement

DONE = {"ok": True}
NEXT = {"do": "next_day"}
UNDO = {"do": "undo"}


def refused(code):
    return {"ok": False, "error": code}


DENIED = refused("not_allowed")
BOSS = "Ann Lee"


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def own(owner=BOSS, account="ann", **more):
    return on("set_owner", account, owner=owner, **more)


def move(source="ann", target="bob", amount=1, **more):
    return {"do": "transfer", "from": source, "to": target, "amount": amount, **more}


def plan(source="ann", target="bob", amount=1, **more):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": 2, **more}


def was(owner):
    return {"ok": True, "before": owner}


RICH = [on("open"), on("open", "bob"), on("deposit", amount=100), on("deposit", "bob", amount=100)]


def refused_without_the_owner(run, setup, command):
    """Show that the command is refused unless it is `by` the owner, changes nothing then, and is accepted with it."""
    probes = [on(do, name) for name in ("ann", "bob") for do in ("balance", "history", "holds", "available")]
    probes += [{"do": "payments"}, {"do": "audit"}, {"do": "accounts"}]
    wrong = [{**command, **by} for by in ({}, {"by": "bob"}, {"by": "ann lee"}, {"by": BOSS + " "}, {"by": None}, {"by": [BOSS]})]
    answers = run(setup + probes + wrong + probes + [{**command, "by": BOSS}])
    start, middle = len(setup), len(setup) + len(probes)
    assert all(answer["ok"] for answer in answers[:start]), answers[:start]
    assert answers[middle : middle + len(wrong)] == [DENIED] * len(wrong)
    assert answers[start:middle] == answers[middle + len(wrong) : -1]
    assert answers[-1]["ok"], answers[-1]


setting = statement(
    "set-owner",
    '`{"do": "set_owner", "account": name, "owner": person}` gives the account an owner, and `"owner": null` removes '
    "the owner. It answers with `before` (see `set-answers-before`), the owner until then or `null`, and no other fields. "
    "A new account has no owner. `account` is looked up as in `lookups`; an `owner` that is not `null` is a given name "
    "(see `given-names`), so it is kept without surrounding blanks and may be refused with `bad_name`. An owner need not "
    "be an account, and one person can own many. Any account can have an owner, also `bank`. Changing or removing an "
    "owner needs the permission of the present one (see `owner-permission`); giving a first owner needs none.",
)


@setting.case()
def the_owner_is_given_changed_and_removed(run):
    commands = [on("open"), own("  Ann Lee "), own("Bo"), own("Bo", by=BOSS), own(None, by=BOSS), own(None, by="Bo"), own()]
    assert run(commands)[1:] == [was(None), DENIED, was(BOSS), DENIED, was("Bo"), was(None)]


@setting.case()
def a_bad_owner_name_is_refused(run):
    commands = [on("open"), own(""), own("   "), own("x" * 13), own("x" * 12)]
    assert run(commands)[1:] == [refused("bad_name")] * 3 + [was(None)]


@setting.case()
def the_bank_can_have_an_owner(run):
    take = on("withdraw", "bank", amount=1)
    commands = [own(account="bank"), take, {**take, "by": BOSS}, on("open"), on("deposit", amount=100)]
    commands += [{"do": "interest", "rate": 100}]
    answers = run(commands)
    assert answers[1] == DENIED and answers[2]["ok"]
    assert answers[-1] == {"ok": True, "paid": 1, "left": None}


permission = standing(
    "owner-permission",
    "Every command can carry the field `by`, the name of the person who gives it. When an account has an owner (see "
    "`set-owner`), every command, also those added later, that takes money out of it, sets its money aside, or changes "
    "anything else about it (its settings, its name, its owner, its holds, its planned payments from it, closing it) "
    "must have `by` equal to the owner, else it is refused with `not_allowed` (its place is in `error-order`) and "
    "changes nothing. `by` is compared exactly as written (no blanks are dropped, case counts) with the owner as kept; "
    "a missing `by`, `null` or a value that is not text is not equal. For an account without an owner, and where no "
    "permission is needed, `by` is ignored whatever it holds. "
    "So the owner is asked: of `from` for `split`; of `account` for `withdraw`, `freeze`, `unfreeze`, `set_limit`, `set_daily_limit`, "
    "`set_owner`, `rename`, `hold` and `close`; of `from` for `transfer` and `schedule`; of the account of the hold for "
    "`release` and `capture`; of the paying account for `cancel_payment`. `close` also ends the planned payments to the "
    "closed account (see `closing-ends-plans`), which changes the planned payments of those who pay: `by` must be equal "
    "to the owner of each paying account that has one, too. Renaming an account that a payment goes to is no change of "
    "the paying account. "
    "Putting money into an account (also as `to` of `transfer` or `schedule`) and reading need no permission. Commands "
    "about the whole program (`set_fee`, `interest`, `next_day`, `undo`) need none, and planned payments need none when "
    "their day comes. `batch` itself needs none: each command in it carries its own `by`, and a `by` of the batch "
    "does not count for them.",
)


@permission.case("withdraw", "transfer", "hold", "schedule")
def money_leaves_only_by_the_owner(run):
    for command in (on("withdraw", amount=1), move(), on("hold", amount=1), plan()):
        refused_without_the_owner(run, RICH + [own()], command)


@permission.case("release", "capture", "cancel_payment")
def holds_and_payments_are_changed_only_by_the_owner(run):
    setup = RICH + [on("hold", amount=5), plan(), own()]
    for command in ({"do": "release", "hold": 1}, {"do": "capture", "hold": 1}, {"do": "cancel_payment", "payment": 1}):
        refused_without_the_owner(run, setup, command)


@permission.case("freeze", "unfreeze", "set_limit", "set_daily_limit", "set_owner", "rename")
def settings_are_changed_only_by_the_owner(run):
    commands = [on("freeze"), on("unfreeze"), on("set_limit", limit=3), on("set_daily_limit", amount=3)]
    commands += [own("Bo"), own(None), on("rename", name="anna")]
    for command in commands:
        refused_without_the_owner(run, RICH + [own()], command)


@permission.case("close")
def closing_is_done_only_by_the_owner(run):
    refused_without_the_owner(run, [on("open"), on("open", "bob"), own()], on("close"))


@permission.case("close", "schedule", "cancel_payment")
def closing_the_receiver_needs_the_owners_of_the_payers(run):
    setup = [on("open"), on("open", "bob"), plan(), own()]
    refused_without_the_owner(run, setup, on("close", "bob"))
    both = setup + [own("Bo", "bob")]
    answers = run(both + [on("close", "bob", by="Bo"), on("close", "bob", by=BOSS)])
    assert answers[-2:] == [DENIED, DENIED]
    cancel = {"do": "cancel_payment", "payment": 1, "by": BOSS}
    assert run(both + [cancel, on("close", "bob", by="Bo")])[-2:] == [DONE, DONE]


@permission.case("open", "deposit", "transfer", "schedule", "balance", "history", "holds", "available", "accounts", "total", "payments", "audit")
def putting_in_and_reading_need_no_permission(run):
    commands = RICH + [own(), on("deposit", amount=1, by="Bo"), move("bob", "ann"), plan("bob", "ann")]
    commands += [on(do) for do in ("balance", "history", "holds", "available")]
    commands += [{"do": do} for do in ("accounts", "total", "payments", "audit")] + [on("open", "cat", by=7)]
    assert all(answer["ok"] for answer in run(commands))


@permission.case("set_fee", "interest", "next_day", "undo", "schedule")
def the_whole_program_and_due_payments_need_no_permission(run):
    commands = RICH + [plan(amount=10), own(), {"do": "set_fee", "kind": "transfer", "rate": 0}]
    commands += [{"do": "interest", "rate": 100}, NEXT, on("balance"), UNDO, UNDO, UNDO, UNDO, on("withdraw", amount=1)]
    answers = run(commands)
    assert answers[-7] == {"ok": True, "day": 2, "failed": []}
    assert answers[-6] == {"ok": True, "balance": 91}
    assert answers[-5:-1] == [DONE] * 4
    assert answers[-1]["ok"]


@permission.case("batch", "withdraw")
def each_command_of_a_batch_has_its_own_by(run):
    take = on("withdraw", amount=1)
    commands = RICH + [own(), {"do": "batch", "by": BOSS, "commands": [{**take, "by": BOSS}, take]}, on("balance")]
    commands += [{"do": "batch", "commands": [{**take, "by": BOSS}]}]
    answers = run(commands)
    assert answers[5] == {"ok": False, "error": "not_allowed", "at": 1}
    assert answers[6] == {"ok": True, "balance": 100}
    assert answers[7]["ok"]


design = statement(
    "design-commands-declare-changes",
    "Design: each entry of `COMMANDS` says with `changes` which accounts the command takes money from, sets money of "
    "aside or changes otherwise, and `Bank._checked` asks for their owners. A new command that does any of this declares "
    "it there. Planned payments are run as given `by` the present owner of the paying account.",
)


@design.case()
def a_payment_planned_before_an_owner_is_run(run):
    assert run(RICH + [plan(), own(), NEXT])[-1] == {"ok": True, "day": 2, "failed": []}


def minimum(amount, account="ann", **more):
    return {"do": "set_minimum", "account": account, "amount": amount, **more}


@permission.case("set_minimum")
def a_minimum_is_set_only_by_the_owner(run):
    refused_without_the_owner(run, RICH + [own()], minimum(5))


def split(amount, *parts, source="ann", **more):
    to = [{"account": name, "weight": weight} for name, weight in parts]
    return {"do": "split", "from": source, "to": to, "amount": amount, **more}


@permission.case("split")
def a_split_is_made_only_by_the_owner_of_the_payer(run):
    refused_without_the_owner(run, RICH + [own()], split(2, ("bob", 1)))
    assert run(RICH + [own(), split(2, ("ann", 1), source="bob")])[-1]["ok"]


@permission.case("summary")
def a_summary_needs_no_permission(run):
    commands = [{"do": "open", "account": "ann"}, {"do": "set_owner", "account": "ann", "owner": "eve"}]
    assert run(commands + [{"do": "summary", "day": 1}])[-1]["ok"]
