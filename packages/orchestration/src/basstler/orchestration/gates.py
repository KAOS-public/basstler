"""
The gate refusing to create a cloud session that could never start.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel
from basstler.playbook.tool_call import Refused, ToolCall, ToolCallGate
from basstler.regular_expression import CharacterRange, CharacterSet, RegularExpression
from basstler.session_tool import CloudSessionTool, SessionTool


class NewSessionArguments(ValidatedJSONModel):
    """
    What of a call creating a cloud session the gate reads.
    """

    source_revision: str | None = None
    """
    The branch, tag or commit the session checks out, ``None`` for the default branch.
    """


@dataclass(frozen=True)
class ShortCommitSessionGate(ToolCallGate):
    """
    Refuses a cloud session at a shortened commit identifier, which the remote cannot
    look up, so the session would never start.
    """

    @classproperty
    def tools(cls) -> tuple[SessionTool, ...]:
        return (CloudSessionTool.CREATE_SESSION,)

    @classproperty
    def shortened_commit(cls) -> RegularExpression:
        """
        A commit identifier shorter than the full forty characters.

        >>> pattern = ShortCommitSessionGate.shortened_commit.compiled()
        >>> bool(pattern.fullmatch("c50c6051"))
        True
        """
        return CharacterSet.any_of(
            CharacterRange.ASCII_DIGIT, *"abcdefABCDEF"
        ).repeated(7, 39)

    def run(self, project_root: Path, call: ToolCall) -> Refused | None:
        revision = NewSessionArguments.from_json(call.tool_input).source_revision
        if revision is None or not self.shortened_commit.compiled().fullmatch(revision):
            return None
        return Refused(
            f"The session would start at {revision}, which looks like a shortened commit.",
            "A cloud session starts only at a branch, a tag or a full commit identifier.",
            "Name a pushed branch, or the commit's full 40 characters "
            f"(git rev-parse {revision}).",
        )
