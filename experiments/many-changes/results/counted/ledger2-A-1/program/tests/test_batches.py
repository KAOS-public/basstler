import pytest

from test_accounts import OK, Bank, command, refused
from test_audit import audit, commands
from test_undo import UNDO, everything, prepared

TRANSFER = {"do": "transfer", "from": "ann", "to": "bob", "amount": 100}


def batch(*inner):
    return {"do": "batch", "commands": list(inner)}


def refused_at(error, position):
    return {**refused(error), "at": position}


def test_runs_in_order_and_answers_with_every_answer():
    bank = Bank()
    answer = bank.handle(
        batch(
            command("open"),
            command("open", "bob"),
            command("deposit", amount=150),
            TRANSFER,
            command("balance", "bob"),
        )
    )
    assert answer == {
        "ok": True,
        "results": [
            OK,
            OK,
            {"ok": True, "balance": 150},
            {"ok": True, "left": 50},
            {"ok": True, "balance": 100},
        ],
    }


def test_empty_batch():
    bank = Bank()
    assert bank.handle(batch()) == {"ok": True, "results": []}
    assert audit(bank) == commands("batch")


# Changes of every sort, among them ones that give out numbers.
DONE_BEFORE_THE_REFUSAL = [
    command("open", "zed"),
    command("close", "eve"),
    command("deposit", amount=5),
    TRANSFER,
    command("freeze"),
    command("unfreeze"),
    command("set_limit", limit=7),
    command("set_fee", kind="withdraw", rate=500),
    command("hold", amount=10),
    command("release", hold=1),
    command("capture", hold=2),
]


@pytest.mark.parametrize(
    "bad, error",
    [
        (command("withdraw", "bob", amount=10**6), "insufficient"),
        (command("withdraw", amount=10**6), "over_daily_limit"),
        (command("deposit", amount=0), "bad_amount"),
        (command("open"), "exists"),
        (command("fly"), "unknown_command"),
        (command(["batch"]), "unknown_command"),
    ],
)
def test_a_refusal_takes_back_the_whole_batch(bad, error):
    bank = prepared()
    answer = bank.handle(batch(*DONE_BEFORE_THE_REFUSAL, bad, command("fly")))
    assert answer == refused_at(error, len(DONE_BEFORE_THE_REFUSAL))
    assert everything(bank) == everything(prepared())


def test_refusal_of_the_first_command():
    bank = Bank()
    answer = bank.handle(batch(command("balance")))
    assert answer == refused_at("unknown_account", 0)
    assert audit(bank) == commands()


@pytest.mark.parametrize("inner", [batch(), UNDO], ids=["batch", "undo"])
def test_batch_and_undo_are_not_allowed_inside(inner):
    bank = Bank()
    # Also an earlier command that would be refused does not matter.
    answer = bank.handle(batch(command("open"), command("balance", "x"), inner))
    assert answer == refused("bad_command")
    assert audit(bank) == commands()


def test_listed_once_and_undone_as_a_whole():
    bank = prepared()
    before = audit(bank)["commands"]
    assert bank.handle(batch(*DONE_BEFORE_THE_REFUSAL))["ok"] is True
    assert audit(bank) == commands(*before, "batch")
    assert bank.handle(UNDO) == OK
    assert everything(bank) == everything(prepared())


def test_history_has_the_entries_of_the_commands():
    bank = Bank()
    bank.handle(batch(command("open"), command("deposit", amount=5)))
    entry = {"number": 1, "kind": "deposit", "amount": 5, "balance": 5, "day": 1}
    assert bank.handle(command("history")) == {"ok": True, "entries": [entry]}


def test_later_changes_to_a_given_batch_do_not_matter():
    bank = Bank()
    given = batch(command("open"))
    bank.handle(given)
    given["commands"][0]["account"] = "bob"
    bank.handle(command("freeze"))
    assert bank.handle(UNDO) == OK
    assert bank.handle(command("balance")) == {"ok": True, "balance": 0}
