"""
The shared fixtures this distribution's tests use.
"""

from __future__ import annotations

from basstler_testing.fixtures import (
    old_git,
    package_environment_of_the_suite,
    python3_directory,
    running_shell_process_id,
    stub_bin,
)
from basstler_testing.maintenance.forked_scratch_repository import forked
from basstler_testing.repository_fixtures import (
    scratch_repository,
    signed_commits_shown,
)

# %% the fixtures pytest finds here

__all__ = [
    "forked",
    "old_git",
    "package_environment_of_the_suite",
    "python3_directory",
    "running_shell_process_id",
    "scratch_repository",
    "signed_commits_shown",
    "stub_bin",
]
