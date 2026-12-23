import pytest

from protocol import COMMANDS


@pytest.fixture
def send(ask):
    return ask


def audited(*names):
    return {"ok": True, "commands": list(names)}


def test_nothing_accepted_yet(send):
    assert send("audit") == audited()


def test_lists_every_accepted_change_oldest_first(send):
    send("open", account="ann")
    send("open", account="bob")
    send("deposit", account="ann", amount=10)
    send("withdraw", account="ann", amount=1)
    send("transfer", **{"from": "ann", "to": "bob", "amount": 1})
    send("set_limit", account="ann", limit=5)
    send("freeze", account="ann")
    send("freeze", account="ann")
    send("unfreeze", account="ann")
    assert send("audit") == audited(
        "open",
        "open",
        "deposit",
        "withdraw",
        "transfer",
        "set_limit",
        "freeze",
        "freeze",
        "unfreeze",
    )


def test_leaves_out_refused_commands_and_reads(send):
    send("open", account="ann")
    send("open", account="ann")
    send("withdraw", account="ann", amount=1)
    send("deposit", account="ann", amount=0)
    send("deposit", account="", amount=1)
    send("nope")
    send("balance", account="ann")
    send("history", account="ann")
    send("audit")
    assert send("audit") == audited("open")


def test_first_keeps_only_the_oldest_names(send):
    send("open", account="ann")
    send("deposit", account="ann", amount=1)
    assert send("audit", first=1) == audited("open")
    assert send("audit", first=9) == audited("open", "deposit")


def test_bad_first(send):
    assert send("audit", first=0) == {"ok": False, "error": "bad_amount"}


def test_answer_does_not_change_later(send):
    before = send("audit")
    send("open", account="ann")
    assert before == audited()


def test_only_the_reading_commands_are_left_out():
    reading = {name for name, command in COMMANDS.items() if command.only_reads}
    assert reading == {
        "balance",
        "history",
        "accounts",
        "total",
        "audit",
        "holds",
        "available",
        "payments",
        "summary",
    }
