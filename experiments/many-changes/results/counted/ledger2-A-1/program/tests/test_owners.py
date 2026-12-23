import pytest

from test_accounts import OK, Bank, command, refused
from test_audit import audit, commands
from test_limits import before

OWNER = "Ann Lee"
BY = {"by": OWNER}


def transfer(source="ann", target="bob", amount=10, **fields):
    return {"do": "transfer", "from": source, "to": target, "amount": amount, **fields}


def schedule(source="ann", target="bob", **fields):
    return {**transfer(source, target, **fields), "do": "schedule", "day": 2}


def set_owner(owner, account="ann", **fields):
    return command("set_owner", account, owner=owner, **fields)


def accepted(bank, *steps):
    for each in steps:
        assert bank.handle(each)["ok"] is True
    return bank


def balance(bank, account="ann"):
    return bank.handle(command("balance", account))["balance"]


@pytest.fixture
def owned():
    """ann has 300, of which 50 are on hold 1, a payment 1 to bob and an owner."""
    return accepted(
        Bank(),
        command("open"),
        command("open", "bob"),
        command("deposit", amount=300),
        command("hold", amount=50),
        schedule(),
        set_owner(OWNER),
    )


GUARDED = [
    command("withdraw", amount=1),
    transfer(),
    {
        "do": "split",
        "from": "ann",
        "to": [{"account": "bob", "weight": 1}],
        "amount": 1,
    },
    schedule(),
    command("hold", amount=1),
    {"do": "release", "hold": 1},
    {"do": "capture", "hold": 1},
    {"do": "cancel_payment", "payment": 1},
    command("freeze"),
    command("unfreeze"),
    command("set_limit", limit=5),
    command("set_daily_limit", amount=5),
    set_owner(None),
    command("rename", name="anna"),
    command("close"),
]


@pytest.mark.parametrize("giver", [{}, {"by": "Bob"}, {"by": "ann lee"}, {"by": None}])
@pytest.mark.parametrize("guarded", GUARDED)
def test_only_the_owner_may(owned, guarded, giver):
    log = audit(owned)
    assert owned.handle({**guarded, **giver}) == refused("not_allowed")
    assert audit(owned) == log
    assert balance(owned) == 300


@pytest.mark.parametrize(
    "guarded", [each for each in GUARDED if each["do"] != "close"]
)
def test_the_owner_may(owned, guarded):
    assert owned.handle({**guarded, **BY})["ok"] is True


def test_the_owner_may_close():
    bank = accepted(Bank(), command("open"), set_owner(OWNER))
    assert bank.handle(command("close", **BY)) == OK
    assert bank.handle(command("freeze")) == refused("closed")


def test_answers_the_owner_valid_until_then():
    bank = accepted(Bank(), command("open"))
    assert bank.handle(set_owner(OWNER)) == before(None)
    assert bank.handle(set_owner("Bob", **BY)) == before(OWNER)
    assert bank.handle(set_owner(None, **BY)) == refused("not_allowed")
    assert bank.handle(set_owner(None, by="Bob")) == before("Bob")
    assert bank.handle(command("withdraw", amount=1)) == refused("insufficient")


@pytest.mark.parametrize("owner", [1, True, ["Ann"], {}])
def test_bad_owner(owned, owner):
    assert owned.handle(set_owner(owner, "eve")) == refused("bad_name")


def test_missing_account(owned):
    assert owned.handle(set_owner(OWNER, "eve")) == refused("unknown_account")


@pytest.mark.parametrize(
    "free",
    [
        command("deposit", amount=1),
        transfer("bob", "ann"),
        schedule("bob", "ann"),
        command("balance"),
        command("history"),
        command("holds"),
        command("available"),
        {"do": "payments"},
        {"do": "accounts"},
        {"do": "set_fee", "kind": "withdraw", "rate": 1},
        {"do": "interest", "rate": 1},
        {"do": "next_day"},
        {"do": "undo"},
    ],
)
def test_needs_no_permission(owned, free):
    accepted(owned, command("deposit", "bob", amount=100), free)


def test_planned_payments_need_none(owned):
    assert owned.handle({"do": "next_day"})["failed"] == []
    assert balance(owned, "bob") == 10


def test_interest_needs_none_from_the_owner_of_the_bank(owned):
    accepted(owned, set_owner(OWNER, "bank"), {"do": "interest", "rate": 100})
    assert balance(owned, "bank") == -3
    assert owned.handle(transfer("bank", "bob")) == refused("not_allowed")


@pytest.mark.parametrize(
    "refused_command, error",
    [
        (command("withdraw", amount=1000), "not_allowed"),
        (command("hold", amount=1000), "not_allowed"),
        (command("close"), "not_allowed"),
        (command("rename", name="bob"), "exists"),
        (transfer(target="eve"), "unknown_account"),
    ],
)
def test_order_of_errors(owned, refused_command, error):
    assert owned.handle(refused_command) == refused(error)


def test_not_allowed_comes_before_frozen(owned):
    accepted(owned, command("freeze", **BY))
    assert owned.handle(transfer()) == refused("not_allowed")
    assert owned.handle({"do": "capture", "hold": 1}) == refused("not_allowed")


def test_closed_comes_before_not_allowed(owned):
    accepted(owned, command("close", "bob"))
    assert owned.handle(transfer()) == refused("closed")


def test_the_owner_stays_when_renamed(owned):
    accepted(owned, command("rename", name="anna", **BY), command("open"))
    assert owned.handle(command("freeze", "anna")) == refused("not_allowed")
    assert owned.handle(command("freeze")) == OK


def test_each_command_of_a_batch_has_its_own_giver(owned):
    steps = [command("withdraw", amount=1, **BY), command("withdraw", amount=1)]
    batch = {"do": "batch", "commands": steps, **BY}
    assert owned.handle(batch) == {**refused("not_allowed"), "at": 1}
    assert balance(owned) == 300


def test_undo_takes_back_the_owner(owned):
    accepted(owned, command("withdraw", amount=1, **BY), {"do": "undo"})
    assert balance(owned) == 300
    accepted(owned, {"do": "undo"}, command("withdraw", amount=1))


def test_audit_names_the_command():
    bank = accepted(Bank(), command("open"), set_owner(OWNER))
    assert audit(bank) == commands("open", "set_owner")
