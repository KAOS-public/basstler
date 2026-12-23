import pytest

from test_accounts import OK, command, refused, run

NEXT = {"do": "next_day"}
UNDO = {"do": "undo"}


def summary(day=1, **fields):
    return {"do": "summary", "day": day, **fields}


def item(account, start=0, came_in=0, out=0, fees=0, end=0):
    return {
        "account": account,
        "start": start,
        "in": came_in,
        "out": out,
        "fees": fees,
        "end": end,
    }


def answered(*items):
    return {**OK, "accounts": list(items)}


def transfer(amount, source="ann", target="bob"):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


FEE = {"do": "set_fee", "kind": "transfer", "rate": 1000}
START = (command("open"), command("open", "bob"), command("deposit", amount=100))


def last(*requests):
    return run(*START, *requests)[-1]


def test_money_in_out_and_fees():
    assert last(FEE, transfer(50), summary()) == answered(
        item("bank", came_in=5, end=5),
        item("ann", came_in=100, out=50, fees=5, end=45),
        item("bob", came_in=50, end=50),
    )


def test_each_day_by_itself():
    requests = (NEXT, command("withdraw", amount=30), NEXT)
    bob = item("bob")
    bank = item("bank")
    assert last(*requests, summary(1)) == answered(
        bank, item("ann", came_in=100, end=100), bob
    )
    assert last(*requests, summary(2)) == answered(
        bank, item("ann", start=100, out=30, end=70), bob
    )
    assert last(*requests, summary(3)) == answered(
        bank, item("ann", start=70, end=70), bob
    )


def test_below_zero_and_bank_paying():
    interest = {"do": "interest", "rate": 1000}
    assert last(interest, summary())["accounts"][0] == item("bank", out=10, end=-10)


@pytest.mark.parametrize("day", [0, -1, 2, 1.0, True, "1", None])
def test_bad_day(day):
    assert run(summary(day)) == [refused("bad_day")]


def test_bad_first_comes_before_bad_day():
    assert run(summary(0, first=0)) == [refused("bad_amount")]


def test_first_shortens_the_list():
    assert last(summary(first=1)) == answered(item("bank"))


def test_closed_accounts_are_left_out_and_renamed_ones_keep_their_days():
    rename = command("rename", name="Zed")
    close = command("close", "bob")
    assert last(rename, close, summary()) == answered(
        item("bank"), item("Zed", came_in=100, end=100)
    )


def test_only_reads():
    answers = run(*START, summary(), {"do": "audit"}, UNDO, summary())
    assert answers[-3] == {**OK, "commands": ["open", "open", "deposit"]}
    assert answers[-1]["accounts"][1] == item("ann")


def test_needs_no_owner_and_works_in_a_batch():
    owned = command("set_owner", owner="eve")
    batch = {"do": "batch", "commands": [NEXT, summary(2, first=1)]}
    assert last(owned, batch)["results"][1] == answered(item("bank"))
