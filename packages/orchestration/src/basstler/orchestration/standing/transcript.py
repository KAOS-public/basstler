"""
The tool calls of an orchestrator with their results, as Claude Code keeps them in its
session's transcript.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, Field, Json, TypeAdapter

from basstler.json_model import ValidatedJSONModel
from basstler.locations import ClaudeCodeStateLocation, ClaudeCodeVariable
from basstler.orchestration.standing.exceptions import OrchestratorTranscriptNotFound
from basstler.playbook.transcript import ContentBlock, TranscriptEntry
from basstler.regular_expression import (
    Anchor,
    RegularExpression,
    Separator,
    Wildcard,
)
from basstler.session_tool import SessionTool
from basstler.text_file import TextFile

# %% a call and its result


class ToolUse(ContentBlock):
    """
    A block calling a tool.
    """

    kind: Annotated[Literal["tool_use"], Field(alias="type")]
    """
    The tag of a tool call.
    """

    identifier: Annotated[str, Field(alias="id")]
    """
    What the call's result names it by.
    """

    tool: Annotated[str, Field(alias="name")]
    """
    The tool called.
    """

    arguments: Annotated[dict[str, Any], Field(alias="input")]
    """
    Its arguments, in the shape the tool defines.
    """


class TextBlock(ContentBlock):
    """
    A block of text in a tool's result.
    """

    kind: Annotated[Literal["text"], Field(alias="type")]
    """
    The tag of a text block.
    """

    text: str
    """
    The text.
    """


type ResultBlocks = list[
    Annotated[TextBlock | ContentBlock, Field(union_mode="left_to_right")]
]
"""
The blocks a tool answered with.
"""


# %% results kept in files


class KeptResultOpening(StrEnum):
    """
    How Claude Code's notice standing for a result it kept in a file begins.
    """

    TOO_MANY_TOKENS = "Error: result ("
    """
    The result was too long for the conversation.
    """

    PERSISTED = "<persisted-output>"
    """
    The result was too long, and its beginning is shown.
    """

    RESOURCE = "[Resource from "
    """
    A file was asked for.
    """


class KeptResultPart(StrEnum):
    """
    The parts of the notice standing for a result kept in a file.
    """

    PATH = "path"
    """
    The file holding the whole result.
    """


KEPT_RESULT_NOTICE = RegularExpression.sequence(
    Anchor.TEXT_START,
    Separator.WHITESPACE.zero_or_more(),
    RegularExpression.either(*KeptResultOpening),
    Wildcard.ANY_CHARACTER.zero_or_more(shortest=True),
    " saved to",
    RegularExpression.literal(text=":").optional(),
    " ",
    Wildcard.ANY_CHARACTER_EXCEPT_LINE_BREAK.one_or_more(shortest=True).captured_as(
        group=KeptResultPart.PATH
    ),
    RegularExpression.literal(text=".").optional(),
    RegularExpression.either(Separator.LINE_BREAK, Anchor.LINE_END),
).compiled()
"""
The notice naming the file that holds a result, which only counts where a result begins.

