"""
Tests that reading the same commit again finds the same facts.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from . import test_stated_facts

HASH_SEED_VARIABLE = "PYTHONHASHSEED"
"""
The environment variable deciding the order in which Python goes through a set.
"""


@pytest.mark.parametrize("seed", ["1", "2", "3", "4"])
def test_the_order_of_a_set_changes_no_fact(seed: str):
    """
    A step that may be one of two things is followed for both in the same order in every
    run, so its stated facts are found whatever the seed.
    """
    answer = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            test_stated_facts.__file__,
            "-k",
            "ordering",
            "--quiet",
        ],
        env=os.environ | {HASH_SEED_VARIABLE: seed},
        capture_output=True,
        encoding="utf-8",
        check=False,
    )

    assert answer.returncode == pytest.ExitCode.OK, answer.stdout
