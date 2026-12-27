"""
Tests for asking the program ``claude``, with a program standing in for it.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest

from basstler.json_model import ValidatedJSONModel
from basstler.recommender.claude_program import ClaudeProgram
from basstler.recommender.session_judgements import NoAnswer, NoAnswerReason

from basstler_testing.claude_stand_in import ClaudeStandIn
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE

pytestmark = NEEDS_SCRIPT_AS_EXECUTABLE


class Loaves(ValidatedJSONModel):
    """
    What a baker is asked and answers.
    """

    pieces: tuple[str, ...]
    """
    The names of the loaves.
    """


QUESTION = Loaves(pieces=("rye", "spelt with crème"))
"""
What is asked.
"""


@pytest.fixture
def stand_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ClaudeStandIn:
    """
    The program answering instead of ``claude``.
    """
    return ClaudeStandIn.put_on_path(parent=tmp_path, monkeypatch=monkeypatch)


def ask(*, time_limit: timedelta = timedelta(minutes=1)) -> Loaves | NoAnswer:
    """
    :param time_limit: How long the program may take.
    :return: What comes back.
    """
    return ClaudeProgram(
        executable=ClaudeProgram.on_search_path().executable, time_limit=time_limit
    ).ask(instructions="Name loaves.", question=QUESTION, answer_type=Loaves)


def value_after(option: str, *, arguments: list[str]) -> str:
    """
    :param option: An option.
    :param arguments: What a program was started with.
    :return: The word after the option.
    """
    return arguments[arguments.index(option) + 1]


# %% what is asked and answered


def test_the_answer_is_read_in_the_form_it_was_asked_for(stand_in: ClaudeStandIn):
    """
    The question reaches the program whole.
    """
    stand_in.answer(pieces=["barley"])

    assert ask() == Loaves(pieces=("barley",))
    assert Loaves.from_json(data=stand_in.question) == QUESTION


def test_it_is_asked_without_tools_or_anything_of_a_project(stand_in: ClaudeStandIn):
    """
    It runs where no file is, keeps no session and loads no setting.
    """
    ask()

    arguments = stand_in.arguments
    assert value_after("--model", arguments=arguments) == "sonnet"
    assert value_after("--tools", arguments=arguments) == ""
    assert value_after("--system-prompt", arguments=arguments) == "Name loaves."
    schema = json.loads(value_after("--json-schema", arguments=arguments))
    assert list(schema["properties"]) == ["pieces"]
    assert {"--print", "--safe-mode", "--no-session-persistence"} <= set(arguments)
    assert stand_in.directory_listing == ""


# %% no answer


def test_it_is_stopped_at_the_time_limit(stand_in: ClaudeStandIn):
    """
    Nobody waits the minute it would take.
    """
    stand_in.take_long()

    answer = ask(time_limit=timedelta(seconds=0.5))

    assert answer == NoAnswer(reason=NoAnswerReason.TOO_SLOW)


def test_what_it_says_when_it_ends_with_an_error_is_kept(stand_in: ClaudeStandIn):
    """
    The first line, which says what to do.
    """
    stand_in.refuse(saying="Please run /login\nmore")

    assert ask() == NoAnswer(reason=NoAnswerReason.REFUSED, said="Please run /login")


@pytest.mark.parametrize(
    ("reply", "said"),
    [
        (json.dumps({"is_error": True, "result": "Limit reached"}), "Limit reached"),
        ("not JSON", "not JSON"),
        ("", None),
    ],
)
def test_a_reply_that_is_no_answer_is_a_refusal(
    stand_in: ClaudeStandIn, reply: str, said: str | None
):
    """
    Also where the program says that all went well.
    """
    stand_in.say(text=reply)

    assert ask() == NoAnswer(reason=NoAnswerReason.REFUSED, said=said)


def test_an_answer_in_another_form_is_unreadable(stand_in: ClaudeStandIn):
    """
    A loaf is a name.
    """
    stand_in.answer(pieces=[{"loaf": 3}])

    assert ask() == NoAnswer(reason=NoAnswerReason.UNREADABLE)


def test_there_is_no_program_where_the_path_holds_none(
    monkeypatch: pytest.MonkeyPatch,
):
    """
    Whatever this computer has.
    """
    ClaudeStandIn.take_off_path(monkeypatch=monkeypatch)

    assert ClaudeProgram.on_search_path() is None
