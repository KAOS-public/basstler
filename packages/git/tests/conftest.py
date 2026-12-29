"""
The shared fixtures this distribution's tests use.
"""

from __future__ import annotations

from basstler_testing.fixtures import (
    old_git,
    package_environment_of_the_suite,
    python3_directory,
)
from basstler_testing.notes_fixtures import notes_repository
from basstler_testing.repository_fixtures import (
    fork_checkout,
    fork_checkout_original,
    scratch_repository,
)

# %% the fixtures pytest finds here

__all__ = [
    "fork_checkout",
    "fork_checkout_original",
    "notes_repository",
    "old_git",
    "package_environment_of_the_suite",
    "python3_directory",
    "scratch_repository",
]