>>> KEPT_RESULT_NOTICE.search("[Resource from x] 1KB saved to /tmp/list.txt")["path"]
'/tmp/list.txt'
>>> KEPT_RESULT_NOTICE.search('{"title": "Error: result (1) saved to /tmp/list.txt"}')
"""

KEPT_RESULT = TypeAdapter[ResultBlocks | str](
    Annotated[Json[ResultBlocks] | str, Field(union_mode="left_to_right")]
)
"""
How a file holding a result is read: as the result's blocks, or as its text.
"""

RESULT_LINE = TypeAdapter[dict[str, Any] | str](
    Annotated[Json[dict[str, Any]] | str, Field(union_mode="left_to_right")]
)
"""
How a line of a result is read: as the JSON object it holds, or as text.
"""


@dataclass(frozen=True, kw_only=True)
class ReadResult:
    """
    What a tool's result holds for this program.
    """

    objects: tuple[dict[str, Any], ...] = ()
    """
    The JSON objects standing on a line of their own, in order.
    """

    is_damaged: bool = False
    """
    Whether part of it is missing or cut, or no object was found at all.
    """


# %% a tool's result


class ToolResult(ContentBlock):
    """
    A block holding what a tool answered.
    """

    kind: Annotated[Literal["tool_result"], Field(alias="type")]
    """
    The tag of a tool result.
    """

    call_identifier: Annotated[str, Field(alias="tool_use_id")]
    """
    The :attr:`ToolUse.identifier` of the call answered.
    """

    is_error: bool | None = None
    """
    Whether the call failed.
    """

    content: Annotated[str | ResultBlocks, Field(union_mode="left_to_right")] = ""
    """
    The answer's blocks, or the text Claude Code put in their place.
    """

    @staticmethod
    def texts_of(*, content: ResultBlocks | str) -> list[str]:
        """
        :param content: The blocks or the text of a result.
        :return: Each of its texts.
        """
        if isinstance(content, str):
            return [content]
        return [block.text for block in content if isinstance(block, TextBlock)]

    @property
    def text(self) -> str:
        """
        The answer as the transcript holds it.
        """
        return "\n".join(self.texts_of(content=self.content))

    @cached_property
    def read(self) -> ReadResult:
        """
        The answer's JSON objects, read from its file when Claude Code kept it in one.
        """
        texts = []
        is_damaged = False
        for text in self.texts_of(content=self.content):
            notice = KEPT_RESULT_NOTICE.search(text)
            if notice is None:
                texts.append(text)
                continue
            path = Path(notice[KeptResultPart.PATH])
            if not path.is_file():
                is_damaged = True
                continue
            kept = KEPT_RESULT.validate_python(TextFile(path=path).read_damaged())
            texts.extend(self.texts_of(content=kept))
        lines = [
            RESULT_LINE.validate_python(line.strip())
            for text in texts
            for line in text.split("\n")
            if line.lstrip().startswith("{")
        ]
        objects = tuple(line for line in lines if not isinstance(line, str))
        return ReadResult(
            objects=objects,
            is_damaged=is_damaged or not objects or len(objects) < len(lines),
        )


@dataclass(frozen=True, kw_only=True)
class ToolCall:
    """
    A tool call that did not fail.
    """

    use: ToolUse
    """
    The call.
    """

    result: ToolResult | None
    """
    What the tool answered, ``None`` when the transcript holds no readable answer.
    """

    at: AwareDatetime
    """
    When the answer arrived, or when the call was made while there is none.
    """

    is_own: bool
    """
    Whether the session itself made it, not one of its subagents.
    """

    @property
    def read(self) -> ReadResult:
        """
        What the answer holds for this program.
        """
        return self.result.read if self.result else ReadResult(is_damaged=True)


# %% the lines of a transcript


class ConversationMessage(ValidatedJSONModel):
    """
    What one side of the conversation said, called or answered in one entry.
    """

    content: Annotated[
        list[
            Annotated[
                ToolUse | ToolResult | ContentBlock, Field(union_mode="left_to_right")
            ]
        ]
        | str,
        Field(union_mode="left_to_right"),
    ]
    """
    Its blocks in order, or its text.
    """


class ConversationEntry(TranscriptEntry):
    """
    An entry holding one message.
    """

    timestamp: AwareDatetime
    """
    When the message was written.
    """

    message: ConversationMessage
    """
    The message.
    """


class QueuedNotice(TranscriptEntry):
    """
    An entry recording that something was put in the queue of what the session reads
    next.
    """

    kind: Annotated[Literal["queue-operation"], Field(alias="type")]
    """
    The tag of a queue operation.
    """

    operation: Literal["enqueue"]
    """
    That it was put in, not taken out.
    """

    timestamp: AwareDatetime
    """
    When it was put in.
    """

    content: str
    """
    What the session will read.
    """


class DamagedMessage(TranscriptEntry):
    """
    An entry that should hold a message but is not of its form.
    """

    kind: Annotated[Literal["user", "assistant"], Field(alias="type")]
    """
    The tag of a message.
    """


TRANSCRIPT_LINE = TypeAdapter[TranscriptEntry | str](
    Annotated[
        Json[
            Annotated[
                ConversationEntry | QueuedNotice | DamagedMessage | TranscriptEntry,
                Field(union_mode="left_to_right"),
            ]
        ]
        | str,
        Field(union_mode="left_to_right"),
    ]
)
"""
How a line of the transcript is read, as text when it is damaged.
"""


@dataclass(frozen=True, kw_only=True)
class TranscriptFile:
    """
    The file holding the transcript of the session or of one of its subagents.
    """

    path: Path
    """
    Where it is.
    """

    is_own: bool
    """
    Whether it is the session's own.
    """

    @cached_property
    def entries(self) -> tuple[TranscriptEntry | str, ...]:
        """
        What each line holds, a damaged line as its text.
        """
        text = TextFile(path=self.path).read_damaged()
        return tuple(
            TRANSCRIPT_LINE.validate_python(line)
            for line in text.removesuffix("\n").split("\n")
            if text
        )

    @property
    def calls(self) -> Iterator[ToolCall]:
        """
        Every call in it that did not fail.
        """
        messages = [
            entry for entry in self.entries if isinstance(entry, ConversationEntry)
        ]
        answers = {
            block.call_identifier: (block, message.timestamp)
            for message in messages
            for block in message.message.content
            if isinstance(block, ToolResult)
        }
        for message in messages:
            for block in message.message.content:
                if not isinstance(block, ToolUse):
                    continue
                result, at = answers.get(block.identifier, (None, message.timestamp))
                if result is None or not result.is_error:
                    yield ToolCall(use=block, result=result, at=at, is_own=self.is_own)


# %% the transcript


@dataclass(frozen=True)
class OrchestratorTranscript:
    """
    The transcript of an orchestrator's session and those of its subagents.

    .. note:: :class:`~basstler.playbook.transcript.SessionTranscript` finds the skills
        a session ran; it keeps neither results nor times, and stops at a damaged line.
    """

    path: Path
    """
    Where Claude Code writes the session's own.
    """

    @classmethod
    def of_running_session(cls) -> OrchestratorTranscript:
        """
        :return: The transcript of the session the program runs in.
        :raises OrchestratorTranscriptNotFound: If none is kept.
        """
        identifier = ClaudeCodeVariable.SESSION_IDENTIFIER.read()
        projects = (
            ClaudeCodeStateLocation.state_directory() / ClaudeCodeStateLocation.PROJECTS
        )
        paths = sorted(projects.glob(f"*/{identifier}.jsonl")) if identifier else []
        if not paths:
            raise OrchestratorTranscriptNotFound(session_identifier=identifier)
        return cls(path=paths[0])

    @property
    def session_identifier(self) -> str:
        """
        The session's identifier in Claude Code, which names the transcript.
        """
        return self.path.stem

    @cached_property
    def files(self) -> tuple[TranscriptFile, ...]:
        """
        The session's own file, where there is one, then those of its subagents.
        """
        own = [TranscriptFile(path=self.path, is_own=True)]
        subagents = self.path.with_suffix("") / "subagents"
        return tuple(
            file
            for file in (
                *own,
                *(
                    TranscriptFile(path=path, is_own=False)
                    for path in sorted(subagents.rglob("*.jsonl"))
                ),
            )
            if file.path.is_file()
        )

    @cached_property
    def calls(self) -> tuple[ToolCall, ...]:
        """
        Every call that did not fail, in the order of the answers.
        """
        return tuple(
            sorted(
                (call for file in self.files for call in file.calls),
                key=lambda call: call.at,
            )
        )

    def calls_of(self, *, tool: SessionTool) -> tuple[ToolCall, ...]:
        """
        :param tool: A tool.
        :return: Every call of it that did not fail, in the order of the answers.
        """
        return tuple(call for call in self.calls if call.use.tool == tool)

    @property
    def queued_notices(self) -> list[QueuedNotice]:
        """
        What was put in the queue of the session itself, in order.
        """
        return [
            entry
            for file in self.files
            if file.is_own
            for entry in file.entries
            if isinstance(entry, QueuedNotice)
        ]

    @property
    def damaged_line_count(self) -> int:
        """
        How many lines could not be read.
        """
        return len(
            [
                entry
                for file in self.files
                for entry in file.entries
                if isinstance(entry, str | DamagedMessage)
            ]
        )
