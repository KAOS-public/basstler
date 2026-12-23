"""
The tool calls of an orchestrator with their results, as Claude Code keeps them in its
session's transcript.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, TypeAdapter

from basstler.json_model import ValidatedJSONModel
from basstler.locations import ClaudeCodeStateLocation, ClaudeCodeVariable
from basstler.orchestration.standing.exceptions import OrchestratorTranscriptNotFound
from basstler.playbook.transcript import ContentBlock, TranscriptEntry
from basstler.regular_expression import RegularExpression, Wildcard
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


class KeptResultPart(StrEnum):
    """
    The parts of the notice standing for a result too long for the conversation.
    """

    PATH = "path"
    """
    The file holding the whole result.
    """


KEPT_RESULT_NOTICE = RegularExpression.sequence(
    "Output has been saved to ",
    RegularExpression.sequence(
        Wildcard.ANY_CHARACTER_EXCEPT_LINE_BREAK.one_or_more(shortest=True), ".txt"
    ).captured_as(group=KeptResultPart.PATH),
).compiled()
"""
The notice naming the file that holds a result too long for the conversation.

>>> KEPT_RESULT_NOTICE.search("Output has been saved to /tmp/list.txt.")["path"]
'/tmp/list.txt'
"""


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

    content: Annotated[
        str
        | list[Annotated[TextBlock | ContentBlock, Field(union_mode="left_to_right")]],
        Field(union_mode="left_to_right"),
    ] = ""
    """
    The answer's blocks, or the text Claude Code put in their place.
    """

    @property
    def text(self) -> str:
        """
        The whole answer, read from its file when it was too long for the conversation.
        """
        if not isinstance(self.content, str):
            return "\n".join(
                block.text for block in self.content if isinstance(block, TextBlock)
            )
        notice = KEPT_RESULT_NOTICE.search(self.content)
        if notice is None:
            return self.content
        return TextFile(path=Path(notice[KeptResultPart.PATH])).read()


@dataclass(frozen=True, kw_only=True)
class AnsweredCall:
    """
    A tool call that was answered.
    """

    use: ToolUse
    """
    The call.
    """

    result: ToolResult
    """
    What the tool answered.
    """

    answered_at: datetime
    """
    When the answer arrived.
    """

    @property
    def json_objects(self) -> tuple[dict[str, Any], ...]:
        """
        The JSON objects of the answer that start a line of it, in order.
        """
        text = self.result.text
        decoder = json.JSONDecoder()
        found = []
        position = 0
        while position < len(text):
            line_end = text.find("\n", position)
            next_line = len(text) if line_end == -1 else line_end + 1
            start = next_line - len(text[position:next_line].lstrip())
            if text.startswith("{", start):
                payload, next_line = decoder.raw_decode(text, start)
                found.append(payload)
            position = next_line
        return tuple(found)


# %% the transcript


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

    timestamp: datetime
    """
    When the message was written.
    """

    message: ConversationMessage
    """
    The message.
    """


TRANSCRIPT_LINE = TypeAdapter[TranscriptEntry](
    Annotated[ConversationEntry | TranscriptEntry, Field(union_mode="left_to_right")]
)
"""
How a line of the transcript is read.
"""


@dataclass(frozen=True)
class OrchestratorTranscript:
    """
    The transcript of an orchestrator's session and those of its subagents.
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

    @property
    def subagent_paths(self) -> list[Path]:
        """
        Where the transcripts of the session's subagents are.
        """
        return sorted((self.path.with_suffix("") / "subagents").glob("*.jsonl"))

    def messages(self) -> Iterator[ConversationEntry]:
        """
        :return: Every message of the session and its subagents.
        """
        for path in (self.path, *self.subagent_paths):
            for line in TextFile(path=path).read().splitlines():
                entry = TRANSCRIPT_LINE.validate_json(line)
                if isinstance(entry, ConversationEntry):
                    yield entry

    @cached_property
    def answered_calls(self) -> tuple[AnsweredCall, ...]:
        """
        Every call a tool answered without an error, in the order of the answers.
        """
        uses: dict[str, ToolUse] = {}
        calls = []
        for entry in self.messages():
            for block in entry.message.content:
                if isinstance(block, ToolUse):
                    uses[block.identifier] = block
                if (
                    isinstance(block, ToolResult)
                    and not block.is_error
                    and block.call_identifier in uses
                ):
                    calls.append(
                        AnsweredCall(
                            use=uses[block.call_identifier],
                            result=block,
                            answered_at=entry.timestamp,
                        )
                    )
        return tuple(sorted(calls, key=lambda call: call.answered_at))

    def calls_of(self, *, tool: SessionTool) -> tuple[AnsweredCall, ...]:
        """
        :param tool: A tool.
        :return: Every answered call of it, in the order of the answers.
        """
        return tuple(call for call in self.answered_calls if call.use.tool == tool)
