import pytest

from test_accounts import ask, refused, transfer

from bank import Bank
from history import History


def entry(number, kind, amount, balance, day=1):
    return {
        "number": number,
        "kind": kind,
        "amount": amount,
        "balance": balance,
        "day": day,
    }


def history(bank, account="ann", **fields):
    return ask(bank, "history", account, **fields)


def listed(*entries):
    return {"ok": True, "entries": list(entries)}


@pytest.fixture
def bank():
    bank = Bank()
    ask(bank, "open")
    ask(bank, "open", "bob")
    return bank


@pytest.fixture
def busy_bank(bank):
    ask(bank, "deposit", amount=500)
    ask(bank, "withdraw", amount=200)
    transfer(bank, amount=100)
    return bank


def test_new_account_has_no_entries(bank):
    assert history(bank) == listed()


def test_every_change_is_recorded_oldest_first(busy_bank):
    assert history(busy_bank) == listed(
        entry(1, "deposit", 500, 500),
        entry(2, "withdraw", -200, 300),
        entry(3, "transfer", -100, 200),
    )
    assert history(busy_bank, "bob") == listed(entry(4, "transfer", 100, 100))


def test_source_of_a_transfer_is_numbered_first(bank):
    ask(bank, "deposit", "bob", amount=5)
    transfer(bank, "bob", "ann", 5)
    assert history(bank, "bob")["entries"][-1] == entry(2, "transfer", -5, 0)
    assert history(bank) == listed(entry(3, "transfer", 5, 5))


@pytest.mark.parametrize(
    "command",
    [
        {"do": "deposit", "account": "ann", "amount": 0},
        {"do": "withdraw", "account": "ann", "amount": 301},
        {"do": "transfer", "from": "ann", "to": "ann", "amount": 1},
        {"do": "transfer", "from": "ann", "to": "eve", "amount": 1},
        {"do": "open", "account": "ann"},
    ],
)
def test_refused_command_records_nothing(busy_bank, command):
    before = history(busy_bank)
    assert not busy_bank.answer(command)["ok"]
    assert history(busy_bank) == before
    ask(busy_bank, "deposit", amount=1)
    assert history(busy_bank)["entries"][-1]["number"] == 5


def test_change_of_zero_is_not_recorded():
    record = History()
    record.record(1, "ann", "deposit", 0, 0)
    assert record.entries_of("ann") == []
    record.record(1, "ann", "deposit", 1, 1)
    assert record.entries_of("ann") == [entry(1, "deposit", 1, 1)]


def test_changing_an_answer_leaves_the_history_alone(busy_bank):
    history(busy_bank)["entries"][0]["amount"] = 0
    assert history(busy_bank)["entries"][0]["amount"] == 500


@pytest.mark.parametrize("first, numbers", [(1, [1]), (2, [1, 2])])
def test_first_keeps_the_first_entries(busy_bank, first, numbers):
    entries = history(busy_bank, first=first)["entries"]
    assert [e["number"] for e in entries] == numbers


def test_first_beyond_the_end_keeps_all(busy_bank):
    assert history(busy_bank, first=99) == history(busy_bank)


@pytest.mark.parametrize("first", [0, -1, 1.5, True, "1", None])
@pytest.mark.parametrize("account", ["ann", "eve"])
def test_bad_first(busy_bank, first, account):
    assert history(busy_bank, account, first=first) == refused("bad_amount")


def test_history_of_unknown_account(bank):
    assert history(bank, "eve", first=1) == refused("unknown_account")
