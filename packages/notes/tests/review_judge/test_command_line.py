"""
Tests for review_judge/command_line.py: what the commands need before they ask a model.
"""

from __future__ import annotations

import pytest

from basstler.review_judge.command_line import JudgeOptions, _print_reports
from basstler.review_judge.exceptions import StoreInsideRepositoryError
from basstler.review_judge.store import StoreLocation
from basstler.setup.environment import SetupBasstlerVariable


def test_the_store_is_in_basstlers_home_unless_one_is_named(tmp_path, monkeypatch):
    """
    Nothing learned is ever kept in the project by default.
    """
    monkeypatch.setenv(SetupBasstlerVariable.HOME, str(tmp_path / "home"))

    assert JudgeOptions().judge_store.root == tmp_path / "home" / StoreLocation.ROOT
    assert JudgeOptions(tmp_path / "named").judge_store.root == tmp_path / "named"


def test_a_store_named_inside_the_project_is_refused(scratch_repository):
    """
    A store a commit could publish is refused before anything is learned.
    """
    with pytest.raises(StoreInsideRepositoryError):
        _ = JudgeOptions(scratch_repository.project_root / "store").judge_store


def test_a_report_of_nothing_says_so(caplog):
    """
    An empty answer never reads as a perfect one.
    """
    with caplog.at_level("INFO"):
        _print_reports([])

    assert caplog.messages
