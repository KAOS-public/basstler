"""
Asking a language model a question whose answer has a declared shape.
"""

from __future__ import annotations

import json
import tempfile
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from basstler.json_model import ValidatedJSONModel
from basstler.program_call import ProgramCall
from basstler.review_judge.exceptions import ModelCallFailedError
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(__name__)
"""
This module's logger, which says what each question cost.
"""

# %% a question


@dataclass(frozen=True)
class ModelQuestion[AnswerType: ValidatedJSONModel]:
    """
    What a model is asked, and the shape of the answer it must give.
    """

    subject: str
    """
    What the question is about, for the line saying what it cost.
    """

    instructions: str
    """
    What the model is to do, trusted text only.
    """

    material: str
    """
    What it is to do it with, which may hold text written by anyone.
    """

    answer_type: type[AnswerType]
    """
    The class its answer is read as.
    """

    readable_directory: Path | None = None
    """
    The only directory whose files the model may read, ``None`` when it may read none.
    """

    @property
    def answer_schema(self) -> dict[str, Any]:
        """
        The JSON schema of the answer.
        """
        return TypeAdapter(self.answer_type).json_schema(by_alias=True)


class LanguageModel(ABC):
    """
    Something that answers questions in the shape they ask for.
    """

    @abstractmethod
    def answer[AnswerType: ValidatedJSONModel](
        self, question: ModelQuestion[AnswerType]
    ) -> AnswerType:
        """
        :param question: What to answer.
        :return: The answer.
        :raises ModelCallFailedError: If there is no answer of the shape asked for.
        """


# %% Claude Code without a session


class ClaudeCodeOption(StrEnum):
    """
    The options of the ``claude`` command a question is asked with.
    """

    PRINT = "--print"
    MODEL = "--model"
    EFFORT = "--effort"
    OUTPUT_FORMAT = "--output-format"
    ANSWER_SCHEMA = "--json-schema"
    SYSTEM_PROMPT = "--system-prompt"
    TOOLS = "--tools"
    FILE_TOOLS_CONFINED = "--restricted"
    WITHOUT_CUSTOMISATION = "--safe-mode"
    WITHOUT_CONNECTORS = "--strict-mcp-config"
    SETTINGS_READ = "--setting-sources"
    PERMISSION_PROMPTS = "--permission-prompts"
    WITHOUT_RECORD = "--no-session-persistence"


class ReadingTool(StrEnum):
    """
    The tools a question that names a directory may read it with.
    """

    READ = "Read"
    SEARCH_TEXT = "Grep"
    FIND_FILES = "Glob"


class HeadlessResult(ValidatedJSONModel):
    """
    What ``claude --print`` reports once it is done.
    """

    is_error: bool
    """
    Whether it gave up.
    """

    result: str = ""
    """
    Its last words, which say what went wrong when it gave up.
    """

    structured_output: dict[str, Any] | None = None
    """
    The answer in the shape asked for.
    """

    total_cost_usd: float = 0.0
    """
    What the tokens cost at list price, in US dollars.
    """


@dataclass(frozen=True)
class HeadlessClaudeCode(LanguageModel):
    """
    Claude Code run once per question, without settings, notes, connectors or any tool
    that writes, runs a program or reaches the network.
    """

    model: str = "opus"
    """
    The model asked, by the alias of its latest version or its full name.
    """

    effort: str = "high"
    """
    How much the model thinks before answering.
    """

    program: str = "claude"
    """
    The command starting Claude Code.
    """

    def answer[AnswerType: ValidatedJSONModel](
        self, question: ModelQuestion[AnswerType]
    ) -> AnswerType:
        with tempfile.TemporaryDirectory(prefix="basstler-judge-") as empty_directory:
            completed = self.call_for(question).run(
                question.material, question.readable_directory or Path(empty_directory)
            )
        if not completed.stdout.startswith("{"):
            raise ModelCallFailedError(
                completed.returncode, completed.stderr or completed.stdout
            )
        result = HeadlessResult.from_json(json.loads(completed.stdout))
        logger.info(f"{question.subject}: ${result.total_cost_usd:.2f} at list price")
        if result.is_error or result.structured_output is None:
            raise ModelCallFailedError(completed.returncode, result.result)
        return question.answer_type.from_json(result.structured_output)

    def call_for(self, question: ModelQuestion) -> ProgramCall:
        """
        :param question: What to ask.
        :return: The command asking it, which reads the material on its input.
        """
        tools = () if question.readable_directory is None else tuple(ReadingTool)
        return ProgramCall(
            self.program,
            (
                ClaudeCodeOption.PRINT,
                ClaudeCodeOption.WITHOUT_RECORD,
                ClaudeCodeOption.WITHOUT_CUSTOMISATION,
                ClaudeCodeOption.WITHOUT_CONNECTORS,
                ClaudeCodeOption.FILE_TOOLS_CONFINED,
                *(ClaudeCodeOption.SETTINGS_READ, ""),
                *(ClaudeCodeOption.PERMISSION_PROMPTS, "none"),
                *(ClaudeCodeOption.OUTPUT_FORMAT, "json"),
                *(ClaudeCodeOption.MODEL, self.model),
                *(ClaudeCodeOption.EFFORT, self.effort),
                *(ClaudeCodeOption.TOOLS, ",".join(tools)),
                *(ClaudeCodeOption.SYSTEM_PROMPT, question.instructions),
                *(ClaudeCodeOption.ANSWER_SCHEMA, json.dumps(question.answer_schema)),
            ),
        )
