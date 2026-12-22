"""
A suite whose tests run the sample's functions in every way the recorder tells apart.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from packages.sample import sample

PROGRAM = "from packages.sample import sample; sample.run_in_another_process()"


@pytest.fixture(scope="module")
def shared():
    return sample.run_by_shared_fixture()


def test_runs_one():
    assert sample.run_by_one_test() == 2


def test_uses_fixture_first(shared):
    assert shared == 3


def test_uses_fixture_second(shared):
    assert shared == 3


def test_starts_process():
    subprocess.run([sys.executable, "-c", PROGRAM], check=True)


def test_hides_process():
    subprocess.run([sys.executable, "-c", PROGRAM], check=True, env={"PYTHONPATH": "."})


def test_reads_file():
    Path("packages/sample/notes.txt").read_text(encoding="utf-8")


def test_fails():
    raise AssertionError
