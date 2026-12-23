import pytest

from tests.answers import command, ok, refused


def item(account, start=0, came_in=0, out=0, fees=0, end=0):
    return {
        "account": account, "start": start, "in": came_in, "out": out, "fees": fees, "end": end
    }


@pytest.fixture
def two_days(send):
    """ann has 100 after day 1; on day 2 gets 50, sends 30 to bob and pays a fee of 5."""
    send("open", account="ann")
    send("open", account="bob")
    send("deposit", account="ann", amount=100)
    send("next_day")
    send("set_fee", kind="transfer", rate=1500)
    send("deposit", account="ann", amount=50)
    send("transfer", **{"from": "ann", "to": "bob", "amount": 30})
    return send


DAY_2 = [
    item("bank", came_in=5, end=5),
    item("ann", start=100, came_in=50, out=30, fees=5, end=115),
    item("bob", came_in=30, end=30),
]


def test_figures_of_a_day(two_days):
    assert two_days("summary", day=2) == ok(accounts=DAY_2)


def test_earlier_day_ignores_later_entries(two_days):
    assert two_days("summary", day=1) == ok(
        accounts=[item("bank"), item("ann", came_in=100, end=100), item("bob")]
    )


def test_day_without_entries_keeps_the_balance(two_days):
    two_days("next_day")
    assert two_days("summary", day=3) == ok(
        accounts=[
            item("bank", start=5, end=5),
            item("ann", start=115, end=115),
            item("bob", start=30, end=30),
        ]
    )


def test_in_and_out_are_not_netted_and_balances_can_be_negative(send):
    send("open", account="ann")
    send("set_limit", account="ann", limit=100)
    send("withdraw", account="ann", amount=40)
    send("deposit", account="ann", amount=10)
    send("withdraw", account="bank", amount=7)
    assert send("summary", day=1) == ok(
        accounts=[
            item("bank", out=7, end=-7),
            item("ann", came_in=10, out=40, end=-30),
        ]
    )


@pytest.mark.parametrize("day", [0, -1, 3, 10**100, 1.0, 2.0, True, "1", None, [], {}])
def test_bad_day(two_days, day):
    assert two_days("summary", day=day) == refused("bad_day")


def test_first_shortens_the_list_and_comes_before_the_day(two_days):
    assert two_days("summary", day=2, first=2) == ok(accounts=DAY_2[:2])
    assert two_days("summary", day=9, first=0) == refused("bad_amount")


def test_closed_accounts_are_left_out(two_days):
    two_days("open", account="eve")
    two_days("close", account="eve")
    assert two_days("summary", day=2) == ok(accounts=DAY_2)


def test_renamed_account_keeps_its_days(two_days):
    two_days("rename", account="bob", name="Al")
    names = [each["account"] for each in two_days("summary", day=2)["accounts"]]
    assert names == ["bank", "Al", "ann"]
    assert two_days("summary", day=2)["accounts"][1] == item("Al", came_in=30, end=30)


def test_needs_no_permission_and_is_neither_audited_nor_undone(two_days):
    two_days("set_owner", account="ann", owner="Ann")
    before = two_days("audit")
    assert two_days("summary", day=2) == ok(accounts=DAY_2)
    assert two_days("audit") == before
    two_days("undo")  # takes back set_owner
    two_days("undo")  # takes back the transfer
    assert two_days("summary", day=2)["accounts"][1] == item(
        "ann", start=100, came_in=50, end=150
    )


def test_in_a_batch(send):
    commands = [command("next_day"), command("summary", day=2)]
    assert send("batch", commands=commands)["results"][1] == ok(accounts=[item("bank")])
    assert send("batch", commands=[command("summary", day=3)]) == {
        "ok": False, "error": "bad_day", "at": 0
    }
