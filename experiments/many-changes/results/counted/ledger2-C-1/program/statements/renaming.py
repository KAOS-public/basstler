import sys
from pathlib import Path

from kit import standing, statement

ROOT = Path(__file__).resolve().parents[1]
DONE = {"ok": True}
NEXT = {"do": "next_day"}


def refused(code):
    return {"ok": False, "error": code}


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def rename(name="anna", account="ann"):
    return {"do": "rename", "account": account, "name": name}


def plan(amount, source, target="bob", day=2):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": day}


renaming = statement(
    "rename",
    '`{"do": "rename", "account": name, "name": new}` gives the account the new name and answers `{"ok": true}` with no '
    "further fields. `account` is looked up as in `lookups`; `name` is a given name (see `given-names`). A new name "
    "that any account has, a closed one or also the account's own, is refused with `exists`; names are compared "
    "exactly, so `ann` may become `Ann`. `bank` cannot be renamed: `reserved`. A closed account is refused with "
    "`closed`. When several apply, `error-order` decides (so renaming `bank` to `bank` gives `exists`). A frozen "
    "account can be renamed. It moves no money, costs no fee and writes no history entry. `audit` lists it and `undo` "
    "takes it back.",
)


@renaming.case()
def the_account_gets_the_new_name_once(run):
    commands = [on("open"), on("deposit", amount=3), rename(), on("balance", "anna"), on("balance"), rename("Anna", "anna")]
    assert run(commands)[2:] == [DONE, {"ok": True, "balance": 3}, refused("unknown_account"), DONE]


@renaming.case()
def taken_names_and_the_bank_are_refused(run):
    commands = [on("open"), on("open", "bob"), rename("ann"), rename(" ann "), rename("bob"), rename("bank")]
    commands += [rename("till", "bank"), rename("bank", "bank")]
    expected = ["exists"] * 4 + ["reserved", "exists"]
    assert run(commands)[2:] == [refused(code) for code in expected]


carried = standing(
    "renaming-moves-everything",
    "A renamed account (see `rename`) is the same account: all that belongs to it (balance, history, credit limit, "
    "daily limit and what has left it today, frozen state, holds, planned payments on either side, and whatever later "
    "commands keep for an account) stays with it, and everything that refers to it, in every answer and in everything "
    "still to happen, uses the new name. The old name is then as if it had never been used: no command finds it, and "
    "`open` or `rename` can give it to an account again, which has nothing of the renamed one. This holds also for "
    "commands added later.",
)


def same_as_always_named(run, before, after):
    """Show that an account renamed to anna after `before` is as one that had that name from the start."""
    renamed = run(before("ann") + [rename()] + after("anna"))
    assert all(answer["ok"] for answer in renamed[: len(before("ann")) + 1]), renamed
    assert renamed[len(before("ann")) + 1 :] == run(before("anna") + after("anna"))[len(before("anna")) :]


def everything(name):
    """Commands that give the account something of every kind."""
    commands = [on("open", name), on("open", "bob"), on("deposit", name, amount=1000), on("deposit", "bob", amount=100)]
    commands += [on("set_limit", name, limit=5), on("set_daily_limit", name, amount=300), on("withdraw", name, amount=50)]
    commands += [on("hold", name, amount=10), on("hold", "bob", amount=1), on("hold", name, amount=20)]
    return commands + [plan(7, name), plan(8, "bob", name), plan(900, name, day=3)]


@carried.case("balance", "history", "holds", "available", "accounts", "total", "payments", "rename")
def all_that_is_read_is_the_same(run):
    def reads(name):
        of_it = [on(do, name) for do in ("balance", "history", "holds", "available")]
        return of_it + [{"do": do} for do in ("accounts", "total", "payments")]

    same_as_always_named(run, everything, reads)


@carried.case("deposit", "withdraw", "transfer", "set_limit", "set_daily_limit", "hold", "release", "capture")
def money_limits_and_holds_work_on(run):
    def after(name):
        commands = [on("withdraw", name, amount=251), on("withdraw", name, amount=200), on("deposit", name, amount=1)]
        commands += [{"do": "transfer", "from": "bob", "to": name, "amount": 2}, on("set_daily_limit", name, amount=None)]
        commands += [on("set_limit", name, limit=0), on("hold", name, amount=1), {"do": "release", "hold": 1}]
        return commands + [{"do": "capture", "hold": 3}, on("history", name), on("holds", name)]

    same_as_always_named(run, everything, after)


