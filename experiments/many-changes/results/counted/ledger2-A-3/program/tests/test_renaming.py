import pytest

from test_undo import SCRIPT, after, everything_seen, new_run, ok, refused


def rename(run, account="ann", name="anna"):
    return run("rename", account=account, name=name)


def transfer(run, source, target, amount):
    return run("transfer", amount=amount, to=target, **{"from": source})


@pytest.fixture
def run():
    run = new_run()
    run("open", account="ann")
    run("open", account="bob")
    run("deposit", account="ann", amount=100)
    return run


def test_balance_and_history_go_with_the_account(run):
    history = run("history", account="ann")
    assert rename(run) == ok()
    assert run("balance", account="anna") == ok(balance=100)
    assert run("history", account="anna") == history
    assert run("balance", account="ann") == refused("unknown_account")
    assert run("history", account="ann") == refused("unknown_account")


def test_the_new_name_is_trimmed_and_sorted(run):
    assert rename(run, name="  zoe ") == ok()
    names = [entry["account"] for entry in run("accounts")["accounts"]]
    assert names == ["bank", "bob", "zoe"]


def test_credit_and_frozen_go_with_the_account(run):
    run("set_limit", account="ann", limit=50)
    run("freeze", account="ann")
    assert rename(run) == ok()
    assert run("available", account="anna") == ok(available=150)
    assert run("withdraw", account="anna", amount=1) == refused("frozen")


def test_daily_limit_and_what_left_today_go_with_the_account(run):
    run("set_daily_limit", account="ann", amount=10)
    run("withdraw", account="ann", amount=8)
    rename(run)
    assert run("withdraw", account="anna", amount=3) == refused("over_daily_limit")
    assert run("set_daily_limit", account="anna", amount=None) == ok(before=10)


def test_holds_go_with_the_account_in_their_order(run):
    run("hold", account="ann", amount=10)
    run("hold", account="ann", amount=20)
    holds = run("holds", account="ann")
    rename(run)
    assert run("holds", account="anna") == holds
    assert run("available", account="anna") == ok(available=70)
    assert run("capture", hold=1) == ok(left=70)
    assert run("balance", account="anna") == ok(balance=90)


def test_payments_from_and_to_the_account_use_the_new_name(run):
    run("deposit", account="bob", amount=5)
    run("schedule", amount=30, day=2, to="bob", **{"from": "ann"})
    run("schedule", amount=5, day=2, to="ann", **{"from": "bob"})
    rename(run)
    assert run("payments") == ok(
        payments=[
            {"payment": 2, "from": "bob", "to": "anna", "amount": 5, "day": 2},
            {"payment": 1, "from": "anna", "to": "bob", "amount": 30, "day": 2},
        ]
    )
    assert run("next_day") == ok(day=2, failed=[])
    assert run("balance", account="anna") == ok(balance=75)


def test_the_old_name_is_as_if_never_used(run):
    run("set_limit", account="ann", limit=50)
    run("set_daily_limit", account="ann", amount=10)
    run("withdraw", account="ann", amount=10)
    run("hold", account="ann", amount=5)
    run("schedule", amount=1, day=9, to="bob", **{"from": "ann"})
    run("freeze", account="ann")
    rename(run)
    assert run("open", account="ann") == ok()
    assert run("available", account="ann") == ok(available=0)
    assert run("history", account="ann") == ok(entries=[])
    assert run("holds", account="ann") == ok(holds=[])
    assert run("set_daily_limit", account="ann", amount=1) == ok(before=None)
    assert run("deposit", account="ann", amount=1) == ok(balance=1)
    assert run("withdraw", account="ann", amount=1) == ok(balance=0, left=0)


def test_money_can_go_between_the_new_and_the_reopened_account(run):
    rename(run)
    run("open", account="ann")
    assert transfer(run, "anna", "ann", 40) == ok(left=60)


@pytest.mark.parametrize(
    "account, name, code",
    [
        ("ann", "bob", "exists"),
        ("ann", "ann", "exists"),
        ("ann", " ann ", "exists"),
        ("ann", "bank", "exists"),
        ("bank", "vault", "reserved"),
        ("bank", "bank", "exists"),
        ("zed", "bob", "unknown_account"),
        ("zed", " ", "bad_name"),
        ("ann", "a" * 13, "bad_name"),
    ],
)
def test_refused_renaming_changes_nothing(run, account, name, code):
    before = everything_seen(run)
    assert rename(run, account, name) == refused(code)
    assert everything_seen(run) == before


def test_a_closed_accounts_name_is_taken_and_it_keeps_it(run):
    run("close", account="bob")
    assert rename(run, name="bob") == refused("exists")
    assert rename(run, "bob", "rob") == refused("closed")


def test_undo_gives_the_old_name_back():
    run = after(SCRIPT)
    never = after(SCRIPT)
    assert rename(run, "bob", "rob") == ok()
    assert run("undo") == ok()
    assert everything_seen(run) == everything_seen(never)


def test_a_refused_batch_takes_the_renaming_back(run):
    before = everything_seen(run)
    commands = [
        {"do": "rename", "account": "ann", "name": "anna"},
        {"do": "deposit", "account": "ann", "amount": 1},
    ]
    reply = run("batch", commands=commands)
    assert reply == {**refused("unknown_account"), "at": 1}
    assert everything_seen(run) == before
