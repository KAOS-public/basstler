"""
The orchestrators the tests of an orchestrator's standing start from.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.environment import UserDirectoryVariable
from basstler.locations import ClaudeCodeStateLocation, ClaudeCodeVariable

from basstler_testing.orchestrator_situations import SimulatedOrchestrator

from .harbour import NOW


@pytest.fixture
def orchestrator(tmp_path: Path) -> SimulatedOrchestrator:
    """
    :return: An orchestrator that has done nothing yet.
    """
    return SimulatedOrchestrator(directory=tmp_path, now=NOW)


@pytest.fixture
def claude_code_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> SimulatedOrchestrator:
    """
    :return: An orchestrator whose transcript is where Claude Code keeps the running
        session's.
    """
    directory = tmp_path / ClaudeCodeStateLocation.PROJECTS / "-harbour"
    directory.mkdir(parents=True)
    simulated = SimulatedOrchestrator(directory=directory, now=NOW)
    monkeypatch.setenv(ClaudeCodeVariable.CONFIGURATION_DIRECTORY, tmp_path.as_posix())
    monkeypatch.setenv(
        ClaudeCodeVariable.SESSION_IDENTIFIER, simulated.transcript_path.stem
    )
    monkeypatch.setenv(
        UserDirectoryVariable.DATA_HOME.variable, (tmp_path / "data").as_posix()
    )
    return simulated
