"""
Tests for :mod:`basstler.orchestration.standing`: where each session of an orchestrator
stands, and which answers of the user it has not handled, worked out from its
transcript.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.orchestration.command_line import (
    OrchestrationExitCode,
    confirm_handled,
    print_standing,
)
from basstler.orchestration.standing.answers.memory import AnswerMemoryFile
from basstler.orchestration.standing.exceptions import OrchestratorTranscriptNotFound
from basstler.orchestration.standing.orchestrator import Orchestrator

from basstler_testing.orchestrator_situations import (
    ListDocumentsStep,
    SimulatedOrchestrator,
    Situation,
)

from .harbour import BOARD, FERRY_NAME, NOW, OTHER_BOARD, TIDE, answers, listing, tide

# %% the invented situations


@pytest.mark.parametrize("path", Situation.paths(), ids=lambda path: path.stem)
def test_every_open_session_of_a_situation_is_given_its_right_state(
    path: Path, tmp_path: Path
):
    """
    Each open session gets the state the situation calls right, and no closed one is
    named.
    """
    situation = Situation.read(path=path)
    report = situation.played(directory=tmp_path).session.standing(now=situation.now)

    assert {
        standing.session_identifier: standing.state for standing in report.sessions
    } == situation.right.states


@pytest.mark.parametrize("path", Situation.paths(), ids=lambda path: path.stem)
def test_exactly_the_unhandled_answers_of_a_situation_are_new(
    path: Path, tmp_path: Path
):
    """
    No answer is dropped and no handled one is repeated.
    """
    situation = Situation.read(path=path)
    report = situation.played(directory=tmp_path).session.standing(now=situation.now)

    assert (
        sorted(answer.item_identifier for answer in report.new_answers)
        == situation.right.new_answers
    )


# %% the commands


def test_the_commands_show_an_answer_until_it_is_confirmed(
    claude_code_session: SimulatedOrchestrator, capsys: pytest.CaptureFixture[str]
):
    """
    Both commands find the running session's transcript and share its memory.
    """
    answers(FERRY_NAME).take(orchestrator=claude_code_session)
    [answer] = claude_code_session.session.standing(now=NOW).new_answers

    assert print_standing() is OrchestrationExitCode.SUCCESS
    assert FERRY_NAME.option in capsys.readouterr().out
    assert (
        confirm_handled(BOARD, answer.version.reference)
        is OrchestrationExitCode.SUCCESS
    )
    capsys.readouterr()
    print_standing()
    assert FERRY_NAME.option not in capsys.readouterr().out


def test_the_boards_named_once_stay_the_orchestrator_s_own(
    claude_code_session: SimulatedOrchestrator, capsys: pytest.CaptureFixture[str]
):
    """
    A later run without the option still leaves the other board out.
    """
    answers(FERRY_NAME).take(orchestrator=claude_code_session)
    ListDocumentsStep(
        kind="list_documents", at=NOW, board=OTHER_BOARD, documents=[FERRY_NAME]
    ).take(orchestrator=claude_code_session)

    print_standing(board=(OTHER_BOARD,))
    capsys.readouterr()
    print_standing()

    assert f"Read once, not watched: {BOARD}" in capsys.readouterr().out


def test_the_calls_of_a_session_s_subagents_count(
    claude_code_session: SimulatedOrchestrator,
):
    """
    A subagent can read the long lists, so they stay out of the orchestrator's own
    conversation.
    """
    answers(FERRY_NAME).take(orchestrator=claude_code_session)
    subagent_directory = (
        claude_code_session.transcript_path.with_suffix("") / "subagents"
    )
    subagent_directory.mkdir(parents=True)
    subagent = SimulatedOrchestrator(directory=subagent_directory, now=NOW)
    listing(tide()).take(orchestrator=subagent)

    assert [
        standing.session_identifier
        for standing in claude_code_session.session.standing(now=NOW).sessions
    ] == [TIDE]


def test_a_session_without_a_transcript_is_refused(
    claude_code_session: SimulatedOrchestrator,
):
    """
    A missing transcript is an error, never an orchestrator with nothing to do.
    """
    with pytest.raises(OrchestratorTranscriptNotFound):
        print_standing()


def test_two_orchestrators_do_not_share_their_memory():
    """
    What one orchestrator handled says nothing about another.
    """
    assert (
        len(
            {
                AnswerMemoryFile.of_session(session_identifier=identifier).path
                for identifier in ("first", "second")
            }
        )
        == 2
    )


def test_the_running_session_is_found_by_its_identifier(
    claude_code_session: SimulatedOrchestrator,
):
    """
    The transcript read is the one named after the session Claude Code runs.
    """
    listing(tide()).take(orchestrator=claude_code_session)

    assert Orchestrator.running().transcript.path == claude_code_session.transcript_path
