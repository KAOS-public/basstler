"""
Tests for review_judge/language_model.py: a question reaches Claude Code cut off from
the session's settings, and only an answer of the declared shape comes back.
"""

from __future__ import annotations

import json

import pytest

from basstler.json_model import ValidatedJSONModel
from basstler.review_judge.exceptions import ModelCallFailedError
from basstler.review_judge.language_model import (
    ClaudeCodeOption,
    HeadlessClaudeCode,
    ModelQuestion,
    ReadingTool,
)

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE

pytestmark = NEEDS_SCRIPT_AS_EXECUTABLE

CLAUDE = HeadlessClaudeCode(program=str(DatasetLocation.STUBS / "claude.py"))
"""
Claude Code, stood in for by a script answering with what it was started with.
"""


class StartedWith(ValidatedJSONModel):
    """
    The answer of the script standing in for Claude Code.
    """

    arguments: tuple[str, ...]
    """
    Its command line.
    """

    material: str
    """
    What it read on its input.
    """

    files_seen: tuple[str, ...]
    """
    The files of the directory it ran in.
    """

    def value_of(self, option: ClaudeCodeOption) -> str:
        """
        :param option: An option it was started with.
        :return: The word after it.
        """
        return self.arguments[self.arguments.index(option) + 1]


def question(material: str, directory=None) -> ModelQuestion[StartedWith]:
    """
    :param material: The question's material.
    :param directory: The directory the model may read.
    :return: A question answered with what the model was started with.
    """
    return ModelQuestion("a test", "Do it.", material, StartedWith, directory)


# %% what the model is given


def test_the_material_is_read_on_the_input_and_the_instructions_are_the_system_prompt():
    """
    Text anyone may have written never becomes an instruction.
    """
    started = CLAUDE.answer(question("written by anyone"))

    assert started.material == "written by anyone"
    assert started.value_of(ClaudeCodeOption.SYSTEM_PROMPT) == "Do it."


def test_the_answers_shape_is_asked_for():
    """
    The schema is the answer class's own.
    """
    asked = question("material")

    started = CLAUDE.answer(asked)

    assert (
        json.loads(started.value_of(ClaudeCodeOption.ANSWER_SCHEMA))
        == asked.answer_schema
    )


def test_a_question_without_a_directory_gets_no_tool_and_sees_no_file():
    """
    The session's own directory is never shown to the model.
    """
    started = CLAUDE.answer(question("material"))

    assert started.value_of(ClaudeCodeOption.TOOLS) == ""
    assert started.files_seen == ()


def test_a_question_with_a_directory_may_only_read_it(tmp_path):
    """
    The tools read and search files, and run in that directory.
    """
    (tmp_path / "module.py").touch()

    started = CLAUDE.answer(question("material", tmp_path))

    assert started.value_of(ClaudeCodeOption.TOOLS) == ",".join(ReadingTool)
    assert started.files_seen == ("module.py",)


# %% no usable answer


@pytest.mark.parametrize("material", ["give up", "crash"])
def test_a_call_without_an_answer_fails(material):
    """
    Neither a model giving up nor a program that does not start reads as an answer.
    """
    with pytest.raises(ModelCallFailedError):
        CLAUDE.answer(question(material))
