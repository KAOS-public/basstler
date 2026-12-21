"""
Tests for :mod:`basstler.orchestration.gates`: the cloud sessions refused before they
are created.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.orchestration.gates import ShortCommitSessionGate
from basstler.playbook.tool_call import Refused, ToolCall
from basstler.session_tool import CloudSessionTool

FULL_COMMIT = "0123456789abcdef0123456789abcdef01234567"
"""
A commit identifier written in full.
"""


@pytest.mark.parametrize(
    ("revision", "is_refused"),
    [
        (FULL_COMMIT[:7], True),
        (FULL_COMMIT[:39], True),
        ("C50C6051", True),
        (FULL_COMMIT, False),
        (FULL_COMMIT[:6], False),
        ("main", False),
        ("experiment/claims-and-gates", False),
        ("v6.14.10", False),
        ("feedback", False),
        (None, False),
    ],
)
def test_only_a_session_at_a_shortened_commit_is_refused(
    revision: str | None, is_refused: bool
):
    """
    Each revision beside whether a session starting there is refused.
    """
    call = ToolCall(CloudSessionTool.CREATE_SESSION, {"source_revision": revision})
    answer = ShortCommitSessionGate().run(Path.cwd(), call)
    assert isinstance(answer, Refused) is is_refused


def test_a_session_naming_no_revision_is_let_through():
    """
    Without a revision, the session starts at the default branch.
    """
    call = ToolCall(
        CloudSessionTool.CREATE_SESSION, {"prompt": f"See {FULL_COMMIT[:7]}"}
    )
    assert ShortCommitSessionGate().run(Path.cwd(), call) is None
