"""
The shared fixtures this distribution's tests use.
"""

from __future__ import annotations

from basstler_testing.fixtures import (
    old_git,
    package_environment_of_the_suite,
    python3_directory,
)
from basstler_testing.maintenance.forked_scratch_repository import forked
from basstler_testing.notes_fixtures import git_calls
from basstler_testing.repository_fixtures import (
    fork_checkout,
    fork_checkout_original,
    scratch_repository,
    signed_commits_shown,
)

# %% the fixtures pytest finds here

__all__ = [
    "fork_checkout",
    "fork_checkout_original",
    "forked",
    "git_calls",
    "old_git",
    "package_environment_of_the_suite",
    "python3_directory",
    "scratch_repository",
    "signed_commits_shown",
]
