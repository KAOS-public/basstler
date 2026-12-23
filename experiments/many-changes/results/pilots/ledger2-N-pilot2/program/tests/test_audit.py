import pytest


def audit(run, **fields):
    reply = run("audit", **fields)
    assert reply.keys() == {"ok", "commands"} and reply["ok"]
    return reply["commands"]


DONE = ["open", "open", "deposit", "withdraw", "transfer"]


def test_nothing_accepted_yet(run):
    assert audit(run) == []


def test_lists_accepted_commands_oldest_first(busy):
    assert audit(busy) == DONE


def test_commands_without_a_history_entry_are_listed(busy):
    busy("set_limit", account="ann", limit=5)
    busy("freeze", account="ann")
    busy("freeze", account="ann")
    busy("unfreeze", account="ann")
    assert audit(busy) == DONE + ["set_limit", "freeze", "freeze", "unfreeze"]


@pytest.mark.parametrize(
    "do, fields",
    [("balance", {"account": "ann"}), ("history", {"account": "ann"}), ("audit", {})],
)
def test_commands_that_only_read_are_left_out(busy, do, fields):
    assert busy(do, **fields)["ok"]
    assert audit(busy) == DONE


@pytest.mark.parametrize(
    "do, fields",
    [
        ("open", {"account": "ann"}),
        ("open", {"account": " "}),
        ("deposit", {"account": "ann", "amount": 0}),
        ("withdraw", {"account": "ann", "amount": 999}),
        ("freeze", {"account": "eve"}),
        ("nope", {}),
    ],
)
def test_refused_commands_are_left_out(busy, do, fields):
    assert not busy(do, **fields)["ok"]
    assert audit(busy) == DONE


@pytest.mark.parametrize("first", [1, 3, 10**30])
def test_first_shortens_the_list(busy, first):
    assert audit(busy, first=first) == DONE[:first]
    assert audit(busy) == DONE


@pytest.mark.parametrize("first", [0, -1, 1.0, True, "1", None])
def test_bad_first(busy, first):
    assert busy("audit", first=first) == {"ok": False, "error": "bad_amount"}


def test_changing_the_answer_does_not_change_the_log(busy):
    audit(busy).clear()
    assert audit(busy) == DONE
