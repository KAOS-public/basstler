import pytest

from test_audit import audit
from test_bank import accepted, refused, run
from test_history import entry, history
from test_undo import observe, undo


def batch(bank, *commands, **fields):
    return bank.handle({"do": "batch", "commands": list(commands), **fields})


def command(do, account="ann", **fields):
    return {"do": do, "account": account, **fields}


DEPOSIT = command("deposit", amount=5)
TRANSFER = {"do": "transfer", "from": "ann", "to": "bob", "amount": 30}


def test_runs_in_order_and_answers_every_result(two_accounts):
    answer = batch(two_accounts, DEPOSIT, TRANSFER, command("balance", "bob"))
    results = [accepted(balance=105), accepted(left=75), accepted(balance=30)]
    assert answer == accepted(results=results)


def test_empty_batch_is_accepted_and_listed(bank):
    assert batch(bank) == accepted(results=[])
    assert audit(bank)["commands"][-1] == "batch"


def test_batch_of_reads_is_listed_and_ignores_first(bank):
    reads = [command("balance"), command("balance")]
    answer = batch(bank, *reads, first=1)
    assert answer == accepted(results=[accepted(balance=100)] * 2)
    assert audit(bank)["commands"][-1] == "batch"


def test_command_in_a_batch_can_carry_first(bank):
    answer = batch(bank, {"do": "audit", "first": 1})
    assert answer == accepted(results=[accepted(commands=["open"])])


def test_audit_in_a_batch_lists_only_what_was_before(bank):
    answer = batch(bank, DEPOSIT, {"do": "audit"})
    assert answer["results"][1] == accepted(commands=["open", "deposit"])


def test_listed_once_with_the_history_of_its_commands(two_accounts):
    batch(two_accounts, DEPOSIT, TRANSFER)
    assert audit(two_accounts)["commands"] == ["open", "deposit", "open", "batch"]
    assert history(two_accounts)["entries"][1:] == [
        entry(2, "deposit", 5, 105),
        entry(3, "transfer", -30, 75),
    ]


def test_one_undo_takes_all_of_it_back(two_accounts):
    before = observe(two_accounts)
    batch(two_accounts, DEPOSIT, TRANSFER)
    assert undo(two_accounts) == accepted()
    assert observe(two_accounts) == before


def test_undo_of_a_later_change_keeps_the_batch(two_accounts):
    batch(two_accounts, DEPOSIT, TRANSFER)
    before = observe(two_accounts)
    run(two_accounts, "freeze")
    undo(two_accounts)
    assert observe(two_accounts) == before


@pytest.mark.parametrize(
    "failing, error",
    [
        (command("withdraw", amount=1000), "insufficient"),
        (command("deposit", "cat", amount=1), "unknown_account"),
        (command("deposit", amount=0), "bad_amount"),
        (command("open", " "), "bad_name"),
        (command("shut"), "unknown_command"),
        ({"do": ["undo"]}, "unknown_command"),
    ],
)
def test_one_refusal_refuses_all_and_changes_nothing(two_accounts, failing, error):
    run(two_accounts, "deposit", amount=1)
    before = observe(two_accounts)
    changes = [
        DEPOSIT,
        TRANSFER,
        command("open", "cat2"),
        command("hold", amount=1),
        command("freeze", "bob"),
    ]
    answer = batch(two_accounts, *changes, failing, DEPOSIT)
    assert answer == {**refused(error), "at": 5}
    assert observe(two_accounts) == before
    assert run(two_accounts, "hold", amount=1) == accepted(hold=1)
    assert run(two_accounts, "balance", "cat2") == refused("unknown_account")


def test_refusal_keeps_earlier_batches(bank):
    batch(bank, DEPOSIT)
    before = observe(bank)
    answer = batch(bank, command("open"))
    assert answer == {**refused("exists"), "at": 0}
    assert observe(bank) == before


@pytest.mark.parametrize("forbidden", [{"do": "undo"}, {"do": "batch", "commands": []}])
@pytest.mark.parametrize("earlier", [DEPOSIT, command("shut")])
def test_batch_or_undo_inside_is_a_bad_command(bank, forbidden, earlier):
    before = observe(bank)
    assert batch(bank, earlier, forbidden) == refused("bad_command")
    assert observe(bank) == before
