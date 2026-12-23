"""
Tests for :mod:`basstler.code_rules.module_source`: which files hold tests.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.code_rules.repository_source import RepositorySource
from basstler.git.commands import GitCommandRunner

# %% telling tests apart


@pytest.mark.parametrize(
    ("name", "is_test"),
    [
        ("test/orders.py", True),
        ("package/tests/orders.py", True),
        ("unit_test/orders.py", True),
        ("test-data/orders.py", True),
        ("package/testing/orders.py", True),
        ("test_orders.py", True),
        ("orders_test.py", True),
        ("conftest.py", True),
        ("orders.py", False),
        ("latest/orders.py", False),
        ("package/pytest.py", False),
        ("orders_test_report.py", False),
    ],
)
def test_a_file_is_a_test_by_the_words_of_its_path(name, is_test, tmp_path):
    """
    The repository itself is in a directory named after tests, which says nothing.
    """
    directory = tmp_path / "test"
    directory.mkdir()
    GitCommandRunner(working_directory=directory).run("init", "--quiet")
    repository = RepositorySource(directory=directory)

    assert repository.module_at(path=directory / Path(name)).is_test == is_test
