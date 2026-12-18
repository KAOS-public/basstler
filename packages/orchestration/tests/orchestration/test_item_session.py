"""
Tests for :mod:`basstler.orchestration.item_session`: the create-session call that
starts a plan item's session under an orchestrator session.
"""

from __future__ import annotations

import json

import pytest

from basstler.orchestration.command_line import (
    OrchestrationExitCode,
    print_item_session,
)
from basstler.orchestration.delegation import (
    CloudSession,
    Delegation,
    ForbiddenRequest,
)
from basstler.orchestration.item_session import (
    ChildSessionStart,
    PlanItemKickoffInvocation,
)

ORCHESTRATOR = CloudSession("session_01orchestrator")
"""
The orchestrator session starting the item's session.
"""

KICKOFF = PlanItemKickoffInvocation("a-plan", "an-item")
"""
The kickoff of the item the session is started for.
"""

START = ChildSessionStart(KICKOFF, Delegation(ORCHESTRATOR))
"""
The start of the item's session under :data:`ORCHESTRATOR`.
"""

# %% the create-session call


def test_the_system_prompt_names_the_orchestrator_session():
    """
    The child's system prompt names the session whose messages act for the user.
    """
    assert ORCHESTRATOR.identifier in START.to_json()["append_system_prompt"]


@pytest.mark.parametrize("request_", list(ForbiddenRequest), ids=str)
def test_the_system_prompt_lists_what_no_message_may_ask(request_: ForbiddenRequest):
    """
    The child's system prompt carries every request no message may make.
    """
    assert f"- {request_}\n" in START.to_json()["append_system_prompt"]


def test_the_first_message_runs_the_item_s_kickoff():
    """
    The child's first message is the kickoff of its item.
    """
    assert START.to_json()["prompt"] == KICKOFF.command_line


# %% the command


def test_the_command_prints_the_create_session_arguments(
    capsys: pytest.CaptureFixture[str],
):
    """
    The command prints the arguments of the call starting the item's session.
    """
    status = print_item_session(
        ORCHESTRATOR.identifier, KICKOFF.plan_id, KICKOFF.item_identifier
    )

    assert (status, json.loads(capsys.readouterr().out)) == (
        OrchestrationExitCode.SUCCESS,
        START.to_json(),
    )
