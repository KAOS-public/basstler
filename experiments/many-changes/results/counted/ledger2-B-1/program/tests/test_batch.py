import pytest

from test_accounts import OK, command, last, refused, run
from test_transfers import ANN_AND_BOB, transfer
from test_undo import BEFORE, CHANGES, NOTHING, PROBE, UNDO, on_hold, probe


def batch(*commands):
    return {"do": "batch", "commands": list(commands)}


def failed(code, at):
    return {**refused(code), "at": at}


AUDIT = {"do": "audit"}


def test_answers_with_the_answers_of_its_commands():
    steps = [command("deposit", amount=50), transfer(amount=20), command("balance")]
    alone = run(*ANN_AND_BOB, *steps)[len(ANN_AND_BOB) :]
    assert last(*ANN_AND_BOB, batch(*steps)) == {**OK, "results": alone}


def test_empty_batch_is_one_command():
    answers = run(batch(), AUDIT, UNDO, AUDIT, UNDO)
    assert answers == [
        {**OK, "results": []},
        {**OK, "commands": ["batch"]},
        OK,
        {**OK, "commands": []},
        NOTHING,
    ]


@pytest.mark.parametrize("step", CHANGES, ids=lambda step: step["do"])
def test_refused_batch_changes_nothing(step):
    answers = run(*BEFORE, batch(step, {"do": "nothing"}), *PROBE)
    assert answers[len(BEFORE)] == failed("unknown_command", 1)
    assert answers[len(BEFORE) + 1 :] == probe(*BEFORE)


def test_refused_batch_is_not_taken_back_by_undo():
    deposit = command("deposit", amount=1)
    answers = run(
        command("open"),
        batch(deposit, command("open")),
        UNDO,
        command("balance"),
    )
    assert answers[1:] == [failed("exists", 1), OK, refused("unknown_account")]


def test_first_refused_command_counts():
    steps = [command("withdraw", amount=1), command("deposit", amount=0)]
    assert last(command("open"), batch(*steps)) == failed("insufficient", 0)


def test_later_commands_see_earlier_ones():
    answer = last(
        batch(
            command("open"),
            command("deposit", amount=10),
            command("hold", amount=10),
            on_hold("capture"),
            command("freeze"),
            command("deposit", amount=1),
            command("withdraw", amount=1),
        )
    )
    assert answer == failed("frozen", 6)


def test_listed_once_and_entries_are_of_the_commands():
    answers = run(
        command("open"),
        batch(command("deposit", amount=5), command("withdraw", amount=2), AUDIT),
        AUDIT,
        command("history"),
    )
    assert answers[1]["results"][2] == {**OK, "commands": ["open"]}
    assert answers[2] == {**OK, "commands": ["open", "batch"]}
    assert [entry["kind"] for entry in answers[3]["entries"]] == [
        "deposit",
        "withdraw",
    ]


def test_one_undo_takes_all_of_it_back():
    change = batch(
        command("deposit", amount=5), transfer(amount=100), on_hold("capture")
    )
    answers = run(*BEFORE, change, UNDO, *PROBE)
    assert answers[len(BEFORE)]["ok"]
    assert answers[len(BEFORE) + 2 :] == probe(*BEFORE)


@pytest.mark.parametrize("inner", [batch(), UNDO], ids=["batch", "undo"])
def test_batch_or_undo_inside_is_refused_without_position(inner):
    steps = [{"do": "nothing"}, command("deposit", amount=1), inner]
    answers = run(command("open"), batch(*steps), command("balance"))
    assert answers[1:] == [refused("bad_command"), {**OK, "balance": 0}]


def test_bad_command_without_anything_to_undo():
    assert run(batch(UNDO)) == [refused("bad_command")]


def test_do_that_is_not_text_is_unknown():
    assert run(batch({"do": ["undo"]})) == [failed("unknown_command", 0)]


def test_first_is_looked_at_inside_only():
    steps = batch(command("open"), {"do": "accounts", "first": 1})
    answer = last({**steps, "first": 0})
    assert len(answer["results"][1]["accounts"]) == 1
