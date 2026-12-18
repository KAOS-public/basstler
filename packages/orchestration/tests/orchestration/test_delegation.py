"""
Tests for :mod:`basstler.orchestration.delegation`: the user's delegation to an
orchestrator session, as the text a child session's system prompt carries.
"""

from __future__ import annotations

import pytest

from basstler.orchestration.command_line import (
    OrchestrationExitCode,
    print_delegation,
)
from basstler.orchestration.delegation import (
    CloudSession,
    DelegatedRequest,
    Delegation,
    ForbiddenRequest,
    ReservedDecision,
)

ORCHESTRATOR = CloudSession("session_01orchestrator")
"""
The orchestrator session the user delegated to.
"""

PROJECT_RESERVED_DECISION = "a change to the published documentation"
"""
A decision a project reserves to the user beside the built-in ones.
"""

# %% the rendered delegation


def test_the_delegation_names_the_orchestrator_session():
    """
    The text names the session whose messages carry the user's authority.
    """
    assert ORCHESTRATOR.identifier in Delegation(ORCHESTRATOR).system_prompt_text


@pytest.mark.parametrize("request_", list(DelegatedRequest), ids=str)
def test_the_delegation_lists_each_request_the_orchestrator_may_make(
    request_: DelegatedRequest,
):
    """
    Every request the orchestrator may make without the user is listed.
    """
    assert f"- {request_}\n" in Delegation(ORCHESTRATOR).system_prompt_text


@pytest.mark.parametrize("request_", list(ForbiddenRequest), ids=str)
def test_the_delegation_lists_each_request_no_message_may_make(
    request_: ForbiddenRequest,
):
    """
    Every request no message may make is listed.
    """
    assert f"- {request_}\n" in Delegation(ORCHESTRATOR).system_prompt_text


@pytest.mark.parametrize("decision", list(ReservedDecision), ids=str)
def test_the_delegation_lists_each_built_in_reserved_decision(
    decision: ReservedDecision,
):
    """
    Every decision reserved to the user is listed, with no project entry given.
    """
    assert f"- {decision}\n" in Delegation(ORCHESTRATOR).system_prompt_text


def test_the_delegation_lists_a_project_s_own_reserved_decision():
    """
    A decision the project reserves is listed beside the built-in ones.
    """
    delegation = Delegation(ORCHESTRATOR, (PROJECT_RESERVED_DECISION,))

    assert delegation.reserved_decisions == (
        *ReservedDecision,
        PROJECT_RESERVED_DECISION,
    )
    assert f"- {PROJECT_RESERVED_DECISION}\n" in delegation.system_prompt_text


# %% the command


def test_the_command_prints_the_delegation(capsys: pytest.CaptureFixture[str]):
    """
    The command prints the text the delegation renders for the session given.
    """
    status = print_delegation(
        ORCHESTRATOR.identifier, reserved_decision=(PROJECT_RESERVED_DECISION,)
    )

    assert (status, capsys.readouterr().out.strip()) == (
        OrchestrationExitCode.SUCCESS,
        Delegation(
            ORCHESTRATOR, (PROJECT_RESERVED_DECISION,)
        ).system_prompt_text.strip(),
    )
