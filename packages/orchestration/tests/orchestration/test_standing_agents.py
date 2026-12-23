"""
Tests for the agents an orchestrator started inside its own session.
"""

from __future__ import annotations

import json
from datetime import datetime

from basstler.session_tool import BuiltInTool

from basstler_testing.orchestrator_situations import SimulatedOrchestrator

from .harbour import NOW, minutes_ago

# %% what the session's transcript holds of an agent


def start_agent(
    orchestrator: SimulatedOrchestrator, *, identifier: str, at: datetime
) -> None:
    """
    Start an agent that works in the background.

    :param orchestrator: Who starts it.
    :param identifier: The agent's id.
    :param at: When.
    """
    orchestrator.record_call(
        tool=BuiltInTool.START_AGENT,
        arguments={"description": f"Paint {identifier}", "prompt": "Paint it."},
        at=at,
        text="Async agent launched successfully. (Internal metadata.)\n"
        f"agentId: {identifier} (internal ID)\nThe agent is working.",
    )


def notice_end(
    orchestrator: SimulatedOrchestrator,
    *,
    identifier: str,
    status: str,
    at: datetime,
) -> None:
    """
    Receive the notice that an agent ended its work.

    :param orchestrator: Who started it.
    :param identifier: The agent's id.
    :param status: How it ended.
    :param at: When.
    """
    orchestrator.write_line(
        line=json.dumps(
            {
                "type": "queue-operation",
                "operation": "enqueue",
                "timestamp": at.isoformat(),
                "content": f"<task-notification>\n<task-id>{identifier}</task-id>\n"
                f"<status>{status}</status>\n<summary>Agent ended</summary>\n"
                "<result><status>odd</status></result>\n</task-notification>",
            }
        )
    )


# %% running and finished


def test_an_agent_runs_until_its_notice_arrives(orchestrator: SimulatedOrchestrator):
    """
    Each agent is named once, as running or as finished.
    """
    start_agent(orchestrator, identifier="a111", at=minutes_ago(30))
    start_agent(orchestrator, identifier="b222", at=minutes_ago(20))
    notice_end(orchestrator, identifier="a111", status="completed", at=minutes_ago(10))

    report = orchestrator.session.standing(now=NOW).agents

    assert [agent.identifier for agent in report.running] == ["b222"]
    assert [(agent.identifier, agent.status) for agent in report.finished] == [
        ("a111", "completed")
    ]


def test_an_agent_sent_a_message_after_it_finished_runs_again(
    orchestrator: SimulatedOrchestrator,
):
    """
    A message resumes the agent, until its next notice.
    """
    start_agent(orchestrator, identifier="a111", at=minutes_ago(30))
    notice_end(orchestrator, identifier="a111", status="completed", at=minutes_ago(10))
    orchestrator.record_call(
        tool=BuiltInTool.MESSAGE_AGENT,
        arguments={"to": "a111", "message": "One more coat."},
        at=minutes_ago(5),
        text="Message sent.",
    )

    report = orchestrator.session.standing(now=NOW).agents

    assert [agent.identifier for agent in report.running] == ["a111"]


def test_an_agent_the_session_waited_for_is_finished(
    orchestrator: SimulatedOrchestrator,
):
    """
    Its result is its report, so no notice follows.
    """
    orchestrator.record_call(
        tool=BuiltInTool.START_AGENT,
        arguments={"description": "Count boats", "prompt": "Count them."},
        at=minutes_ago(5),
        text="There are nine boats.",
    )

    report = orchestrator.session.standing(now=NOW).agents

    assert (list(report.running), len(report.finished)) == ([], 1)


def test_the_running_agents_are_printed(orchestrator: SimulatedOrchestrator):
    """
    The orchestrator sees by name what still works inside its session.
    """
    start_agent(orchestrator, identifier="b222", at=minutes_ago(20))

    assert '"Paint b222"' in orchestrator.session.standing(now=NOW).text
