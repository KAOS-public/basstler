import pytest

from commands import execute
from test_batch import ANN, OK, batch, deposit, new_bank, refused
from test_holds import run

OWNER = "Ann Lee"


def set_owner(owner, **more):
    return {"do": "set_owner", "account": "ann", "owner": owner, **more}


# Everything that needs the owner of "ann".
GUARDED = [
    {"do": "withdraw", "account": "ann", "amount": 1},
    {"do": "transfer", "from": "ann", "to": "bob", "amount": 1},
    {"do": "freeze", "account": "ann"},
    {"do": "unfreeze", "account": "ann"},
    {"do": "set_limit", "account": "ann", "limit": 5},
    {"do": "set_daily_limit", "account": "ann", "amount": 500},
    set_owner("Cy"),
    set_owner(None),
    {"do": "rename", "account": "ann", "name": "anna"},
    {"do": "hold", "account": "ann", "amount": 1},
    {"do": "release", "hold": 1},
    {"do": "capture", "hold": 1},
    {"do": "schedule", "from": "ann", "to": "bob", "amount": 1, "day": 5},
    {"do": "cancel_payment", "payment": 1},
]

FREE = [
    deposit(1),
    {"do": "transfer", "from": "bob", "to": "ann", "amount": 1},
    {"do": "schedule", "from": "bob", "to": "ann", "amount": 1, "day": 5},
    *({"do": do, "account": "ann"}
      for do in ("balance", "history", "holds", "available")),
    {"do": "accounts"}, {"do": "total"}, {"do": "audit"}, {"do": "payments"},
    {"do": "set_fee", "kind": "transfer", "rate": 1},
    {"do": "interest", "rate": 100},
    {"do": "next_day"},
    {"do": "undo"},
]


@pytest.fixture
def bank():
    return new_bank(
        ANN, {"do": "open", "account": "bob"}, deposit(100),
        deposit(100, "bob"),
        {"do": "hold", "account": "ann", "amount": 10},
        {"do": "schedule", "from": "ann", "to": "bob", "amount": 5, "day": 2},
        set_owner(OWNER))


def state(bank):
    reads = [{"do": "accounts"}, {"do": "audit"}, {"do": "payments"},
             {"do": "holds", "account": "ann"}]
    return [execute(bank, read) for read in reads]


@pytest.mark.parametrize("command", GUARDED)
@pytest.mark.parametrize("by", [{}, {"by": "Bob"}, {"by": " Ann Lee "},
                                {"by": "ann lee"}, {"by": None}])
def test_others_are_not_allowed(bank, command, by):
    before = state(bank)
    assert execute(bank, {**command, **by}) == refused("not_allowed")
    assert state(bank) == before


@pytest.mark.parametrize("command", GUARDED)
def test_the_owner_is_allowed(bank, command):
    assert execute(bank, {**command, "by": OWNER})["ok"]


@pytest.mark.parametrize("command", FREE)
def test_no_permission_needed(bank, command):
    assert execute(bank, command)["ok"]


def test_planned_payment_needs_none_when_due(bank):
    assert run(bank, "next_day") == {"ok": True, "day": 2, "failed": []}
    assert run(bank, "balance", account="bob")["balance"] == 105


def test_before_and_removal():
    bank = new_bank(ANN)
    assert execute(bank, set_owner(" Ann Lee ")) == {"ok": True,
                                                     "before": None}
    assert execute(bank, set_owner(None, by=OWNER)) == {"ok": True,
                                                        "before": OWNER}
    assert run(bank, "freeze", account="ann") == OK


@pytest.mark.parametrize("owner", ["", "  ", "x" * 13, 5])
def test_bad_owner_name(bank, owner):
    assert execute(bank, set_owner(owner)) == refused("bad_name")


@pytest.mark.parametrize("name", [5, ["ann"], {}])
def test_names_that_are_no_text(bank, name):
    assert run(bank, "open", account=name) == refused("bad_name")
    for command in GUARDED:
        for key in ("account", "from"):
            if key in command:
                request = {**command, key: name, "by": OWNER}
                assert execute(bank, request) == refused("unknown_account")


def test_owner_follows_rename(bank):
    assert run(bank, "rename", account="ann", name="anna", by=OWNER) == OK
    assert run(bank, "freeze", account="anna") == refused("not_allowed")
    assert run(bank, "open", account="ann") == OK
    assert run(bank, "freeze", account="ann") == OK


@pytest.mark.parametrize("setup, command, code", [
    ([], {"do": "withdraw", "account": "ann", "amount": 999}, "not_allowed"),
    ([], {"do": "close", "account": "ann"}, "not_allowed"),
    ([], {"do": "set_limit", "account": "ann", "limit": 0}, "not_allowed"),
    ([], {"do": "rename", "account": "ann", "name": "bob"}, "exists"),
    ([{"do": "freeze", "account": "ann", "by": OWNER}],
     {"do": "capture", "hold": 1}, "not_allowed"),
])
def test_place_in_error_order(bank, setup, command, code):
    for request in setup:
        assert execute(bank, request)["ok"]
    assert execute(bank, command) == refused(code)


def test_closed_comes_first():
    bank = new_bank(ANN, set_owner(OWNER), {"do": "close", "account": "ann",
                                            "by": OWNER})
    assert execute(bank, set_owner(None)) == refused("closed")


def test_each_command_in_a_batch_has_its_own_by(bank):
    withdraw = {"do": "withdraw", "account": "ann", "amount": 1}
    request = {**batch({**withdraw, "by": OWNER}, withdraw), "by": OWNER}
    assert execute(bank, request) == refused("not_allowed", at=1)


def test_undo_brings_back_the_earlier_owner(bank):
    assert run(bank, "undo") == OK
    assert run(bank, "freeze", account="ann") == OK
