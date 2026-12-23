import pytest

from tests.answers import command, ok, refused

OWNER = "Ann Lee"


def pay(source, target, amount=1, **values):
    return {"from": source, "to": target, "amount": amount, **values}


@pytest.fixture
def owned(send):
    """ann, owned, with 100, hold 1 and payment 1 to bob; bob has no owner."""
    send("open", account="ann")
    send("open", account="bob")
    send("deposit", account="ann", amount=100)
    send("hold", account="ann", amount=10)
    send("schedule", **pay("ann", "bob", 5, day=2))
    send("set_owner", account="ann", owner=OWNER)
    return send


PROTECTED = [
    command("withdraw", account="ann", amount=1),
    command("transfer", **pay("ann", "bob")),
    command("split", **{"from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 1}),
    command("hold", account="ann", amount=1),
    command("release", hold=1),
    command("capture", hold=1),
    command("freeze", account="ann"),
    command("unfreeze", account="ann"),
    command("set_limit", account="ann", limit=1),
    command("set_daily_limit", account="ann", amount=1),
    command("set_owner", account="ann", owner="Bob"),
    command("set_owner", account="ann", owner=None),
    command("rename", account="ann", name="anna"),
    command("schedule", **pay("ann", "bob", day=3)),
    command("cancel_payment", payment=1),
]


@pytest.mark.parametrize("values", PROTECTED)
@pytest.mark.parametrize("by", [{}, {"by": "Bob"}, {"by": " Ann Lee"}, {"by": "ann lee"}, {"by": 1}])
def test_only_the_owner_may(owned, values, by):
    before = owned("audit")
    assert owned(**values, **by) == refused("not_allowed")
    assert owned("audit") == before


@pytest.mark.parametrize("values", PROTECTED)
def test_the_owner_may(owned, values):
    assert owned(**values, by=OWNER)["ok"] is True


def test_closing_needs_the_owner(send):
    send("open", account="ann")
    send("set_owner", account="ann", owner=OWNER)
    assert send("close", account="ann") == refused("not_allowed")
    assert send("close", account="ann", by=OWNER) == ok()


def test_closing_a_payee_would_end_the_owners_payment(owned):
    assert owned("close", account="bob") == refused("not_allowed")
    assert owned("close", account="bob", by=OWNER) == ok()


@pytest.mark.parametrize("values", [
    command("deposit", account="ann", amount=1),
    command("transfer", **pay("bank", "ann")),
    command("schedule", **pay("bank", "ann", day=3)),
    command("balance", account="ann"),
    command("history", account="ann"),
    command("holds", account="ann"),
    command("available", account="ann"),
    command("set_fee", kind="transfer", rate=1),
    command("interest", rate=100),
    command("next_day"),
    command("undo"),
])
def test_needs_no_permission(owned, values):
    assert owned(**values)["ok"] is True


def test_planned_payments_need_none_on_their_day(owned):
    assert owned("next_day") == ok(day=2, failed=[])
    assert owned("balance", account="bob") == ok(balance=5)


def test_set_owner_answers_before_and_trims(send):
    send("open", account="ann")
    assert send("set_owner", account="ann", owner="  Ann Lee ") == ok(before=None)
    assert send("set_owner", account="ann", owner=None, by=OWNER) == ok(before=OWNER)
    assert send("withdraw", account="ann", amount=1) == refused("insufficient")


@pytest.mark.parametrize("owner", ["", "  ", "a" * 13])
def test_bad_owner_name(send, owner):
    assert send("set_owner", account="eve", owner=owner) == refused("bad_name")


def test_set_owner_errors(owned):
    assert owned("set_owner", account="eve", owner="x") == refused("unknown_account")
    owned("close", account="bob", by=OWNER)
    assert owned("set_owner", account="bob", owner="x") == refused("closed")


def test_bank_can_have_an_owner(send):
    send("open", account="ann")
    send("set_owner", account="bank", owner=OWNER)
    assert send("transfer", **pay("bank", "ann")) == refused("not_allowed")
    assert send("transfer", **pay("bank", "ann", by=OWNER)) == ok(left=None)


def test_order_of_errors(owned):
    owned("freeze", account="ann", by=OWNER)
    assert owned("withdraw", account="ann", amount=999) == refused("not_allowed")
    assert owned("capture", hold=1) == refused("not_allowed")
    assert owned("close", account="ann") == refused("not_allowed")
    assert owned("set_limit", account="ann", limit=0) == refused("not_allowed")
    assert owned("transfer", **pay("ann", "ann")) == refused("same_account")
    assert owned("rename", account="ann", name="bob") == refused("exists")


def test_closed_comes_before_not_allowed(send):
    send("open", account="ann")
    send("open", account="bob")
    send("set_owner", account="ann", owner=OWNER)
    send("close", account="bob")
    assert send("transfer", **pay("ann", "bob")) == refused("closed")


def test_the_owner_moves_with_a_renaming(owned):
    owned("rename", account="ann", name="anna", by=OWNER)
    assert owned("withdraw", account="anna", amount=1) == refused("not_allowed")
    owned("open", account="ann")
    assert owned("set_limit", account="ann", limit=1) == ok(before=0)


def test_in_a_batch_each_command_has_its_own_by(owned):
    withdraw = command("withdraw", account="ann", amount=1)
    commands = [{**withdraw, "by": OWNER}, withdraw]
    answer = owned("batch", commands=commands, by=OWNER)
    assert answer == {**refused("not_allowed"), "at": 1}
    assert owned("balance", account="ann") == ok(balance=100)
    assert owned("batch", commands=commands[:1])["ok"] is True


def test_undo_brings_back_the_earlier_owner(owned):
    owned("set_owner", account="ann", owner="Bob", by=OWNER)
    owned("undo")
    assert owned("withdraw", account="ann", amount=1, by=OWNER)["ok"] is True
