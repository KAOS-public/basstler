"""
Tests for :mod:`basstler.plan.waits.command`: ``basstler plan waits``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from basstler.plan.waits.command import PlanExitCode, show_waits
from basstler.plan.waits.reading import WaitReader
from basstler.plan.waits.report import WaitReport
from basstler.text_file import TextFile

from basstler_testing.plan.endless_waits import REPOSITORY, read_wait_graph


def test_the_command_prints_and_writes_the_ends(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
):
    """
    The terminal, the page and the data all come from the one report.
    """
    graph = read_wait_graph()
    monkeypatch.setattr(WaitReader, "read", lambda self: graph)
    report = WaitReport(graph=graph, repository=REPOSITORY)
    page, data = tmp_path / "waits.html", tmp_path / "waits.json"
    status = show_waits(repository=REPOSITORY.full_name, limit=2, page=page, data=data)
    assert status is PlanExitCode.SUCCESS
    assert capsys.readouterr().out.strip() == report.text(limit=2)
    assert TextFile(path=page).read() == report.html()
    assert json.loads(TextFile(path=data).read()) == report.to_json()
