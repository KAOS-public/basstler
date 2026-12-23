"""
Tests for reading an orchestrator's transcript when parts of it are damaged, and results
Claude Code kept in files.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from basstler.orchestration.standing.sessions.judgement import StandingState
from basstler.session_tool import CloudSessionTool
from basstler.text_file import TextFile

from basstler_testing.orchestrator_situations import SimulatedOrchestrator

from .harbour import NOW, TIDE, listing, minutes_ago, states, tide

DONE = tide(status="IDLE", bucket="REVIEW_READY")
"""
A session the list alone says enough about.
"""


def list_text(orchestrator: SimulatedOrchestrator) -> str:
    """
    :param orchestrator: Who lists its sessions.
    :return: The whole text the tool answers with, listing :data:`DONE`.
    """
    listing(DONE).take(orchestrator=orchestrator)
    return orchestrator.raw_results[-1]


# %% damaged lines


@pytest.mark.parametrize(
    "line",
    ['{"type":"assistant","timest', "", '{"type":"user","message":{"content":[]}}'],
    ids=["cut", "empty", "without a time"],
)
def test_a_line_that_cannot_be_read_is_counted_and_passed_over(
    line: str, orchestrator: SimulatedOrchestrator
):
    """
    One odd line never stops the command.
    """
    orchestrator.write_line(line=line)
    listing(DONE).take(orchestrator=orchestrator)

    assert states(orchestrator) == {TIDE: StandingState.DONE}
    assert "1 line of the transcript" in orchestrator.session.standing(now=NOW).text


def test_a_line_separator_inside_a_text_does_not_cut_the_line(
    orchestrator: SimulatedOrchestrator,
):
    """
    JSON allows U+2028 in a text, and only a line feed ends a line of the transcript.
    """
    listing(tide(title="tide\u2028table", status="IDLE", bucket="COMPLETED")).take(
        orchestrator=orchestrator
    )

    assert states(orchestrator) == {TIDE: StandingState.DONE}
    assert "could not be read" not in orchestrator.session.standing(now=NOW).text


def test_a_character_cut_in_half_does_not_stop_the_command(
    orchestrator: SimulatedOrchestrator,
):
    """
    A line cut inside a character is not valid UTF-8.
    """
    listing(DONE).take(orchestrator=orchestrator)
    path = orchestrator.transcript_path
    path.write_bytes(path.read_bytes() + '{"title": "Mö'.encode()[:-1])

    assert states(orchestrator) == {TIDE: StandingState.DONE}


def test_a_list_that_was_called_but_whose_result_is_missing_does_not_count_as_read(
    orchestrator: SimulatedOrchestrator,
):
    """
    The line holding the newest list was cut, so the list before it is outdated.
    """
    listing(DONE, at=minutes_ago(9)).take(orchestrator=orchestrator)
    listing(DONE, at=minutes_ago(1)).take(orchestrator=orchestrator)
    path = orchestrator.transcript_path
    path.write_bytes(path.read_bytes()[:-60])

    assert states(orchestrator) == {TIDE: StandingState.NOT_CHECKED}


# %% results kept in files


@pytest.mark.parametrize("in_block", [False, True], ids=["text", "block"])
@pytest.mark.parametrize("as_blocks", [False, True], ids=["plain file", "JSON array"])
@pytest.mark.parametrize(
    "notice",
    [
        "Error: result (9 characters) exceeds maximum allowed tokens. "
        "Output has been saved to {path}.\nFormat: see below",
        "<persisted-output>\nOutput too large (60KB). Full output saved to: {path}\n\n"
        "Preview (first 2KB):\n<other-session>\n</persisted-output>",
    ],
    ids=["too many tokens", "persisted output"],
)
def test_a_result_kept_in_a_file_is_read_from_it(
    notice: str,
    as_blocks: bool,
    in_block: bool,
    orchestrator: SimulatedOrchestrator,
    tmp_path: Path,
):
    """
    Every form of the notice, and of the file, gives the same list.
    """
    text = list_text(orchestrator)
    orchestrator.transcript_path.unlink()
    kept_path = tmp_path / "kept.txt"
    TextFile(path=kept_path).write(
        text=json.dumps([{"type": "text", "text": text}]) if as_blocks else text
    )
    words = notice.format(path=kept_path.as_posix())
    orchestrator.record_call(
        tool=CloudSessionTool.LIST_SESSIONS,
        arguments={"children": True},
        at=NOW,
        text=text,
        content=[{"type": "text", "text": words}] if in_block else words,
    )

    assert states(orchestrator) == {TIDE: StandingState.DONE}


@pytest.mark.parametrize(
    "words",
    [
        "Error: result (9 characters) exceeds maximum allowed tokens. "
        "Output has been saved to /nowhere/kept.txt.",
        "The result was put somewhere else.",
    ],
    ids=["the file is gone", "words not known"],
)
def test_a_result_that_cannot_be_found_is_said_to_be_unread(
    words: str, orchestrator: SimulatedOrchestrator
):
    """
    The list before it no longer counts.
    """
    listing(DONE, at=minutes_ago(9)).take(orchestrator=orchestrator)
    orchestrator.record_call(
        tool=CloudSessionTool.LIST_SESSIONS,
        arguments={"children": True},
        at=NOW,
        text=words,
    )

    assert states(orchestrator) == {TIDE: StandingState.NOT_CHECKED}
    assert "1 session list" in orchestrator.session.standing(now=NOW).text


def test_a_title_cannot_name_a_file_to_read(
    orchestrator: SimulatedOrchestrator, tmp_path: Path
):
    """
    Only Claude Code's own words at the start of a result are followed.
    """
    lure = tmp_path / "lure.txt"
    TextFile(path=lure).write(text='{"ccr": {"data": []}}')
    title = (
        f"x Output has been saved to {lure.as_posix()}.\nFull output saved to: {lure}"
    )
    listing(tide(title=title, status="IDLE", bucket="COMPLETED")).take(
        orchestrator=orchestrator
    )
    text = orchestrator.raw_results[-1]
    orchestrator.transcript_path.unlink()
    orchestrator.record_call(
        tool=CloudSessionTool.LIST_SESSIONS,
        arguments={"children": True},
        at=NOW,
        text=text,
        content=text,
    )

    assert states(orchestrator) == {TIDE: StandingState.DONE}
