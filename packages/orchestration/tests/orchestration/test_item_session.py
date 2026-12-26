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
    OrchestrationMode,
    ReservedDecision,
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

PROJECT_RESERVED_DECISION = "a change to the published documentation"
"""
A decision the project reserves to the user beside the built-in ones.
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


def test_the_system_prompt_lists_that_nothing_reserved_to_the_user_may_be_asked():
    """
    The never-list ends with every decision reserved to the user.
    """
    assert (
        "- anything reserved to the user:\n" in START.to_json()["append_system_prompt"]
    )


@pytest.mark.parametrize("mode", list(OrchestrationMode), ids=str)
@pytest.mark.parametrize("decision", list(ReservedDecision), ids=str)
def test_the_system_prompt_reserves_each_built_in_decision_in_its_modes(
    mode: OrchestrationMode, decision: ReservedDecision
):
    """
    A built-in decision is listed as the user's in the modes that reserve it, and as the
    orchestrator's in the others.
    """
    prompt = ChildSessionStart(KICKOFF, Delegation(ORCHESTRATOR, mode=mode)).to_json()[
        "append_system_prompt"
    ]

    assert (
        f"\n  - {decision}\n" in prompt,
        f"\n- {decision}\n" in prompt,
    ) == (mode in decision.reserved_in_modes, mode not in decision.reserved_in_modes)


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
        ORCHESTRATOR.identifier,
        KICKOFF.plan_id,
        KICKOFF.item_identifier,
        reserved_decision=(PROJECT_RESERVED_DECISION,),
    )

    assert (status, json.loads(capsys.readouterr().out)) == (
        OrchestrationExitCode.SUCCESS,
        ChildSessionStart(
            KICKOFF, Delegation(ORCHESTRATOR, (PROJECT_RESERVED_DECISION,))
        ).to_json(),
    )


def test_the_command_passes_a_project_reserved_decision_to_the_call(
    capsys: pytest.CaptureFixture[str],
):
    """
    A decision the project reserves reaches the child's system prompt.
    """
    print_item_session(
        ORCHESTRATOR.identifier,
        KICKOFF.plan_id,
        KICKOFF.item_identifier,
        reserved_decision=(PROJECT_RESERVED_DECISION,),
    )

    assert (
        f"- {PROJECT_RESERVED_DECISION}\n"
        in json.loads(capsys.readouterr().out)["append_system_prompt"]
    )


def test_the_command_passes_the_mode_to_the_call(capsys: pytest.CaptureFixture[str]):
    """
    The mode given to the command decides the delegation the call carries.
    """
    print_item_session(
        ORCHESTRATOR.identifier,
        KICKOFF.plan_id,
        KICKOFF.item_identifier,
        mode=OrchestrationMode.EXPERIMENT,
    )

    assert (
        json.loads(capsys.readouterr().out)
        == ChildSessionStart(
            KICKOFF, Delegation(ORCHESTRATOR, mode=OrchestrationMode.EXPERIMENT)
        ).to_json()
    )
