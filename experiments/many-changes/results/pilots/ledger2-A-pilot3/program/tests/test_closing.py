import pytest

from helpers import pay, refused
from protocol import COMMANDS

OK = {"ok": True}
# Commands that do not refuse a closed account with `closed`.
STILL_ANSWERING = {"balance", "history"}
# (command, position) of the names that are to be new: they are only taken.
NEW_NAMES = {("open", 0), ("rename", 1)}
# Every name of every other command, so that later commands are covered too.
NAMING_PLACES = [
    (do, position)
    for do, command in COMMANDS.items()
    if do not in STILL_ANSWERING
    for position in range(len(command.names))
    if (do, position) not in NEW_NAMES
]


@pytest.fixture
def send(ask_ann):
    """Ann is closed after some use; Bob holds 50."""
    ask_ann("open")
    ask_ann("open", "bob")
    ask_ann("deposit", amount=10)
    ask_ann("withdraw", amount=10)
    ask_ann("deposit", "bob", amount=50)
    assert ask_ann("close") == OK
    return ask_ann


def request_naming(do, names):
    """A valid request for the command, with these names."""
    command = COMMANDS[do]
    fields = dict(zip(command.names, names))
    for value in command.values:
        # 2 rather than 1, as a `day` has to be later than today.
        fields[value.field] = "Bo" if value.field == "owner" else 2
    if command.name_list:
        # The names in a list are tried as receivers in test_split.py.
        fields[command.name_list.field] = [{"account": "bob", "weight": 1}]
    return fields


@pytest.mark.parametrize("do, position", NAMING_PLACES)
def test_every_other_command_naming_it_is_refused(send, do, position):
    names = ["bob", "bob"][: len(COMMANDS[do].names)]
    names[position] = "ann"
    assert send(do, **request_naming(do, names)) == refused("closed")
    assert send("balance", "bob") == {"ok": True, "balance": 50}
    assert send("balance") == {"ok": True, "balance": 0}


def test_still_answers_balance_and_history(send):
    assert send("balance") == {"ok": True, "balance": 0}
    assert [entry["amount"] for entry in send("history")["entries"]] == [10, -10]


def test_name_stays_taken(send):
    assert send("open") == refused("exists")


def test_leaves_the_list_of_accounts(send):
    names = [each["account"] for each in send("accounts")["accounts"]]
    assert names == ["bank", "bob"]
    assert send("accounts", first=1)["accounts"][0]["account"] == "bank"
    assert send("total") == {"ok": True, "total": 50}


@pytest.mark.parametrize(
    "source, target, code",
    [
        ("ann", "ann", "same_account"),
        ("ann", "eve", "unknown_account"),
        ("eve", "ann", "unknown_account"),
    ],
)
def test_errors_before_closed(send, source, target, code):
    assert pay(send, 1, source, target) == refused(code)


def test_closed_comes_before_frozen_and_insufficient(send):
    send("freeze", "bob")
    assert pay(send, 99, "bob", "ann") == refused("closed")
    assert pay(send, 99, "ann", "bob") == refused("closed")


def test_only_accepted_closing_is_audited(send):
    send("close")
    assert send("audit")["commands"].count("close") == 1


@pytest.mark.parametrize(
    "account, code",
    [
        ("bank", "reserved"),
        (" bank ", "reserved"),
        ("eve", "unknown_account"),
        ("  ", "bad_name"),
    ],
)
def test_refused_closing(send, account, code):
    assert send("close", account) == refused(code)


def test_bank_stays_reserved_when_frozen_or_not_empty(send):
    send("deposit", "bank", amount=1)
    send("freeze", "bank")
    assert send("close", "bank") == refused("reserved")


@pytest.mark.parametrize("amount", [50, -5])
def test_balance_must_be_zero(send, amount):
    send("open", "carl")
    send("set_limit", "carl", limit=5)
    send("deposit" if amount > 0 else "withdraw", "carl", amount=abs(amount))
    assert send("close", "carl") == refused("not_empty")
    send("freeze", "carl")
    assert send("close", "carl") == refused("not_empty")
    assert send("unfreeze", "carl") == OK


def test_empty_frozen_account_can_be_closed(send):
    send("open", "carl")
    send("freeze", "carl")
    assert send("close", "carl") == OK
    assert send("unfreeze", "carl") == refused("closed")