@carried.case("next_day", "schedule", "cancel_payment", "interest")
def what_is_still_to_happen_uses_the_new_name(run):
    def after(name):
        commands = [plan(1, name), {"do": "cancel_payment", "payment": 2}, NEXT, NEXT, {"do": "interest", "rate": 100}]
        return commands + [on("history", name), on("history", "bob"), {"do": "payments"}]

    same_as_always_named(run, everything, after)


@carried.case("freeze", "unfreeze", "close")
def freezing_and_closing_work_on(run):
    def frozen(name):
        return [on("open", name), on("freeze", name), on("deposit", name, amount=1)]

    def after(name):
        take = on("withdraw", name, amount=1)
        return [take, on("unfreeze", name), take, on("freeze", name), on("close", name), on("balance", name)]

    same_as_always_named(run, frozen, after)


@carried.case("open", "rename")
def the_old_name_is_new_again(run):
    probes = [on(do) for do in ("balance", "history", "holds", "available")]
    probes += [on("set_limit", limit=0), on("set_daily_limit", amount=None), on("deposit", amount=1), on("withdraw", amount=1)]
    answers = run(everything("ann") + [rename(), on("open")] + probes)
    assert answers[-len(probes) - 1 :][0] == DONE
    assert answers[-len(probes) :] == run([on("open")] + probes)[1:-2] + answers[-2:]
    assert [answer["ok"] for answer in answers[-2:]] == [True, True]
    assert run([on("open"), on("open", "bob"), rename(), rename("ann", "bob"), on("balance")])[-2:] == [DONE, {"ok": True, "balance": 0}]


@carried.case("undo", "batch", "rename")
def a_batch_and_an_undo_keep_the_names_straight(run):
    batch = {"do": "batch", "commands": [rename(), on("deposit", "anna", amount=1)]}
    commands = [on("open"), batch, {"do": "undo"}, on("balance"), on("balance", "anna")]
    assert run(commands)[-2:] == [{"ok": True, "balance": 0}, refused("unknown_account")]


carried.exempt_command("set_fee", "a fee belongs to a command, not to an account")
carried.exempt_command("audit", "it lists names of commands, not of accounts")


design = statement(
    "design-rename-moves-every-table",
    "Design: `Bank.rename` moves everything that is kept under the name of an account. Whoever adds state that holds "
    "the name of an account moves it there too (`Bank.accepted` keeps the requests as they were given: `undo` replays "
    "them, the renaming among them).",
)


@design.case()
def no_state_keeps_the_old_name(run):
    sys.path.insert(0, str(ROOT))
    from bank import Bank

    bank = Bank()
    commands = everything("ann") + [on("freeze"), rename()]
    assert all(bank.answer(command)["ok"] for command in commands)
    state = {field: getattr(value, "live", value) for field, value in vars(bank).items() if field != "accepted"}
    assert "'ann'" not in repr(state)


@carried.case("set_owner", "rename", "withdraw")
def the_owner_stays_with_the_account(run):
    take = on("withdraw", "anna", amount=1)
    commands = [on("open"), on("deposit", amount=2), on("set_owner", owner="Bo"), {**rename(), "by": "Bo"}, take]
    commands += [{**take, "by": "Bo"}, on("open"), on("set_owner", owner="Cy")]
    answers = run(commands)
    assert answers[4] == refused("not_allowed")
    assert answers[5]["ok"]
    assert answers[-1] == {"ok": True, "before": None}


def minimum(amount, account="ann", **more):
    return {"do": "set_minimum", "account": account, "amount": amount, **more}


@carried.case("set_minimum")
def the_minimum_stays_with_the_account(run):
    commands = [{"do": "open", "account": "ann"}, {"do": "deposit", "account": "ann", "amount": 5}, minimum(3), rename(), minimum(0, "anna")]
    assert run(commands)[-1] == {"ok": True, "before": 3}


def split(amount, *parts, source="ann", **more):
    to = [{"account": name, "weight": weight} for name, weight in parts]
    return {"do": "split", "from": source, "to": to, "amount": amount, **more}


@carried.case("split")
def splitting_works_on_with_the_new_name(run):
    def after(name):
        commands = [split(10, ("bob", 1), source=name), split(5, (name, 1), source="bob")]
        return commands + [on("history", name), on("history", "bob")]

    same_as_always_named(run, everything, after)


@carried.case("rename", "summary")
def the_summary_of_an_earlier_day_uses_the_new_name(run):
    commands = [{"do": "open", "account": "ann"}, {"do": "deposit", "account": "ann", "amount": 3}, {"do": "next_day"}]
    commands += [{"do": "rename", "account": "ann", "name": "zoe"}, {"do": "summary", "day": 1}]
    assert run(commands)[-1]["accounts"][1:] == [{"account": "zoe", "start": 0, "in": 3, "out": 0, "fees": 0, "end": 3}]
