import pytest

from bank import Bank
from commands import answer

OK = {"ok": True}


def deposit(amount, account="ann"):
    return {"do": "deposit", "account": account, "amount": amount}


def transfer(amount):
    return {"do": "transfer", "from": "ann", "to": "bob", "amount": amount}


def batch(bank, *commands, **more):
    return answer(bank, {"do": "batch", "commands": list(commands), **more})


def refused(code, **more):
    return {"ok": False, "error": code, **more}


@pytest.fixture
def bank():
    bank = Bank()
    for name in ("ann", "bob"):
        assert answer(bank, {"do": "open", "account": name}) == OK
    return bank


def state(bank):
    requests = [{"do": "audit"}, {"do": "accounts"}]
    for account in ("ann", "bob", "bank"):
        requests += [{"do": do, "account": account} for do in ("history", "holds")]
    return [answer(bank, request) for request in requests]


def test_answers_of_the_commands_in_order(bank):
    assert batch(bank, deposit(500), transfer(100)) == {
        "ok": True,
        "results": [{"ok": True, "balance": 500}, {"ok": True, "left": 400}],
    }


def test_empty_batch_is_accepted_and_counts(bank):
    assert batch(bank) == {"ok": True, "results": []}
    assert answer(bank, {"do": "audit"})["commands"] == ["open", "open", "batch"]


@pytest.mark.parametrize(
    "bad, code",
    [
        (transfer(999), "insufficient"),
        (deposit(0), "bad_amount"),
        (deposit(1, "eve"), "unknown_account"),
        ({"do": "nap"}, "unknown_command"),
        ({"do": "open", "account": "ann"}, "exists"),
    ],
)
def test_one_refusal_refuses_all_and_changes_nothing(bank, bad, code):
    before = state(bank)
    changes = [
        deposit(500),
        {"do": "hold", "account": "ann", "amount": 5},
        {"do": "set_fee", "kind": "transfer", "rate": 100},
        transfer(100),
        {"do": "open", "account": "eve2"},
    ]
    assert batch(bank, *changes, bad, deposit(1)) == refused(code, at=5)
    assert state(bank) == before
    # Fees, hold numbers and history numbers are as before too.
    assert answer(bank, deposit(10))["ok"]
    assert answer(bank, transfer(10)) == {"ok": True, "left": 0}
    assert answer(bank, {"do": "history", "account": "ann"})["entries"][0]["number"] == 1
    assert answer(bank, {"do": "hold", "account": "bank", "amount": 1})["hold"] == 1


def test_position_starts_at_zero(bank):
    assert batch(bank, transfer(1)) == refused("insufficient", at=0)


@pytest.mark.parametrize("inner", [{"do": "undo"}, {"do": "batch", "commands": []}])
@pytest.mark.parametrize("earlier", [deposit(5), transfer(999), {"do": "nap"}])
def test_batch_or_undo_inside_is_a_bad_command(bank, inner, earlier):
    before = state(bank)
    assert batch(bank, earlier, inner) == refused("bad_command")
    assert state(bank) == before


def test_listed_once_and_undone_as_one(bank):
    before = state(bank)
    batch(bank, deposit(500), transfer(100))
    assert answer(bank, {"do": "audit"})["commands"] == ["open", "open", "batch"]
    assert answer(bank, {"do": "undo"}) == OK
    assert state(bank) == before


def test_history_entries_are_those_of_the_commands(bank):
    batch(bank, deposit(500), transfer(100))
    entries = answer(bank, {"do": "history", "account": "ann"})["entries"]
    assert [(entry["number"], entry["kind"]) for entry in entries] == [
        (1, "deposit"),
        (2, "transfer"),
    ]


def test_reading_commands_inside(bank):
    result = batch(bank, deposit(1), deposit(2), {"do": "audit", "first": 1}, first=1)
    assert len(result["results"]) == 3
    assert result["results"][2] == {"ok": True, "commands": ["open"]}


def test_changing_the_request_afterwards_does_not_change_what_is_replayed(bank):
    inner = deposit(5)
    batch(bank, inner)
    inner["amount"] = 7
    answer(bank, deposit(1))
    answer(bank, {"do": "undo"})
    assert answer(bank, {"do": "balance", "account": "ann"}) == {"ok": True, "balance": 5}
