import pytest

from test_accounts import ask, refused

from bank import Bank

OWNER = "Ann Lee"
OK = {"ok": True}

# Each needs the permission of ann's owner, with ann as set up in `bank`.
NEEDS_OWNER = [
    {"do": "withdraw", "account": "ann", "amount": 1},
    {"do": "transfer", "from": "ann", "to": "bob", "amount": 1},
    {"do": "hold", "account": "ann", "amount": 1},
    {
        "do": "split",
        "from": "ann",
        "to": [{"account": "bob", "weight": 1}],
        "amount": 1,
    },
    {"do": "release", "hold": 1},
    {"do": "capture", "hold": 1},
    {"do": "schedule", "from": "ann", "to": "bob", "amount": 1, "day": 9},
    {"do": "cancel_payment", "payment": 1},
    {"do": "freeze", "account": "ann"},
    {"do": "unfreeze", "account": "ann"},
    {"do": "set_limit", "account": "ann", "limit": 5},
    {"do": "set_daily_limit", "account": "ann", "amount": 500},
    {"do": "set_minimum", "account": "ann", "amount": 5},
    {"do": "set_owner", "account": "ann", "owner": "Eve"},
    {"do": "rename", "account": "ann", "name": "anna"},
]

NEEDS_NONE = [
    {"do": "open", "account": "eve"},
    {"do": "deposit", "account": "ann", "amount": 1},
    {"do": "transfer", "from": "bob", "to": "ann", "amount": 1},
    {
        "do": "split",
        "from": "bob",
        "to": [{"account": "ann", "weight": 1}],
        "amount": 1,
    },
    {"do": "schedule", "from": "bob", "to": "ann", "amount": 1, "day": 9},
    {"do": "set_fee", "kind": "withdraw", "rate": 1},
    {"do": "interest", "rate": 100},
    {"do": "next_day"},
    {"do": "undo"},
    {"do": "balance", "account": "ann"},
    {"do": "history", "account": "ann"},
    {"do": "holds", "account": "ann"},
    {"do": "available", "account": "ann"},
    {"do": "payments"},
]


def set_owner(bank, owner=OWNER, account="ann", **fields):
    command = {"do": "set_owner", "account": account, "owner": owner}
    return bank.answer({**command, **fields})


@pytest.fixture
def bank():
    """ann is owned and has 100, hold 1 and payment 1; bob has 100."""
    bank = Bank()
    for name in ("ann", "bob"):
        ask(bank, "open", name)
        ask(bank, "deposit", name, amount=100)
    ask(bank, "hold", amount=10)
    bank.answer(NEEDS_OWNER[6])
    set_owner(bank)
    return bank


@pytest.mark.parametrize("command", NEEDS_OWNER, ids=lambda c: c["do"])
@pytest.mark.parametrize("by", [{}, {"by": "Eve"}, {"by": f" {OWNER}"}])
def test_refused_without_the_owner(bank, command, by):
    audit = ask(bank, "audit")
    assert bank.answer({**command, **by}) == refused("not_allowed")
    assert ask(bank, "audit") == audit


@pytest.mark.parametrize("command", NEEDS_OWNER, ids=lambda c: c["do"])
def test_accepted_from_the_owner(bank, command):
    assert bank.answer({**command, "by": OWNER})["ok"]


def test_close_needs_the_owner(bank):
    set_owner(bank, account="bob")
    ask(bank, "withdraw", "bob", amount=100, by=OWNER)
    assert ask(bank, "close", "bob") == refused("not_allowed")
    assert ask(bank, "close", "bob", by=OWNER) == OK


@pytest.mark.parametrize("command", NEEDS_NONE, ids=lambda c: c["do"])
def test_needs_no_permission(bank, command):
    assert bank.answer(command)["ok"]


def test_every_changing_command_is_covered():
    """A new command must be put into one of the lists above."""
    covered = {command["do"] for command in NEEDS_OWNER + NEEDS_NONE}
    assert set(Bank()._changes) - covered == {"close", "batch"}


def test_set_owner_answers_the_owner_before(bank):
    assert set_owner(bank, "  Bo  ", by=OWNER) == {"ok": True, "before": OWNER}
    assert set_owner(bank, None, by="Bo") == {"ok": True, "before": "Bo"}
    assert set_owner(bank, "Eve") == {"ok": True, "before": None}


def test_without_owner_anyone_may_act(bank):
    set_owner(bank, None, by=OWNER)
    assert ask(bank, "withdraw", amount=1)["ok"]
    assert ask(bank, "withdraw", amount=1, by="Eve")["ok"]


@pytest.mark.parametrize(
    "owner, account, error",
    [
        (" ", "eve", "bad_name"),
        ("x" * 13, "ann", "bad_name"),
        ("Eve", "eve", "unknown_account"),
    ],
)
def test_refused_set_owner(bank, owner, account, error):
    assert set_owner(bank, owner, account) == refused(error)


@pytest.mark.parametrize(
    "command, error",
    [
        ({"do": "withdraw", "account": "ann", "amount": 999}, "not_allowed"),
        ({"do": "set_limit", "account": "ann", "limit": -1}, "bad_amount"),
        ({"do": "close", "account": "ann"}, "not_allowed"),
        ({"do": "transfer", "from": "ann", "to": "ann", "amount": 1}, "same_account"),
        ({"do": "rename", "account": "ann", "name": "bob"}, "exists"),
        ({"do": "release", "hold": 9}, "unknown_hold"),
    ],
)
def test_order_of_errors(bank, command, error):
    assert bank.answer(command) == refused(error)


def test_not_allowed_stands_before_frozen(bank):
    ask(bank, "freeze", by=OWNER)
    assert ask(bank, "withdraw", amount=1) == refused("not_allowed")


def test_closed_stands_before_not_allowed(bank):
    set_owner(bank, account="bob")
    ask(bank, "withdraw", "bob", amount=100, by=OWNER)
    ask(bank, "close", "bob", by=OWNER)
    assert ask(bank, "freeze", "bob") == refused("closed")


def test_bank_can_have_an_owner(bank):
    set_owner(bank, account="bank")
    assert ask(bank, "withdraw", "bank", amount=1) == refused("not_allowed")
    assert ask(bank, "close", "bank") == refused("reserved")
    assert bank.answer({"do": "interest", "rate": 100})["ok"]


def test_planned_payment_runs_without_permission(bank):
    set_owner(bank, "Bo", by=OWNER)
    for _ in range(8):
        assert bank.answer({"do": "next_day"})["failed"] == []
    assert ask(bank, "balance") == {"ok": True, "balance": 99}


def test_owner_moves_with_a_rename(bank):
    ask(bank, "rename", name="anna", by=OWNER)
    assert ask(bank, "withdraw", "anna", amount=1) == refused("not_allowed")
    ask(bank, "open")
    assert ask(bank, "freeze") == OK


def test_each_command_in_a_batch_carries_its_own_by(bank):
    command = {"do": "withdraw", "account": "ann", "amount": 1}
    commands = [{**command, "by": OWNER}, command]
    answer = bank.answer({"do": "batch", "commands": commands, "by": OWNER})
    assert answer == {"ok": False, "error": "not_allowed", "at": 1}
    assert ask(bank, "balance") == {"ok": True, "balance": 100}


def test_undo_takes_back_a_new_owner(bank):
    set_owner(bank, "Bo", by=OWNER)
    assert ask(bank, "undo") == OK
    assert ask(bank, "withdraw", amount=1, by="Bo") == refused("not_allowed")
    assert ask(bank, "withdraw", amount=1, by=OWNER)["ok"]
